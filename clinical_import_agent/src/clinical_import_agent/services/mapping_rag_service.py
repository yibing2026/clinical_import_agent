"""Semantic RAG service for historical mapping plan retrieval.

Replaces the exact-match SHA-256 fingerprint cache with ChromaDB-based
semantic similarity search. When a new clinical data inventory arrives:

1. The inventory structure is serialized to a text description
2. ChromaDB performs embedding-based similarity search
3. Top-K similar historical mapping plans are retrieved
4. These are injected as few-shot examples into the LLM prompt

The old FingerprintService is kept as a fast-path fallback for
byte-identical uploads.
"""

from __future__ import annotations

from typing import Any

from clinical_import_agent.config import get_settings
from clinical_import_agent.models.schemas import InventoryResult, MappingPlan
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


class MappingRAGService:
    """ChromaDB-backed semantic search for historical mapping plans."""

    def __init__(self) -> None:
        settings = get_settings()
        self._persist_dir = str(settings.chroma_persist_dir)
        self._collection_name = settings.chroma_collection_name
        self._client = None
        self._collection = None

    @property
    def client(self):
        """Lazy-init ChromaDB persistent client."""
        if self._client is None:
            import chromadb
            self._client = chromadb.PersistentClient(path=self._persist_dir)
        return self._client

    @property
    def collection(self):
        """Lazy-init or get the ChromaDB collection."""
        if self._collection is None:
            self._collection = self.client.get_or_create_collection(
                name=self._collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    # ── public API ──────────────────────────────────────────

    def store(self, inventory: InventoryResult, mapping_plan: MappingPlan) -> None:
        """Embed and store a mapping plan for future retrieval.

        Args:
            inventory: The source field inventory that was used.
            mapping_plan: The resulting (validated) mapping plan.
        """
        doc = self._inventory_to_text(inventory)
        metadata: dict[str, Any] = {
            "task_id": str(inventory.task_id),
            "hospital_code": inventory.hospital_code,
            "target_tables": ",".join(mapping_plan.target_tables),
            "mapping_count": str(len(mapping_plan.mappings)),
            "mapping_plan_json": mapping_plan.model_dump_json(
                indent=2, exclude={"transformation_program", "task_id"}
            ),
        }
        try:
            self.collection.add(
                documents=[doc],
                metadatas=[metadata],
                ids=[str(inventory.task_id)],
            )
            logger.info(
                "Stored mapping in ChromaDB: task=%s, tables=%s",
                inventory.task_id,
                metadata["target_tables"],
            )
        except Exception as exc:
            logger.warning("Failed to store mapping in ChromaDB: %s", exc)

    def search(
        self, inventory: InventoryResult | str, k: int = 3
    ) -> list[dict[str, Any]]:
        """Search for semantically similar historical mapping plans.

        Args:
            inventory: Current source field inventory (InventoryResult or text summary).
            k: Number of results to return (default 3).

        Returns:
            List of dicts with keys: similarity, mapping_plan, hospital_code,
            target_tables, mapping_count.
        """
        try:
            total = self.collection.count()
            if total == 0:
                logger.info("ChromaDB collection is empty — skipping search")
                return []
            # Accept both InventoryResult and plain text string
            if isinstance(inventory, str):
                query_text = inventory
            else:
                query_text = self._inventory_to_text(inventory)
            results = self.collection.query(
                query_texts=[query_text],
                n_results=min(k, total),
            )
        except Exception as exc:
            logger.warning("ChromaDB search failed: %s", exc)
            return []

        if not results or not results.get("ids") or not results["ids"][0]:
            logger.info("ChromaDB: no similar mappings found")
            return []

        output: list[dict[str, Any]] = []
        for i, doc_id in enumerate(results["ids"][0]):
            try:
                dist = results["distances"][0][i] if results.get("distances") else None
                similarity = 1.0 - dist if dist is not None else None
                metadata = (results.get("metadatas") or [[]])[0][i]
                output.append({
                    "doc_id": doc_id,
                    "similarity": round(similarity, 4) if similarity is not None else None,
                    "hospital_code": metadata.get("hospital_code", "unknown"),
                    "target_tables": metadata.get("target_tables", ""),
                    "mapping_count": int(metadata.get("mapping_count", 0)),
                    "mapping_plan_json": metadata.get("mapping_plan_json", "{}"),
                })
            except (IndexError, KeyError, TypeError) as exc:
                logger.warning("Error parsing ChromaDB result %d: %s", i, exc)

        logger.info(
            "ChromaDB search returned %d similar mappings for %s",
            len(output), inventory.hospital_code,
        )
        return output

    def remove(self, task_id: str) -> None:
        """Remove a stored mapping by task_id."""
        try:
            self.collection.delete(ids=[task_id])
            logger.info("Removed mapping %s from ChromaDB", task_id)
        except Exception as exc:
            logger.warning("Failed to remove mapping from ChromaDB: %s", exc)

    def count(self) -> int:
        """Return the number of stored mappings."""
        try:
            return self.collection.count()
        except Exception:
            return 0

    # ── helpers ──────────────────────────────────────────────

    @staticmethod
    def _inventory_to_text(inventory: InventoryResult) -> str:
        """Convert an InventoryResult to a text description suitable for embedding.

        The text captures:
        - Hospital code
        - File names, formats, row/column counts
        - Per-field: name, inferred type, semantic category, missing ratio, privacy risk
        """
        parts = [
            f"Hospital code: {inventory.hospital_code}",
            f"Total files: {len(inventory.files)}",
            f"Total fields: {inventory.total_fields}",
            f"Total rows: {inventory.total_rows}",
        ]

        for f in inventory.files:
            parts.append(
                f"\nFile: {f.file_name} | Format: {f.format} | "
                f"Rows: {f.row_count} | Cols: {f.column_count} | "
                f"Sheets: {', '.join(f.sheets) if f.sheets else 'none'}"
            )
            for field in f.fields:
                parts.append(
                    f"  Field: {field.field_name} | "
                    f"Type: {field.inferred_type} | "
                    f"Semantic: {field.candidate_semantic} | "
                    f"Missing: {field.missing_ratio:.2f} | "
                    f"Privacy: {field.privacy_risk}"
                )

        return "\n".join(parts)

    @staticmethod
    def format_for_prompt(results: list[dict[str, Any]], max_examples: int = 3) -> str:
        """Format RAG results as few-shot examples for the LLM prompt.

        Args:
            results: Search results from self.search().
            max_examples: Max number of examples to include.

        Returns:
            A string ready to inject into the LLM user prompt, or empty string.
        """
        if not results:
            return ""

        lines = [
            "\n## Similar Historical Mapping Examples (RAG Retrieval)",
            "The following mapping plans were used for similar data structures "
            "in the past. Use them as reference for the current task:",
        ]

        for i, r in enumerate(results[:max_examples]):
            similarity_str = (
                f"{r['similarity']:.1%}" if r["similarity"] else "unknown"
            )
            lines.append(f"\n### Example {i + 1} (similarity: {similarity_str})")
            lines.append(f"Hospital: {r['hospital_code']}")
            lines.append(f"Target Tables: {r['target_tables']}")
            lines.append(f"Mappings: {r['mapping_count']}")
            lines.append("```json")
            # Truncate the mapping JSON to avoid blowing up the prompt
            plan_json = r.get("mapping_plan_json", "{}")
            if len(plan_json) > 3000:
                plan_json = plan_json[:3000] + "\n... (truncated)"
            lines.append(plan_json)
            lines.append("```")

        return "\n".join(lines)
