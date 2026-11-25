"""Dependency rules for the API, domain and integration layers."""
import ast
from pathlib import Path
import unittest


APP = Path(__file__).resolve().parents[1] / "app"


class ArchitectureTests(unittest.TestCase):
    def test_dependency_rules(self):
        for path in APP.rglob("*.py"):
            relative = path.relative_to(APP)
            layer = relative.parts[0]
            if layer not in {"api", "domain"}:
                continue
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom):
                    imports = [node.module or ""]
                elif isinstance(node, ast.Import):
                    imports = [alias.name for alias in node.names]
                else:
                    imports = []
                for name in imports:
                    with self.subTest(module=str(relative), dependency=name):
                        if layer == "api" and name.startswith("app.") and path.name != "deps.py":
                            self.assertTrue(name.startswith(("app.domain", "app.api", "app.infra.config")))
                        if layer == "api":
                            self.assertFalse(name.startswith(("sqlalchemy", "openai", "google", "azure", "httpx")))
                        if layer == "domain":
                            self.assertFalse(name.startswith(("app.api", "openai", "google", "azure", "httpx")))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    self.assertFalse(node.func.attr.startswith("_call_"), str(relative))
                    if layer == "domain":
                        self.assertNotIn(node.func.attr, ("query", "execute", "exec_driver_sql"), str(relative))
