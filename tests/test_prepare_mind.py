"""Smoke tests for the minimal MIND preparation layer."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from data_prep.prepare_mind import prepare_mind_interactions


class PrepareMindSmokeTest(unittest.TestCase):
    """Verify that small MIND-like raw files can be mapped into interaction rows."""

    def test_prepare_mind_interactions_returns_expected_fields(self) -> None:
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_mind_split(Path(temp_dir))
            interactions = prepare_mind_interactions(
                data_dir=data_dir,
                split="train",
                max_behavior_rows=2,
                max_news_rows=10,
                max_interactions=20,
            )

        self.assertIsInstance(interactions, list)
        self.assertTrue(interactions)
        required_fields = {"user_id", "item_id", "timestamp", "source", "role", "source_anchor"}
        for row in interactions:
            self.assertTrue(required_fields.issubset(row.keys()))
            self.assertIsInstance(row["timestamp"], int)

        timestamps = [row["timestamp"] for row in interactions]
        self.assertEqual(timestamps, sorted(timestamps))

    def test_prepare_mind_interactions_supports_history_time_modes(self) -> None:
        with TemporaryDirectory() as temp_dir:
            data_dir = self._write_toy_mind_split(Path(temp_dir))
            fixed_rows = prepare_mind_interactions(
                data_dir=data_dir,
                split="train",
                max_behavior_rows=1,
                include_positive_impressions=False,
                history_time_mode="fixed_backward_step",
                history_step_seconds=60,
            )
            same_time_rows = prepare_mind_interactions(
                data_dir=data_dir,
                split="train",
                max_behavior_rows=1,
                include_positive_impressions=False,
                history_time_mode="all_at_behavior_time",
            )

        fixed_by_item = {row["item_id"]: row["timestamp"] for row in fixed_rows}
        same_by_item = {row["item_id"]: row["timestamp"] for row in same_time_rows}
        behavior_time = int(datetime.strptime("11/14/2019 9:30:00 AM", "%m/%d/%Y %I:%M:%S %p").timestamp())

        self.assertEqual(same_by_item["N1"], behavior_time)
        self.assertEqual(same_by_item["N2"], behavior_time)
        self.assertEqual(fixed_by_item["N1"], behavior_time - 120)
        self.assertEqual(fixed_by_item["N2"], behavior_time - 60)
        self.assertLess(fixed_by_item["N1"], fixed_by_item["N2"])

    def _write_toy_mind_split(self, root: Path) -> Path:
        """Create a minimal MIND-like split for controlled smoke tests."""

        split_dir = root / "train"
        split_dir.mkdir(parents=True, exist_ok=True)
        (split_dir / "behaviors.tsv").write_text(
            "\n".join(
                [
                    "1\tU1\t11/14/2019 9:30:00 AM\tN1 N2\tN3-1 N4-0 N5-1",
                    "2\tU2\t11/14/2019 10:00:00 AM\tN2\tN6-1",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        (split_dir / "news.tsv").write_text(
            "\n".join(
                [
                    "N1\tc1\ts1\tTitle 1",
                    "N2\tc1\ts2\tTitle 2",
                    "N3\tc2\ts3\tTitle 3",
                    "N5\tc2\ts4\tTitle 5",
                    "N6\tc3\ts5\tTitle 6",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        return root


if __name__ == "__main__":
    unittest.main()
