"""AST-based security validator for LLM-generated transformation programs.

Rules enforced:
- No import statements of any kind
- No file / network / database I/O
- No exec, eval, compile, __import__
- No getattr, setattr, delattr
- No open, __builtins__
- No attribute access that chains to dangerous calls (e.g. `.execute()`)
- Only in-memory pandas DataFrame operations are permitted.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field


# ── Forbidden identifiers ─────────────────────────────────

_FORBIDDEN_NAMES: set[str] = {
    "exec",
    "eval",
    "compile",
    "open",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "hasattr",
    "__builtins__",
    "globals",
    "locals",
    "vars",
    "breakpoint",
    "input",
}

# Function names that imply I/O or dangerous operations
_FORBIDDEN_FUNCTION_CALLS: set[str] = {
    "exec",
    "eval",
    "compile",
    "open",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "hasattr",
    "globals",
    "locals",
    "vars",
    "breakpoint",
    "input",
    "print",                # print can be used to leak data
}

# Attribute chains that are dangerous
_FORBIDDEN_ATTRS: set[str] = {
    "execute",              # SQLAlchemy cursor/connection
    "executemany",
    "executescript",
    "connect",              # database connection
    "cursor",
}

_FORBIDDEN_CHAIN_COMPONENTS: set[str] = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "urllib",
    "http",
    "requests",
    "sqlalchemy",
    "psycopg",
    "sqlite",
    "pathlib",
    "importlib",
    "builtins",
    "ctypes",
}

# Allowed top-level module aliases (the only things the sandbox provides)
_ALLOWED_IMPORTS: set[str] = {"pandas", "numpy", "math", "statistics", "datetime", "json"}


@dataclass
class ValidationResult:
    """Outcome of an AST validation pass."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_message(self) -> str:
        """Human-readable summary for feeding back to the LLM."""
        if self.is_valid:
            return "AST validation passed."
        lines = ["AST validation FAILED — the following issues were found:"]
        for i, err in enumerate(self.errors, 1):
            lines.append(f"  {i}. {err}")
        return "\n".join(lines)


class ASTValidator(ast.NodeVisitor):
    """Walk every AST node and reject dangerous patterns."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    # ── top-level entry ────────────────────────────────────

    def validate(self, code: str) -> ValidationResult:
        """Parse *code* and run all checks.  Returns a ValidationResult."""
        self.errors.clear()
        self.warnings.clear()

        # 1. Syntax check
        try:
            tree = ast.parse(code, mode="exec")
        except SyntaxError as exc:
            return ValidationResult(
                is_valid=False,
                errors=[f"Syntax error at line {exc.lineno}, col {exc.offset}: {exc.msg}"],
            )

        # 2. Walk the tree
        self.visit(tree)

        # 3. Additional: check for remaining disallowed patterns not caught
        #    by the visitor (e.g. string-based dynamic access)
        self._check_code_strings(code)

        return ValidationResult(
            is_valid=len(self.errors) == 0,
            errors=list(self.errors),
            warnings=list(self.warnings),
        )

    # ── forbidden nodes ────────────────────────────────────

    def visit_Import(self, node: ast.Import) -> None:
        """Reject ALL import statements."""
        names = ", ".join(a.name for a in node.names)
        self.errors.append(
            f"Line {node.lineno}: 'import {names}' is forbidden. "
            "The transformation program runs in a sandbox with pandas/numpy pre-loaded."
        )

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """Reject ALL 'from X import Y' statements."""
        module = node.module or "?"
        names = ", ".join(a.name for a in node.names)
        self.errors.append(
            f"Line {node.lineno}: 'from {module} import {names}' is forbidden."
        )

    def visit_Call(self, node: ast.Call) -> None:
        """Reject calls to dangerous functions or methods."""
        # Direct calls: exec(...), open(...), etc.
        if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_FUNCTION_CALLS:
            self.errors.append(
                f"Line {node.lineno}: call to '{node.func.id}()' is forbidden."
            )

        # Attribute calls: conn.execute(...), obj.__import__(...)
        if isinstance(node.func, ast.Attribute):
            attr_name = node.func.attr
            if attr_name in _FORBIDDEN_ATTRS:
                self.errors.append(
                    f"Line {node.lineno}: call to '.{attr_name}()' is forbidden "
                    "(database / I/O access)."
                )
            if attr_name.startswith("__") and attr_name.endswith("__"):
                self.errors.append(
                    f"Line {node.lineno}: call to dunder method '.{attr_name}()' is forbidden."
                )

        # Chained attribute access on dangerous objects
        if isinstance(node.func, ast.Attribute):
            self._check_dangerous_chain(node.func, node.lineno)

        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        """Block access to dangerous attributes."""
        if node.attr in _FORBIDDEN_ATTRS:
            self.errors.append(
                f"Line {node.lineno}: access to '.{node.attr}' is forbidden."
            )
        if node.attr.startswith("__") and node.attr.endswith("__"):
            self.errors.append(
                f"Line {node.lineno}: dunder attribute '.{node.attr}' is forbidden."
            )
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:
        """Warn about references to dangerous builtins."""
        if node.id in _FORBIDDEN_NAMES:
            self.errors.append(
                f"Line {node.lineno}: reference to '{node.id}' is forbidden."
            )
        self.generic_visit(node)

    # ── helpers ────────────────────────────────────────────

    def _check_dangerous_chain(self, node: ast.Attribute, lineno: int) -> None:
        """Detect patterns like os.system, subprocess.run, etc."""
        parts: list[str] = []
        current: ast.expr = node
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
        chain = ".".join(reversed(parts)).lower()

        if any(part in _FORBIDDEN_CHAIN_COMPONENTS for part in chain.split(".")):
            self.errors.append(f"Line {lineno}: '{chain}' access is forbidden.")

    def _check_code_strings(self, code: str) -> None:
        """Scan the raw code string for suspicious patterns that AST might not flag."""
        lower = code.lower()
        suspicious = [
            ("__import__(", "string-based import"),
            ("eval(", "eval call"),
            ("exec(", "exec call"),
            ("subprocess", "subprocess reference"),
            ("importlib", "importlib reference"),
            ("pdb.", "debugger reference"),
        ]
        for pattern, desc in suspicious:
            if pattern in lower:
                self.warnings.append(
                    f"Code contains suspicious pattern '{desc}': '{pattern}'"
                )


# ── convenience function ──────────────────────────────────

def validate_transformation_code(code: str) -> ValidationResult:
    """Run the AST validator on *code* and return the result."""
    validator = ASTValidator()
    return validator.validate(code)
