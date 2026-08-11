"""Mapping Service — orchestrates the LLM → validate → retry loop.

This is the central brain of the import agent:
1. Compute structural fingerprint
2. Check program cache
3. If cache miss, call LLM to generate mapping plan + transformation program
4. AST-validate the program
5. On failure, feed error back to LLM and retry (max 3 times)
6. Cache the validated program
"""

from __future__ import annotations

import asyncio
from uuid import UUID

from clinical_import_agent.config import get_settings
from clinical_import_agent.models.schemas import (
    InventoryResult,
    MappingPlan,
    ImportIssue,
)
from clinical_import_agent.models.enums import IssueSeverity, IssueType
from clinical_import_agent.security.ast_validator import validate_transformation_code
from clinical_import_agent.services.fingerprint_service import FingerprintService
from clinical_import_agent.services.llm_service import LLMService
from clinical_import_agent.services.mapping_rag_service import MappingRAGService
from clinical_import_agent.services.parser_service import ParseResult
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


class MappingService:
    """Orchestrates mapping plan generation, validation, caching, and retry.

    Uses a two-tier caching strategy:
    1. Fast path: SHA-256 fingerprint exact match (FingerprintService)
    2. Slow path: ChromaDB semantic similarity search (MappingRAGService)
       → injects historical mappings as few-shot examples into the LLM prompt
    """

    def __init__(self) -> None:
        self._llm = LLMService()
        self._fingerprint = FingerprintService()
        self._rag = MappingRAGService()
        self._settings = get_settings()

    async def generate(
        self,
        task_id: UUID,
        inventory: InventoryResult,
        parsed_files: list[ParseResult],
        hospital_name: str,
        hospital_code: str,
        description: str,
    ) -> tuple[MappingPlan, list[ImportIssue]]:
        """Generate (or reuse) a validated mapping plan.

        Returns (plan, issues) where *issues* is a list of any problems encountered.
        """
        issues: list[ImportIssue] = []

        # 1. Compute fingerprint
        fp = self._fingerprint.compute(hospital_code, parsed_files)

        # 2. Check cache
        cached = self._fingerprint.lookup(fp)
        if cached is not None:
            logger.info("Reusing cached program for fingerprint %s", fp[:12])
            # Re-validate cached program against current security rules
            validation = validate_transformation_code(cached.transformation_program)
            if validation.is_valid:
                return cached, issues
            else:
                logger.warning(
                    "Cached program failed re-validation — will regenerate. %s",
                    validation.to_message(),
                )
                issues.append(ImportIssue(
                    task_id=task_id,
                    source_file="[cached_program]",
                    issue_type=IssueType.AST_VALIDATION_FAILED.value,
                    severity=IssueSeverity.WARNING.value,
                    description=f"Cached program failed re-validation: {validation.to_message()}",
                ))
                self._fingerprint.remove(fp)

        # 3. RAG: search for similar historical mappings
        rag_results = self._rag.search(inventory, k=3)
        rag_context = self._rag.format_for_prompt(rag_results, max_examples=2)

        # 3.5 Call LLM with retry loop
        max_retries = self._settings.max_llm_retries
        last_error: str | None = None

        for attempt in range(1, max_retries + 2):  # 1 initial + N retries
            logger.info(
                "LLM mapping attempt %d/%d for task %s",
                attempt,
                max_retries + 1,
                task_id,
            )

            try:
                if attempt == 1 and last_error is None:
                    plan = await self._llm.analyze(
                        inventory, hospital_name, hospital_code,
                        description + ("\n" + rag_context if rag_context else ""),
                    )
                else:
                    plan = await self._llm.regenerate(
                        inventory, hospital_name, hospital_code,
                        description + ("\n" + rag_context if rag_context else ""),
                        previous_error=last_error or "Unknown error",
                    )
            except ValueError as exc:
                issues.append(ImportIssue(
                    task_id=task_id,
                    source_file="[llm_response]",
                    issue_type=IssueType.LLM_RESPONSE_INVALID.value,
                    severity=IssueSeverity.ERROR.value,
                    description=str(exc),
                ))
                last_error = str(exc)
                # Empty response or persistent JSON errors are not transient —
                # retrying with the same prompt won't help.
                if "empty response" in str(exc).lower():
                    break
                continue
            except Exception as exc:
                # Network errors, timeouts, rate-limits, etc. — retry
                issues.append(ImportIssue(
                    task_id=task_id,
                    source_file="[llm_call]",
                    issue_type=IssueType.LLM_RESPONSE_INVALID.value,
                    severity=IssueSeverity.ERROR.value,
                    description=f"LLM call failed: {type(exc).__name__}: {exc}",
                ))
                last_error = str(exc)
                logger.warning(
                    "LLM call failed for task %s (attempt %d/%d): %s",
                    task_id,
                    attempt,
                    max_retries + 1,
                    exc,
                )
                # Empty response from model is NOT retryable
                if "empty response" in str(exc).lower() or "finish_reason" in str(exc).lower():
                    break
                if attempt <= max_retries:
                    delay = self._settings.llm_retry_base_delay_seconds * (2 ** (attempt - 1))
                    if delay:
                        await asyncio.sleep(delay)
                continue

            # 4. Validate the code
            validation = validate_transformation_code(plan.transformation_program)
            if validation.is_valid:
                # 5. Cache (fingerprint + ChromaDB) & return
                self._fingerprint.store(fp, plan)
                self._rag.store(inventory, plan)
                logger.info("Mapping plan generated and cached (attempt %d)", attempt)
                return plan, issues

            # Validation failed — log and retry
            error_msg = validation.to_message()
            logger.warning("AST validation failed (attempt %d): %s", attempt, error_msg)
            issues.append(ImportIssue(
                task_id=task_id,
                source_file="[transformation_program]",
                issue_type=IssueType.AST_VALIDATION_FAILED.value,
                severity=IssueSeverity.ERROR.value,
                description=error_msg,
            ))
            last_error = error_msg

            if attempt > max_retries:
                break
            delay = self._settings.llm_retry_base_delay_seconds * (2 ** (attempt - 1))
            if delay:
                await asyncio.sleep(delay)

        # All retries exhausted — fall back to demo mode so the pipeline
        # can still complete (tables will be minimal but the workflow won't crash).
        logger.error(
            "All %d LLM attempts failed for task %s. Last error: %s. Falling back to demo mode.",
            max_retries + 1,
            task_id,
            last_error,
        )
        issues.append(ImportIssue(
            task_id=task_id,
            source_file="[llm_fallback]",
            issue_type=IssueType.LLM_RESPONSE_INVALID.value,
            severity=IssueSeverity.ERROR.value,
            description=(
                f"LLM failed after {max_retries + 1} attempts ({last_error}). "
                f"Using demo-mode fallback mapping — manual review required."
            ),
        ))
        try:
            raw_demo = self._llm._demo_response()
            plan = self._llm._parse_response(raw_demo, inventory)
            return plan, issues
        except Exception as fallback_exc:
            raise RuntimeError(
                f"Failed to generate a valid transformation program after "
                f"{max_retries + 1} attempts. Last error: {last_error}"
            ) from fallback_exc
