"""Unit tests for SQLite deduplication, match filtering, benchmark interpolation, and trend tracking."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.benchmark_manager import interpolate_percentile, value_at_percentile
from src.storage import DotaStorage, classify_queue_category, infer_player_role
from src.sync_service import is_valid_competitive_match
from src.trend_tracker import compare_halves, compute_rolling_series, evaluate_training_goal


class TestDotaAnalysisCore(unittest.TestCase):
    def test_match_filtering_rules(self) -> None:
        # Exclude RPG (15), Event (19), Turbo (23), Short (<600s)
        self.assertFalse(is_valid_competitive_match({"game_mode": 15, "lobby_type": 0, "duration": 1800})[0])
        self.assertFalse(is_valid_competitive_match({"game_mode": 19, "lobby_type": 0, "duration": 1800})[0])
        self.assertFalse(is_valid_competitive_match({"game_mode": 23, "lobby_type": 0, "duration": 1200})[0])
        self.assertFalse(is_valid_competitive_match({"game_mode": 22, "lobby_type": 7, "duration": 450})[0])

        # Include Ranked AP (7/22), Random Draft Party (0/3), Practice Lobby CM Inhouse League (1/2), Tournament (2/2)
        self.assertTrue(is_valid_competitive_match({"game_mode": 22, "lobby_type": 7, "duration": 2100})[0])
        self.assertTrue(is_valid_competitive_match({"game_mode": 3, "lobby_type": 0, "duration": 2400})[0])
        self.assertTrue(is_valid_competitive_match({"game_mode": 2, "lobby_type": 1, "duration": 2500})[0])
        self.assertTrue(is_valid_competitive_match({"game_mode": 2, "lobby_type": 2, "duration": 2600})[0])

        # Exclude manually blacklisted noisy match IDs
        ok_excl, reason_excl = is_valid_competitive_match(
            {"match_id": 9175860392, "game_mode": 22, "lobby_type": 7, "duration": 1620},
            excluded_match_ids={9175860392},
        )
        self.assertFalse(ok_excl)
        self.assertIn("excluded_match_id:9175860392", reason_excl)

    def test_queue_classification(self) -> None:
        self.assertEqual(classify_queue_category(7, 22, 1, 0)[0], "solo_ranked")
        self.assertEqual(classify_queue_category(7, 22, 3, 0)[0], "party_ranked")
        self.assertEqual(classify_queue_category(1, 2, 5, 16500)[0], "inhouse_league")
        self.assertEqual(classify_queue_category(9, 2, 5, 0)[0], "inhouse_league")

    def test_pos4_role_inference(self) -> None:
        teammates = [
            {"player_slot": 0, "last_hits": 310, "net_worth": 24000, "lane_role": 1, "obs_placed": 0, "sen_placed": 0},
            {"player_slot": 1, "last_hits": 260, "net_worth": 21000, "lane_role": 2, "obs_placed": 1, "sen_placed": 1},
            {"player_slot": 2, "last_hits": 190, "net_worth": 17500, "lane_role": 3, "obs_placed": 0, "sen_placed": 1},
            {"player_slot": 3, "last_hits": 58, "net_worth": 10500, "lane_role": 3, "obs_placed": 3, "sen_placed": 7},
            {"player_slot": 4, "last_hits": 25, "net_worth": 7200, "lane_role": 1, "obs_placed": 11, "sen_placed": 15},
        ]
        self.assertEqual(infer_player_role(teammates[3], teammates), 4)
        self.assertEqual(infer_player_role(teammates[4], teammates), 5)
        self.assertEqual(infer_player_role(teammates[0], teammates), 1)

    def test_sqlite_upsert_deduplication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_file = Path(tmp) / "test.db"
            store = DotaStorage(db_file)
            sample_detail = {
                "match_id": 8000000001,
                "start_time": 1760000000,
                "duration": 2400,
                "radiant_win": True,
                "patch": 56,
                "lobby_type": 7,
                "game_mode": 22,
                "version": 21,
                "players": [
                    {
                        "account_id": 173389887,
                        "player_slot": 3,
                        "hero_id": 119,
                        "hero_variant": 1,
                        "kills": 5,
                        "deaths": 4,
                        "assists": 21,
                        "gold_per_min": 365,
                        "xp_per_min": 520,
                        "net_worth": 13500,
                        "last_hits": 52,
                        "hero_damage": 18500,
                        "lane": 3,
                        "lane_role": 3,
                        "obs_placed": 4,
                        "sen_placed": 9,
                        "observer_kills": 3,
                        "lh_t": [0] * 10 + [18],
                        "purchase_log": [
                            {"time": 420, "key": "arcane_boots"},
                            {"time": 910, "key": "cyclone"},
                        ],
                    },
                    {"account_id": 1, "player_slot": 0, "hero_id": 8, "kills": 12, "deaths": 3, "assists": 8, "last_hits": 320, "net_worth": 25000, "hero_damage": 30000, "lane": 1, "lane_role": 1},
                    {"account_id": 2, "player_slot": 1, "hero_id": 13, "kills": 10, "deaths": 4, "assists": 12, "last_hits": 250, "net_worth": 21000, "hero_damage": 28000, "lane": 2, "lane_role": 2},
                    {"account_id": 3, "player_slot": 2, "hero_id": 29, "kills": 6, "deaths": 5, "assists": 18, "last_hits": 180, "net_worth": 17000, "hero_damage": 19000, "lane": 3, "lane_role": 3},
                    {"account_id": 4, "player_slot": 4, "hero_id": 5, "kills": 2, "deaths": 8, "assists": 20, "last_hits": 20, "net_worth": 7500, "hero_damage": 9000, "lane": 1, "lane_role": 1, "obs_placed": 12, "sen_placed": 14},
                    {"account_id": 5, "player_slot": 128, "hero_id": 41, "kills": 8, "deaths": 7, "assists": 5, "lane": 3, "kills_log": [{"time": 350, "key": "npc_dota_hero_dark_willow"}]},
                ],
            }
            ctx = {
                "patches_map": {56: "7.38"},
                "heroes_map": {119: {"id": 119, "name": "npc_dota_hero_dark_willow"}},
                "item_ids_map": {},
                "facets_map": {(119, 1): "Throwing Shade"},
            }
            store.upsert_match_from_detail(173389887, sample_detail, constants_ctx=ctx)
            # Upsert a second time to verify primary-key deduplication
            store.upsert_match_from_detail(173389887, sample_detail, constants_ctx=ctx)
            rows = store.get_matches()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["detected_role"], 4)
            self.assertEqual(rows[0]["first_core_item"], "cyclone")
            self.assertEqual(rows[0]["first_core_time_sec"], 910)
            self.assertEqual(rows[0]["deaths_before_10"], 1)

    def test_benchmark_interpolation_and_trends(self) -> None:
        curve = [
            {"percentile": 0.2, "value": 250},
            {"percentile": 0.5, "value": 340},
            {"percentile": 0.8, "value": 430},
        ]
        self.assertAlmostEqual(interpolate_percentile(385, curve), 0.65, places=2)
        self.assertAlmostEqual(value_at_percentile(0.5, curve), 340.0, places=1)

        self.assertEqual(evaluate_training_goal("<=", 8.0, 6.0, 5.8), "achieved")
        self.assertEqual(evaluate_training_goal("<=", 8.0, 6.0, 7.1), "improving")
        self.assertEqual(evaluate_training_goal(">=", 55.0, 63.0, 54.0), "needs_work")

        fake_matches = [
            {"match_id": 100 - i, "match_date": "2026-12-01", "hero_cn_name": "邪影芳灵", "win": i % 2, "deaths": 5 + (i % 3), "kda_ratio": 3.2, "kill_participation": 0.64, "gold_per_min": 350, "first_core_time_sec": 920, "deaths_before_10": 1}
            for i in range(12)
        ]
        rolling = compute_rolling_series(fake_matches, window=5)
        self.assertEqual(len(rolling), 12)
        cmp_res = compare_halves(fake_matches)
        self.assertTrue(cmp_res["available"])


if __name__ == "__main__":
    unittest.main()
