import unittest
from pathlib import Path


class ScrapeWorkflowSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = (
            Path(__file__).resolve().parents[2]
            / ".github"
            / "workflows"
            / "scrape-data.yml"
        ).read_text(encoding="utf-8")

    def test_full_catalog_backup_precedes_scraper(self):
        self.assertLess(
            self.workflow.index("id: catalog_backup"),
            self.workflow.index("id: scraper"),
        )
        self.assertIn('cp data/tools.json "$RUNNER_TEMP/altstack-tools-before-scrape.json"', self.workflow)

    def test_restore_runs_even_when_scraper_fails(self):
        self.assertIn("if: always() && steps.catalog_backup.outcome == 'success'", self.workflow)
        self.assertIn("SCRAPER_OUTCOME: ${{ steps.scraper.outcome }}", self.workflow)
        self.assertIn('cp "$BACKUP" data/tools.json', self.workflow)
        self.assertIn("no PR will be created", self.workflow)


if __name__ == "__main__":
    unittest.main()
