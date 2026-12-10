import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class BundledTemplateTests(unittest.TestCase):
    def test_full_and_minified_bundles_match_all_docker_deploy_sources(self):
        full = json.loads((ROOT / "data" / "bundled-docker-templates.json").read_text(encoding="utf-8"))
        compact = json.loads((ROOT / "data" / "bundled-docker-templates-min.json").read_text(encoding="utf-8"))
        self.assertEqual(full, compact)

        source_root = ROOT / "docker-deploy"
        self.assertEqual(len(full), len([p for p in source_root.iterdir() if p.is_dir()]))
        for slug, content in full.items():
            compose_path = source_root / slug / "docker-compose.yml"
            self.assertTrue(compose_path.is_file(), f"Missing Compose source for bundled template: {slug}")
            self.assertEqual(
                content.replace("\r\n", "\n"),
                compose_path.read_text(encoding="utf-8").replace("\r\n", "\n"),
                f"Bundled Compose content is stale for {slug}",
            )


if __name__ == "__main__":
    unittest.main()
