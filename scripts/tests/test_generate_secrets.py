import importlib.util
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "generate-secrets.py"
SPEC = importlib.util.spec_from_file_location("generate_secrets", SCRIPT_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)
generate_env_file = MODULE.generate_env_file
parse_variables = MODULE.parse_variables


class GenerateSecretsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_variables_validates_names_and_preserves_order(self):
        self.assertEqual(
            parse_variables("POSTGRES_PASSWORD, SECRET_KEY"),
            ["POSTGRES_PASSWORD", "SECRET_KEY"],
        )

    def test_rejects_empty_variable_list(self):
        with self.assertRaises(ValueError):
            parse_variables(" , ")

    def test_rejects_invalid_variable_names(self):
        with self.assertRaises(ValueError):
            parse_variables("POSTGRES-PASSWORD")

    def test_rejects_duplicate_variable_names(self):
        with self.assertRaises(ValueError):
            parse_variables("SECRET_KEY,SECRET_KEY")

    def test_generates_distinct_high_entropy_values_without_printing_them(self):
        output = self.root / ".env"
        generate_env_file(["POSTGRES_PASSWORD", "SECRET_KEY"], output)
        lines = output.read_text(encoding="utf-8").splitlines()
        values = [line.split("=", 1)[1] for line in lines]
        self.assertEqual(len(values), 2)
        self.assertNotEqual(values[0], values[1])
        self.assertTrue(all(len(value) >= 40 for value in values))
        self.assertTrue(all(value.isascii() for value in values))

    @unittest.skipIf(os.name == "nt", "POSIX permission bits are not available on Windows")
    def test_creates_owner_only_file(self):
        output = self.root / ".env"
        generate_env_file(["SECRET_KEY"], output)
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)

    def test_refuses_to_overwrite_existing_file(self):
        output = self.root / ".env"
        output.write_text("KEEP_ME=unchanged\n", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            generate_env_file(["SECRET_KEY"], output)
        self.assertEqual(output.read_text(encoding="utf-8"), "KEEP_ME=unchanged\n")


if __name__ == "__main__":
    unittest.main()
