import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml import rank_careers

class CareerRankingTests(unittest.TestCase):
    def test_skill_matches_are_explained(self):
        ranked = rank_careers(["Python", "SQL"], ["research"])
        data = next(x for x in ranked if x["id"] == "data-analyst")
        self.assertEqual(data["matched"], ["Python", "SQL"])
        self.assertIn("Statistics", data["missing"])

    def test_results_are_sorted_and_bounded(self):
        ranked = rank_careers(["React", "JavaScript", "CSS", "HTML", "Git"], ["design"])
        self.assertEqual(ranked, sorted(ranked, key=lambda x: x["score"], reverse=True))
        self.assertTrue(all(0 <= x["score"] <= 100 for x in ranked))

    def test_empty_profile_does_not_claim_full_fit(self):
        ranked = rank_careers([], [])
        self.assertTrue(all(x["score"] == 0 for x in ranked))

if __name__ == "__main__":
    unittest.main()
