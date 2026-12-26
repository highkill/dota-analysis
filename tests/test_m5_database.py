"""Unit tests for Module 5 (`src/database/`):
Verifies two-tier persistence (Permanent SQLite + Sliding DetailStore),
RetentionPolicy (`keep_recent_full=10`, `sample_every_n=5`, `pinned` exemption),
and permanent retention of global metrics even after detail bundles are evicted.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.database import MatchRepository, RetentionPolicy
from src.features import FeatureBuilder
from src.ingestion import OpenDotaIngestor


class TestModule5Database(unittest.TestCase):
    def _make_dummy_bundles(self, ing: OpenDotaIngestor, fb_builder: FeatureBuilder, mid: int, start_ts: int):
        raw_json = {
            "match_id": mid,
            "start_time": start_ts,
            "duration": 2000,
            "radiant_win": (mid % 2 == 0),
            "patch": 59,
            "lobby_type": 7,
            "game_mode": 22,
            "version": 22,
            "players": [
                {
                    "player_slot": 3,
                    "account_id": 173389887,
                    "hero_id": 119,
                    "kills": 4,
                    "deaths": 5,
                    "assists": 18,
                    "gold_per_min": 340,
                    "xp_per_min": 520,
                    "lh_t": [0, 2, 4],
                    "purchase_log": [{"time": 900, "key": "essence_distiller"}],
                }
            ],
        }
        raw_b = ing.normalize_match_json(raw_json)
        feat_b = fb_builder.build_features(raw_b, account_id=173389887)
        return raw_b, feat_b

    def test_tiered_retention_recent10_sample5_and_pinned(self) -> None:
        fake_const = {
            "patches_map": {59: "7.42"},
            "heroes_map": {119: {"id": 119, "name": "npc_dota_hero_dark_willow"}},
            "item_ids_map": {},
            "facets_map": {},
        }
        ing = OpenDotaIngestor(constants_ctx=fake_const)
        fb_builder = FeatureBuilder()

        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            repo = MatchRepository(
                db_path=tpath / "history.db",
                detail_dir=tpath / "detail_store",
                replays_dir=tpath / "replays",
                traces_dir=tpath / "traces",
                retention_policy=RetentionPolicy(keep_recent_full=10, sample_every_n=5),
            )

            # Insert 22 matches chronologically: IDs 1001 (oldest) .. 1022 (newest)
            for i in range(1, 23):
                mid = 1000 + i
                rb, fb = self._make_dummy_bundles(ing, fb_builder, mid, 1790000000 + i * 3600)
                # Pin match 1002 (very old, not on sample boundary, must still survive!)
                repo.save_match_artifacts(rb, fb, pin=(mid == 1002), pin_note="阿哇杯收藏局")
                repo.save_tactical_metrics(
                    {
                        "match_id": mid,
                        "data_tier": fb.data_tier,
                        "ahead_score": 75,
                        "even_score": 70,
                        "deficit_score": 68,
                    }
                )

            res = repo.enforce_retention()

            # 1. ALL 22 matches MUST remain permanently in SQLite `matches` & `match_tactical_metrics`!
            all_db_matches = repo.get_matches()
            self.assertEqual(len(all_db_matches), 22)
            self.assertEqual(len(repo.get_tactical_metrics()), 22)

            # 2. Recent 10 matches (1022 down to 1013) MUST still have full FeatureBundle on disk
            for mid in range(1013, 1023):
                self.assertIsNotNone(repo.load_feature_bundle(mid), f"Recent match {mid} should be kept")

            # 3. Pinned match 1002 MUST be exempted and still on disk!
            self.assertIsNotNone(repo.load_feature_bundle(1002), "Pinned match 1002 must survive retention")

            # 4. Sampled older matches: ordered_desc indices 10..21 correspond to 1012..1001.
            #    older_offset=4 -> idx=14 -> match 1008 (5th older match) KEPT!
            #    older_offset=9 -> idx=19 -> match 1003 (10th older match) KEPT!
            self.assertIsNotNone(repo.load_feature_bundle(1008), "5th older sampled match 1008 should be kept")
            self.assertIsNotNone(repo.load_feature_bundle(1003), "10th older sampled match 1003 should be kept")

            # 5. Non-recent, non-sampled, non-pinned match (e.g. 1011, 1005) MUST be evicted from detail_store!
            self.assertIsNone(repo.load_feature_bundle(1011))
            self.assertIsNone(repo.load_feature_bundle(1005))
            self.assertIn(1011, res["evicted"])


if __name__ == "__main__":
    unittest.main()
