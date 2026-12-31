"""Unit tests for Module 1 (`src/ingestion/`):
Verifies OpenDota JSON normalization (L2_PARSED vs L1_BASIC), RawMatchBundle serialization round-trip,
local/cached `.trace.json` L3_DEM enrichment, and real cached match JSON compatibility.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.ingestion import DataTier, DemIngestor, OpenDotaIngestor, RawMatchBundle


class TestModule1Ingestion(unittest.TestCase):
    def setUp(self) -> None:
        self.fake_constants = {
            "patches_map": {59: "7.42"},
            "heroes_map": {
                119: {"id": 119, "name": "npc_dota_hero_dark_willow"},
                121: {"id": 121, "name": "npc_dota_hero_grimstroke"},
            },
            "item_ids_map": {1: "blink", 102: "force_staff", 1854: "consecrated_wraps"},
            "facets_map": {},
        }
        self.ingestor = OpenDotaIngestor(constants_ctx=self.fake_constants)

    def test_l1_basic_vs_l2_parsed_tier_detection(self) -> None:
        unparsed_json = {
            "match_id": 9001,
            "start_time": 1798000000,
            "duration": 2100,
            "radiant_win": True,
            "patch": 59,
            "lobby_type": 7,
            "game_mode": 22,
            "players": [
                {"player_slot": 3, "account_id": 173389887, "hero_id": 119, "kills": 4, "deaths": 5, "assists": 18, "item_0": 1}
            ],
        }
        b1 = self.ingestor.normalize_match_json(unparsed_json)
        self.assertEqual(b1.data_tier, DataTier.L1_BASIC)
        self.assertEqual(b1.patch_name, "7.42")
        me = b1.find_player(173389887)
        self.assertIsNotNone(me)
        self.assertEqual(me.final_items, ["blink"])

        parsed_json = dict(unparsed_json)
        parsed_json["version"] = 22
        parsed_json["radiant_gold_adv"] = [0, 200, -500, 1200]
        parsed_json["players"] = [
            {
                "player_slot": 3,
                "account_id": 173389887,
                "hero_id": 119,
                "lh_t": [0, 2, 5, 8],
                "purchase_log": [{"time": 450, "key": "boots"}],
                "item_uses": {"famango": 2, "smoke_of_deceit": 4},
            }
        ]
        b2 = self.ingestor.normalize_match_json(parsed_json)
        self.assertEqual(b2.data_tier, DataTier.L2_PARSED)
        self.assertEqual(b2.find_player(173389887).item_uses["famango"], 2)

        # Round-trip dict serialization
        restored = RawMatchBundle.from_dict(b2.to_dict())
        self.assertEqual(restored.match_id, 9001)
        self.assertEqual(restored.find_player(173389887).hero_npc, "npc_dota_hero_dark_willow")

    def test_l3_dem_trace_enrichment_and_graceful_fallback(self) -> None:
        base_json = {
            "match_id": 9002,
            "start_time": 1798000100,
            "duration": 1800,
            "radiant_win": False,
            "patch": 59,
            "version": 22,
            "players": [{"player_slot": 3, "account_id": 173389887, "hero_id": 121, "lh_t": [0, 1, 3]}],
        }
        bundle = self.ingestor.normalize_match_json(base_json)
        with tempfile.TemporaryDirectory() as tmp:
            dem_ing = DemIngestor(replays_dir=Path(tmp) / "replays", traces_dir=Path(tmp) / "traces")
            # No .dem and no trace -> stays L2_PARSED without error
            dem_ing.enrich_bundle(bundle, auto_download=False)
            self.assertEqual(bundle.data_tier, DataTier.L2_PARSED)

            # Write mock Clarity .trace.json -> upgrades to L3_DEM
            trace_file = dem_ing.get_cached_trace_path(9002)
            trace_file.write_text(
                json.dumps(
                    {
                        "schema_version": 4,
                        "game_start_time": 90,
                        "tick_count": 2,
                        "tick_positions": {
                            "100": [{"slot": 3, "hero_id": 121, "x": 85.4, "y": 162.1, "hp": 620, "max_hp": 680, "mana": 310, "max_mana": 400, "alive": True, "level": 2}]
                        },
                        "combat_sub_ticks": {
                            "401": [[3, 8560, 16230, 91, 1], [5, 8800, 16000, 100, 1]]
                        },
                        "dem_towers": [
                            {"team": 2, "key": "dota_goodguys_tower1_mid", "x": 102.5, "y": 103.8}
                        ],
                        "dem_lane_events": [
                            {"time_sec": 105, "event_type": "neutral_pull", "wave_side": "radiant_wave", "detail": "pull"}
                        ],
                        "dem_combat_events": [
                            {"time_sec": 102, "time_ms": 102250, "kind": "ability", "slot": 3, "attacker": "npc_dota_hero_grimstroke", "ability": "grimstroke_dark_artistry", "target": "npc_dota_hero_slark", "target_illusion": False},
                            {"time_sec": 102, "time_ms": 102420, "kind": "attack", "slot": 3, "target_slot": 5, "value": 54}
                        ],
                    }
                ),
                encoding="utf-8",
            )
            dem_ing.enrich_bundle(bundle, auto_download=False)
            self.assertEqual(bundle.data_tier, DataTier.L3_DEM)
            self.assertEqual(bundle.game_start_time, 90)
            self.assertEqual(bundle.combat_sub_tick_scale, 100.0)
            self.assertIn("100", bundle.tick_positions)
            self.assertIn("401", bundle.combat_sub_ticks)
            self.assertEqual(len(bundle.dem_towers), 1)
            self.assertEqual(len(bundle.dem_lane_events), 1)
            self.assertEqual(len(bundle.dem_combat_events), 2)
            self.assertEqual(bundle.dem_combat_events[0]["ability"], "grimstroke_dark_artistry")

    def test_real_cached_match_9159817415_if_present(self) -> None:
        real_path = Path("data/raw/matches/9159817415.json")
        if not real_path.exists():
            return
        real_ingestor = OpenDotaIngestor()
        raw = json.loads(real_path.read_text(encoding="utf-8"))
        bundle = real_ingestor.normalize_match_json(raw)
        self.assertEqual(bundle.data_tier, DataTier.L2_PARSED)
        self.assertEqual(len(bundle.players), 10)
        me = bundle.find_player(173389887)
        self.assertIsNotNone(me)
        self.assertEqual(me.hero_id, 119)
        self.assertGreaterEqual(len(bundle.raw_teamfights), 5)


if __name__ == "__main__":
    unittest.main()
