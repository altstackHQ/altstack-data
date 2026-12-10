import json
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sentinel import create_snapshot, restore_snapshot


class SentinelTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.catalog_path = self.root / "tools.json"
        self.snapshot_path = self.root / "snapshot.json"
        self.original = [
            {
                "slug": "alpha",
                "tags": ["database", "self-hosted"],
                "alternatives": ["beta"],
                "stars": 10,
            },
            {"slug": "beta", "tags": [], "alternatives": [], "stars": 20},
        ]
        self.write_catalog(self.original)

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_catalog(self, value):
        self.catalog_path.write_text(json.dumps(value), encoding="utf-8")

    def read_catalog(self):
        return json.loads(self.catalog_path.read_text(encoding="utf-8"))

    def test_snapshot_captures_non_empty_curated_fields(self):
        count = create_snapshot(self.catalog_path, self.snapshot_path)
        snapshot = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(count, 1)
        self.assertEqual(snapshot["records"]["alpha"]["tags"], self.original[0]["tags"])
        self.assertEqual(snapshot["records"]["alpha"]["alternatives"], ["beta"])
        self.assertNotIn("beta", snapshot["records"])

    def test_restore_recovers_deleted_and_changed_curated_fields(self):
        create_snapshot(self.catalog_path, self.snapshot_path)
        changed = self.read_catalog()
        changed[0]["tags"] = []
        changed[0]["alternatives"] = ["wrong-target"]
        changed[0]["stars"] = 99
        self.write_catalog(changed)

        restored = restore_snapshot(self.catalog_path, self.snapshot_path)
        actual = self.read_catalog()
        self.assertEqual(set(restored), {"alpha: tags", "alpha: alternatives"})
        self.assertEqual(actual[0]["tags"], ["database", "self-hosted"])
        self.assertEqual(actual[0]["alternatives"], ["beta"])
        self.assertEqual(actual[0]["stars"], 99)

    def test_restore_is_noop_when_curated_fields_are_unchanged(self):
        create_snapshot(self.catalog_path, self.snapshot_path)
        self.assertEqual(restore_snapshot(self.catalog_path, self.snapshot_path), [])

    def test_restore_handles_missing_curated_fields(self):
        create_snapshot(self.catalog_path, self.snapshot_path)
        changed = self.read_catalog()
        del changed[0]["tags"]
        del changed[0]["alternatives"]
        self.write_catalog(changed)

        restore_snapshot(self.catalog_path, self.snapshot_path)
        actual = self.read_catalog()
        self.assertEqual(actual[0]["tags"], ["database", "self-hosted"])
        self.assertEqual(actual[0]["alternatives"], ["beta"])

    def test_rejects_non_array_catalog(self):
        self.catalog_path.write_text('{"tools": []}', encoding="utf-8")
        with self.assertRaises(ValueError):
            create_snapshot(self.catalog_path, self.snapshot_path)

    def test_rejects_duplicate_slugs(self):
        self.write_catalog([{"slug": "dup"}, {"slug": "dup"}])
        with self.assertRaises(ValueError):
            create_snapshot(self.catalog_path, self.snapshot_path)

    def test_rejects_catalog_that_lost_a_snapshotted_record(self):
        create_snapshot(self.catalog_path, self.snapshot_path)
        self.write_catalog([{"slug": "beta", "tags": [], "alternatives": []}])

        with self.assertRaisesRegex(ValueError, "missing snapshotted records"):
            restore_snapshot(self.catalog_path, self.snapshot_path)

    def test_rejects_snapshot_with_invalid_curated_field_shape(self):
        create_snapshot(self.catalog_path, self.snapshot_path)
        snapshot = json.loads(self.snapshot_path.read_text(encoding="utf-8"))
        snapshot["records"]["alpha"]["tags"] = "not-a-list"
        self.snapshot_path.write_text(json.dumps(snapshot), encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "must be a non-empty list"):
            restore_snapshot(self.catalog_path, self.snapshot_path)

    def test_rejects_malformed_snapshot(self):
        self.snapshot_path.write_text('{"schema_version": 999, "records": {}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            restore_snapshot(self.catalog_path, self.snapshot_path)


if __name__ == "__main__":
    unittest.main()
