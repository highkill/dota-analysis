"""Unit & integration tests for Module 6 (`src/pipelines/`):
Verifies end-to-end orchestration across Modules 1 -> 2 -> 5 -> 3 -> 4 offline without network calls.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.database import MatchRepository, RetentionPolicy
from src.pipelines import PeriodicReportPipeline, SingleMatchReviewPipeline


class TestModule6Pipelines(unittest.TestCase):
    def test_end_to_end_single_match_and_periodic_report_pipeline(self) -> None:
        real_path = Path("data/raw/matches/9159817415.json")
        if not real_path.exists():
            return
        cfg = json.loads(Path("config/profile.json").read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            repo = MatchRepository(
                db_path=tdir / "test_hist.db",
                detail_dir=tdir / "details",
                replays_dir=tdir / "replays",
                traces_dir=tdir / "traces",
                retention_policy=RetentionPolicy(keep_recent_full=5, sample_every_n=3),
            )

            single_pipe = SingleMatchReviewPipeline(cfg, repo=repo)
            fb, rep, paths = single_pipe.process_match(
                9159817415,
                with_dem=False,
                pin=True,
                out_dir=tdir / "out_matches",
            )
            self.assertEqual(fb.match_id, 9159817415)
            self.assertTrue(Path(paths["md"]).exists())
            self.assertTrue(Path(paths["html"]).exists())
            self.assertIn(9159817415, repo.get_pinned_ids())

            report_pipe = PeriodicReportPipeline(
                cfg,
                repo=repo,
                reports_dir=tdir / "reports",
                journal_dir=tdir / "journal",
            )
            out_paths = report_pipe.run(snapshot_tag="unit_test_v2_snap", with_dem_on_featured=False)
            self.assertTrue(Path(out_paths["latest_dashboard_html"]).exists())
            self.assertTrue(Path(out_paths["growth_log_md"]).exists())
            ledger_txt = Path(out_paths["growth_log_md"]).read_text(encoding="utf-8")
            self.assertIn("本周期做得好、需继续保持的优势高光", ledger_txt)


if __name__ == "__main__":
    unittest.main()
