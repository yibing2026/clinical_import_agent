"""LLM integration for semantic analysis of clinical data.

Sends a sanitised inventory (NO PII!) to the configured LLM and receives:
- A structured mapping plan
- A Python transformation program
"""

from __future__ import annotations

import json as _json
from typing import Any

from clinical_import_agent.config import get_settings
from clinical_import_agent.models.schemas import InventoryResult, MappingPlan
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)

# ── Prompt templates ──────────────────────────────────────

_SYSTEM_PROMPT = """\
You are a clinical data engineer specialised in multi-centre hospital data harmonisation.

Your task:
1. Analyse the source field inventory (a JSON description of discovered files, sheets, and fields).
2. Identify synonymous fields, synonymous test items, table relationships, and the patient-sample-result hierarchy.
3. Produce a mapping plan that maps every source field to a target standard table and field.
4. Write a Python transformation program that converts the source DataFrames into the standard tables.

**EXECUTION ENVIRONMENT — what is available:**

Your code runs in a restricted sandbox with these pre-injected names:
- Builtins: int, float, str, bool, list, dict, tuple, set, len, range, enumerate, zip, map, filter, sorted, reversed, min, max, sum, abs, round, isinstance, any, all, repr, format, hash
- Modules: pd (pandas), np (numpy), math, statistics, json, re, datetime (datetime.datetime class)
- Helpers: clean_value(x), safe_float(x), safe_int(x)
- ID helpers: make_patient_id(hospital_code, inpatient_no), make_sample_id(hospital_code, sample_no, patient_id), make_encounter_id(hospital_code, patient_id, visit_date)

  clean_value(x) — returns None for common null tokens ("/", "N/A", "无", "缺", "", "nan", etc.), else the value unchanged.
  safe_float(x) — like float(x) but returns None on failure instead of raising.
  safe_int(x)   — like int(x) but returns None on failure instead of raising.
  make_patient_id / make_sample_id / make_encounter_id — deterministic, hospital-scoped IDs for deduplication.

**NO imports of any kind** — the sandbox blocks them.  Everything you need is already available.

**CRITICAL RULES FOR THE PYTHON PROGRAM:**
- The program receives `source_data`, a dict[str, pd.DataFrame] where keys are "{filename}/{sheet}".
- Iterate with `for key, df in source_data.items():` — do NOT hardcode filenames unless you also provide a fallback when the key is missing.
- The program MUST assign a dict[str, pd.DataFrame] to a variable named `result`.
- `result` keys must be one of: patient, encounter, sample, lab_item, culture_item, imaging_item, pathogen_detection, quality_evidence, clinical_context, interpretation.
- **All helper variables you define at module level (e.g. `null_tokens = [...]`, `hospital_code = '...'`) ARE visible to functions you define — closures work correctly.**
- NO imports of any kind.
- NO file I/O, network, or database access.
- NO exec, eval, getattr, setattr, open, or dunder methods.
- For every patient, generate a **stable deterministic** `patient_id` using:
    `patient_id = make_patient_id(hospital_code, inpatient_no_column_value)`
  This MUST be deterministic — the same inpatient_no in the same hospital
  always produces the SAME patient_id.  This is how the system deduplicates
  patients across multiple uploads.  If there is no inpatient_no column,
  use the most stable identifier available (screening_no, medical_record_no).
- **Every patient row MUST have `namespace` set to `hospital_code`.**
- For samples: `sample_id = make_sample_id(hospital_code, sample_no_value, patient_id)`
- For encounters: `encounter_id = make_encounter_id(hospital_code, patient_id, visit_date)`
- Remove direct identifiers (patient names, doctor names, phone numbers, ID cards).
- Pseudonymise quasi-identifiers using the deterministic ID helpers above —
  the original values are hashed into the IDs and do NOT need to be stored separately.
- Use clean_value(), safe_float(), safe_int() for data cleaning — DO NOT reference undefined names.
- Convert age to numeric (float).
- Validate date fields are parseable dates.

**OUTPUT FORMAT (JSON only, no markdown):**
```json
{
  "target_tables": ["patient", "encounter", "sample", ...],
  "mappings": [
    {
      "source_file": "patients.xlsx",
      "source_sheet": "Sheet1",
      "source_fields": ["姓名", "性别", "年龄"],
      "target_table": "patient",
      "target_field": "...",
      "transform_rule": "...",
      "confidence": 0.95
    }
  ],
  "relationships": [
    {
      "from_file": "patients.xlsx",
      "from_fields": ["病人ID"],
      "to_file": "lab_results.csv",
      "to_fields": ["patient_id"],
      "relationship_type": "one_to_many",
      "description": "..."
    }
  ],
  "transformation_program": "result = {}\\n...",
  "notes": "any additional notes"
}
```
"""


def _build_user_prompt(
    inventory: InventoryResult,
    hospital_name: str,
    hospital_code: str,
    description: str,
) -> str:
    """Build the user prompt from the sanitised inventory.

    For large inventories (100+ files, 1000+ fields), the raw JSON can push
    past the LLM's effective context window.  We deduplicate by semantic
    category so the LLM still sees every *kind* of field without being given
    thousands of near-identical rows.
    """
    from clinical_import_agent.utils.token_counter import count_tokens

    MAX_FIELDS_PER_FILE    = 200   # hard cap per file
    FIELDS_PER_SEMANTIC    = 5     # representatives per semantic category
    MAX_TOTAL_FIELDS       = 500   # soft cap — triggers semantic sampling
    SOFT_TOKEN_LIMIT       = 18_000

    # ── Build raw safe files list ────────────────────────────
    safe_files = []
    raw_field_count = 0
    for f in inventory.files:
        safe_fields = []
        for field in f.fields:
            raw_field_count += 1
            if len(safe_fields) >= MAX_FIELDS_PER_FILE:
                continue
            safe_fields.append({
                "field_name": field.field_name,
                "inferred_type": field.inferred_type,
                "missing_ratio": field.missing_ratio,
                "candidate_semantic": field.candidate_semantic,
                "privacy_risk": field.privacy_risk,
                "sample_values": (
                    field.sample_values if field.privacy_risk == "none"
                    else ["[REDACTED]"]
                ),
            })
        safe_files.append({
            "file_name": f.file_name,
            "file_path": f.file_path,
            "format": f.format,
            "sheets": f.sheets,
            "row_count": f.row_count,
            "column_count": f.column_count,
            "fields": safe_fields,
        })

    # ── Semantic deduplication for large inventories ─────────
    truncated_note = ""
    if raw_field_count > MAX_TOTAL_FIELDS:
        # Group by semantic category; keep up to FIELDS_PER_SEMANTIC
        # representatives from distinct files per category.
        from collections import defaultdict
        buckets: dict[str, list[dict]] = defaultdict(list)
        for sf in safe_files:
            for fd in sf["fields"]:
                buckets[fd["candidate_semantic"]].append(fd)

        deduped: dict[str, list[dict]] = {}
        for sem, fields in buckets.items():
            # prefer fields from distinct files
            seen_files = set()
            kept = []
            for fd in fields:
                if len(kept) >= FIELDS_PER_SEMANTIC:
                    break
                # (fields don't carry file_name at this level, so
                #  we just take the first N per semantic)
                kept.append(fd)
            deduped[sem] = kept

        # Rebuild safe_files with deduped fields
        for sf in safe_files:
            deduped_fields = []
            for fd in sf["fields"]:
                sem = fd["candidate_semantic"]
                if deduped.get(sem):
                    deduped_fields.append(deduped[sem].pop(0))
            sf["fields"] = deduped_fields

        truncated_note = (
            f"\n\n**NOTE:** The original inventory contains {raw_field_count} fields "
            f"across {len(buckets)} semantic categories.  The field list above has been "
            f"deduplicated to {FIELDS_PER_SEMANTIC} representatives per semantic.  "
            f"Your transformation program should use generic column-name matching "
            f"(e.g. `if 'age' in col.lower() or '年龄' in col.lower()`) so it works "
            f"for ALL fields of each semantic type, not just the representatives shown here."
        )

    payload = {
        "hospital_name": hospital_name,
        "hospital_code": hospital_code,
        "user_description": description,
        "files": safe_files,
        "total_fields": inventory.total_fields,
        "total_rows": inventory.total_rows,
    }

    prompt_body = (
        "Please analyse the following clinical data inventory and produce the "
        "mapping plan + transformation program.\n\n"
        "**IMPORTANT**: The field names may be in Chinese.  Map them to the "
        "standard English table/field names as specified.\n\n"
        "```json\n"
        + _json.dumps(payload, ensure_ascii=False, indent=2, default=str)
        + "\n```"
    )

    # ── Final budget check ──────────────────────────────────
    if count_tokens(prompt_body) > SOFT_TOKEN_LIMIT:
        # Drastic fallback: keep only 2 representatives per semantic
        for sf in safe_files:
            sf["fields"] = sf["fields"][:2]
        prompt_body = (
            "Please analyse the following clinical data inventory and produce the "
            "mapping plan + transformation program.\n\n"
            "**IMPORTANT**: The field names may be in Chinese.  Map them to the "
            "standard English table/field names as specified.\n\n"
            "**NOTE:** This inventory is very large — only 2 representative fields "
            "per semantic category are shown.\n"
            "```json\n"
            + _json.dumps(payload, ensure_ascii=False, indent=2, default=str)
            + "\n```"
        )

    return prompt_body + truncated_note + (
        "\n\nReturn ONLY the JSON response as specified in the system prompt.  "
        "Do NOT wrap it in markdown code fences."
    )


class LLMService:
    """Wraps the configured LLM provider."""

    def __init__(self) -> None:
        settings = get_settings()
        self._provider = settings.llm_provider.strip().lower()
        self._settings = settings

        # Provider-specific settings
        if self._provider == "anthropic":
            self._model = settings.anthropic_model
            self._api_key = settings.anthropic_api_key
        elif self._provider == "openai":
            self._model = settings.openai_model
            self._api_key = settings.openai_api_key
        elif self._provider == "deepseek":
            self._model = settings.deepseek_model
            self._api_key = settings.deepseek_api_key
        elif self._provider == "qwen":
            self._model = settings.qwen_model
            self._api_key = settings.qwen_api_key
        elif self._provider == "local":
            self._model = settings.local_llm_model
            self._api_key = settings.local_llm_api_key
        else:
            logger.warning(f"Unknown LLM provider: {self._provider}, falling back to demo mode")
            self._model = "demo"
            self._api_key = ""

    def get_chat_model(self, temperature: float = 0.7, max_tokens: int = 8192):
        """Return a LangChain-compatible ChatModel for use with LangGraph/LangChain.

        Returns the appropriate LangChain ChatModel based on the configured provider.
        This enables unified tool-calling, structured output, and agent orchestration.
        """
        if self._provider == "anthropic":
            try:
                from langchain_anthropic import ChatAnthropic
            except ImportError:
                raise ImportError(
                    "langchain_anthropic is required for Anthropic provider with LangGraph. "
                    "Install with: pip install langchain-anthropic"
                )
            return ChatAnthropic(
                model=self._model,
                api_key=self._api_key,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        elif self._provider == "openai":
            try:
                from langchain_openai import ChatOpenAI
            except ImportError:
                raise ImportError(
                    "langchain_openai is required for OpenAI provider with LangGraph. "
                    "Install with: pip install langchain-openai"
                )
            return ChatOpenAI(
                model=self._model,
                api_key=self._api_key,
                base_url=self._settings.openai_base_url,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        elif self._provider == "deepseek":
            try:
                from langchain_openai import ChatOpenAI
            except ImportError:
                raise ImportError(
                    "langchain_openai is required for DeepSeek provider. "
                    "Install with: pip install langchain-openai"
                )
            return ChatOpenAI(
                model=self._model,
                api_key=self._api_key,
                base_url=self._settings.deepseek_base_url,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        elif self._provider == "qwen":
            try:
                from langchain_openai import ChatOpenAI
            except ImportError:
                raise ImportError(
                    "langchain_openai is required for Qwen provider with LangGraph. "
                    "Install with: pip install langchain-openai"
                )
            return ChatOpenAI(
                model=self._model,
                api_key=self._api_key,
                base_url=self._settings.qwen_base_url,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        elif self._provider == "local":
            try:
                from langchain_openai import ChatOpenAI
            except ImportError:
                raise ImportError(
                    "langchain_openai is required for local LLM provider with LangGraph."
                )
            return ChatOpenAI(
                model=self._model or "local-model",
                api_key=self._api_key or "not-needed",
                base_url=self._settings.local_llm_base_url,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        else:
            raise ValueError(f"Unknown LLM provider '{self._provider}' — cannot create LangChain ChatModel.")

    async def analyze(
        self,
        inventory: InventoryResult,
        hospital_name: str,
        hospital_code: str,
        description: str,
    ) -> MappingPlan:
        """Send the inventory to the LLM and return a validated MappingPlan.

        Raises ValueError if the LLM response cannot be parsed.
        """
        system_prompt = _SYSTEM_PROMPT
        user_prompt = _build_user_prompt(
            inventory, hospital_name, hospital_code, description
        )

        logger.info(
            "Sending inventory to LLM (%s/%s): %d files, %d fields",
            self._provider,
            self._model,
            len(inventory.files),
            inventory.total_fields,
        )

        raw = await self._call_llm(system_prompt, user_prompt)
        plan = self._parse_response(raw, inventory)

        logger.info(
            "LLM returned mapping plan: %d target tables, %d mappings, program %d chars",
            len(plan.target_tables),
            len(plan.mappings),
            len(plan.transformation_program),
        )
        return plan

    async def regenerate(
        self,
        inventory: InventoryResult,
        hospital_name: str,
        hospital_code: str,
        description: str,
        previous_error: str,
    ) -> MappingPlan:
        """Retry after a failure — includes the previous error message."""
        system_prompt = _SYSTEM_PROMPT
        user_prompt = _build_user_prompt(
            inventory, hospital_name, hospital_code, description
        )
        user_prompt += (
            f"\n\n**IMPORTANT — PREVIOUS ATTEMPT FAILED:**\n"
            f"The transformation program you generated was rejected:\n"
            f"```\n{previous_error}\n```\n"
            f"Please fix the issues and regenerate the program."
        )

        raw = await self._call_llm(system_prompt, user_prompt)
        return self._parse_response(raw, inventory)

    # ── internals ──────────────────────────────────────────

    async def _call_llm(self, system: str, user: str) -> str:
        """Call the LLM and return the raw text response."""
        if self._provider == "anthropic":
            return await self._call_anthropic(system, user)
        elif self._provider == "openai":
            return await self._call_openai(system, user)
        elif self._provider == "deepseek":
            return await self._call_openai(system, user)
        elif self._provider == "qwen":
            return await self._call_openai(system, user)
        elif self._provider == "local":
            return await self._call_local(system, user)

        # Fallback: for demo / testing, return a minimal valid response
        logger.warning("LLM provider '%s' not configured — using demo fallback", self._provider)
        return self._demo_response()

    async def _call_anthropic(self, system: str, user: str) -> str:
        """Call Anthropic Claude."""
        import anthropic

        client = anthropic.AsyncAnthropic(api_key=self._api_key)
        message = await client.messages.create(
            model=self._model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        # Extract text from the response
        content = message.content
        if isinstance(content, list):
            return "".join(
                block.text for block in content if hasattr(block, "text")
            )
        return str(content)

    async def _call_openai(self, system: str, user: str) -> str:
        """Call OpenAI (or compatible API)."""
        model, api_key, base_url = self._openai_compatible_config()
        try:
            from openai import AsyncOpenAI
        except ImportError:
            raise ImportError(
                "OpenAI-compatible provider requires 'openai' package. "
                "Install with: pip install openai"
            )

        client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=self._settings.llm_timeout_seconds,
            # MappingService owns retries, preventing nested retry layers
            # from multiplying provider requests for one import task.
            max_retries=0,
        )

        try:
            response = await client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_tokens=4096,
                temperature=0.7,
            )
        except Exception as exc:
            request_id = getattr(exc, "request_id", None)
            request_suffix = f", request_id={request_id}" if request_id else ""
            raise RuntimeError(
                f"{self._provider} request failed for model={model}, base_url={base_url}"
                f"{request_suffix}: {type(exc).__name__}: {exc}"
            ) from exc

        content = response.choices[0].message.content
        if not content or not content.strip():
            finish_reason = getattr(response.choices[0], "finish_reason", "unknown")
            logger.error(
                "LLM returned empty response (model=%s, finish_reason=%s, tokens=%s)",
                model,
                finish_reason,
                getattr(response.usage, "total_tokens", "?") if hasattr(response, "usage") else "?",
            )
            raise RuntimeError(
                f"LLM returned an empty response (finish_reason={finish_reason}). "
                f"Model {model} may not support the requested format or the prompt may "
                f"have triggered a content filter."
            )
        return content

    def _openai_compatible_config(self) -> tuple[str, str, str]:
        """Return one provider configuration for OpenAI-compatible calls."""
        if self._provider == "deepseek":
            model = self._settings.deepseek_model
            api_key = self._settings.deepseek_api_key
            base_url = self._settings.deepseek_base_url
        elif self._provider == "qwen":
            model = self._settings.qwen_model
            api_key = self._settings.qwen_api_key
            base_url = self._settings.qwen_base_url
        elif self._provider == "openai":
            model = self._settings.openai_model
            api_key = self._settings.openai_api_key
            base_url = self._settings.openai_base_url
        else:
            raise ValueError(f"LLM_PROVIDER={self._provider!r} is not OpenAI-compatible")

        if not api_key.strip():
            key_names = {
                "deepseek": "DEEPSEEK_API_KEY",
                "qwen": "QWEN_API_KEY",
                "openai": "OPENAI_API_KEY",
            }
            key_name = key_names.get(self._provider, "API_KEY")
            raise RuntimeError(f"{key_name} is not configured")
        return model.strip(), api_key.strip(), base_url.strip()

    async def _call_local(self, system: str, user: str) -> str:
        """Call local LLM with OpenAI-compatible API."""
        try:
            from openai import AsyncOpenAI
        except ImportError:
            raise ImportError(
                "Local LLM provider requires 'openai' package for API compatibility. "
                "Install with: pip install openai"
            )

        client = AsyncOpenAI(
            api_key=self._api_key or "not-needed",
            base_url=self._settings.local_llm_base_url,
        )

        response = await client.chat.completions.create(
            model=self._model or "local-model",
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=4096,
            temperature=0.7,
        )

        return response.choices[0].message.content or ""

    def _parse_response(self, raw: str, inventory: InventoryResult) -> MappingPlan:
        """Parse LLM JSON response into a MappingPlan, with validation."""
        # Strip markdown fences if present
        text = raw.strip()
        if not text:
            raise ValueError(
                "LLM returned an empty response — model may have refused, hit a content "
                "filter, or the prompt was too large. Check provider logs."
            )
        if text.startswith("```"):
            # Remove opening fence
            text = text.split("\n", 1)[-1] if "\n" in text else text[3:]
            # Remove closing fence
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()

        try:
            data = _json.loads(text)
        except _json.JSONDecodeError as exc:
            logger.error("Failed to parse LLM response as JSON: %s", exc)
            raise ValueError(f"LLM response is not valid JSON: {exc}") from exc

        # Validate required fields
        if "transformation_program" not in data:
            raise ValueError("LLM response missing 'transformation_program'")
        if "mappings" not in data:
            raise ValueError("LLM response missing 'mappings'")

        return MappingPlan(
            task_id=inventory.task_id,
            target_tables=data.get("target_tables", []),
            mappings=data.get("mappings", []),
            relationships=data.get("relationships", []),
            transformation_program=data["transformation_program"],
            notes=data.get("notes", ""),
        )

    @staticmethod
    def _demo_response() -> str:
        """Return a minimal valid JSON response for testing without an LLM."""
        return _json.dumps({
            "target_tables": ["patient", "lab_item"],
            "mappings": [
                {
                    "source_file": "demo.xlsx",
                    "source_sheet": "Sheet1",
                    "source_fields": ["patient_id", "age"],
                    "target_table": "patient",
                    "target_field": "age",
                    "transform_rule": "direct mapping",
                    "confidence": 0.9,
                }
            ],
            "relationships": [],
            "transformation_program": (
                "result = {}\n"
                "for key, df in source_data.items():\n"
                "    if not df.empty:\n"
                "        result['patient'] = df.copy()\n"
                "        break\n"
                "if 'patient' not in result:\n"
                "    result['patient'] = pd.DataFrame()\n"
            ),
            "notes": "Demo response — no LLM configured.",
        })
