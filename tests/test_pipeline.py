import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from run_pipeline import run  # noqa: E402

class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = run()

    def test_dedup_removes_duplicate_order(self):
        # 401 raw rows (400 + 1 deliberate duplicate) -> 400 orders in mart
        self.assertEqual(self.s["raw"]["orders"], 401)
        self.assertEqual(self.s["fct_orders"], 400)

    def test_revenue_positive(self):
        self.assertGreater(self.s["completed_revenue"], 0)

    def test_scd2_history(self):
        # 60 current rows + 3 historical rows after the change batch
        self.assertEqual(self.s["scd2_total_rows"], 63)

    def test_quality_checks(self):
        self.assertEqual(self.s["quality_checks_passed"], 6)

if __name__ == "__main__":
    unittest.main()
