import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import atc_contracts
import atc_input.manifest

PACKAGE = Path(atc_contracts.__file__).parent
PIPELINE_PACKAGES = {"atc_data", "atc_input", "atc_train"}


class ContractBoundaryTests(unittest.TestCase):
    def test_imports_only_the_standard_library(self):
        for path in PACKAGE.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    self.assertTrue(name.split(".")[0] in sys.stdlib_module_names, f"{path.name} imports {name}")

    def test_loading_does_not_pull_in_pipeline_packages(self):
        source = PACKAGE.parent
        loaded = subprocess.run(
            [sys.executable, "-c", "import sys, atc_contracts; print(sorted(sys.modules))"],
            capture_output=True, text=True, check=True, env={"PYTHONPATH": str(source)},
        ).stdout
        for name in PIPELINE_PACKAGES:
            self.assertNotIn(f"'{name}", loaded)

    def test_manifest_contract_has_no_reference_fields(self):
        for field in atc_contracts.FIELDS:
            self.assertFalse({"transcript", "reference", "gold", "text", "label"} & set(field.split("_")), field)

    def test_write_jsonl_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "rows.jsonl"
            atc_contracts.write_jsonl(path, [{"b": 1, "a": "é"}])
            self.assertEqual(path.read_text(encoding="utf-8"), json.dumps({"a": "é", "b": 1}, ensure_ascii=False) + "\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                atc_contracts.write_jsonl(path, [])

    def test_safe_token_rejects_path_segments(self):
        self.assertEqual(atc_contracts.safe_token("uwb-v0.1"), "uwb-v0.1")
        for value in ("", ".", "..", "../x", "a/b", "-x", "a b"):
            with self.assertRaises(ValueError):
                atc_contracts.safe_token(value)

    def test_atc_input_manifest_reexports_the_same_objects(self):
        for name in atc_input.manifest.__all__:
            self.assertIs(getattr(atc_input.manifest, name), getattr(atc_contracts, name))
