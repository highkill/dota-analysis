"""Unit tests for Module 2 (`src/features/`):
Verifies 7.42 map geometry zones, L3_DEM & L2_PARSED feature building, TeamfightEpisode,
DeathContext (first-allied-death, unused save items, L3 isolation), WardLifecycle lifespan,
MinuteMacroSlice (AHEAD/EVEN/DEFICIT + babysit/enemy-half %), and real match 9159817415 extraction.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.features import (
    FeatureBuilder,
    MacroState,
    MatchFeatureBundle,
    classify_map_zone,
    is_pull_or_camp_block_zone,
    is_standard_cliff_ward,
)
from src.ingestion import OpenDotaIngestor


class TestModule2Features(unittest.TestCase):
    def test_map_geometry_zones_and_cliffs(self) -> None:
        self.assertTrue(is_standard_cliff_ward(146.5, 155.8))   # Dire main jungle pillar
        self.assertFalse(is_standard_cliff_ward(139.0, 149.0))  # Non-standard tree ward
        self.assertTrue(is_pull_or_camp_block_zone(97.8, 165.0)[0])  # Top pull camp

        z_key, z_cn, is_enemy, is_cliff = classify_map_zone(146.5, 155.8, is_radiant_player=True)
        self.assertEqual(z_key, "enemy_jungle")
        self.assertTrue(is_enemy)
        self.assertTrue(is_cliff)

    def test_l3_dem_full_feature_derivation(self) -> None:
        fake_const = {
            "patches_map": {59: "7.42"},
            "heroes_map": {
                121: {"id": 121, "name": "npc_dota_hero_grimstroke"},
                29: {"id": 29, "name": "npc_dota_hero_tidehunter"},
                41: {"id": 41, "name": "npc_dota_hero_faceless_void"},
            },
            "item_ids_map": {254: "glimmer_cape"},
            "facets_map": {},
        }
        ing = OpenDotaIngestor(constants_ctx=fake_const)
        match_json = {
            "match_id": 9100,
            "start_time": 1798000000,
            "duration": 1800,
            "radiant_win": False,
            "patch": 59,
            "lobby_type": 7,
            "game_mode": 22,
            "version": 22,
            "radiant_gold_adv": [0, 200, 500, 3500, 4200, -500, -3600, -4500],
            "objectives": [
                {"time": 300, "type": "building_kill", "key": "npc_dota_goodguys_tower1_mid"},
                {"time": 320, "type": "building_kill", "key": "npc_dota_goodguys_tower1_top"},
                {"time": 235, "type": "building_kill", "key": "npc_dota_badguys_tower1_top"},
            ],
            "teamfights": [
                {
                    "start": 200,
                    "end": 225,
                    "players": [
                        {"deaths": 0, "damage": 450, "healing": 0, "gold_delta": 300, "ability_uses": {"tidehunter_ravage": 1}, "item_uses": {}},
                        {"deaths": 0, "damage": 0, "healing": 0, "gold_delta": 0, "ability_uses": {}, "item_uses": {}},
                        {"deaths": 0, "damage": 0, "healing": 0, "gold_delta": 0, "ability_uses": {}, "item_uses": {}},
                        {"deaths": 1, "damage": 380, "healing": 0, "gold_delta": -120, "ability_uses": {"grimstroke_dark_artistry": 2}, "item_uses": {}},
                        {"deaths": 0, "damage": 0, "healing": 0, "gold_delta": 0, "ability_uses": {}, "item_uses": {}},
                        {"deaths": 1, "damage": 500, "healing": 0, "gold_delta": -200, "ability_uses": {"faceless_void_chronosphere": 1}, "item_uses": {}},
                        {"deaths": 1, "damage": 100, "healing": 0, "gold_delta": -150, "ability_uses": {}, "item_uses": {}},
                        {"deaths": 0, "damage": 0, "healing": 0, "gold_delta": 0, "ability_uses": {}, "item_uses": {}},
                        {"deaths": 0, "damage": 0, "healing": 0, "gold_delta": 0, "ability_uses": {}, "item_uses": {}},
                        {"deaths": 0, "damage": 0, "healing": 0, "gold_delta": 0, "ability_uses": {}, "item_uses": {}},
                    ],
                }
            ],
            "players": [
                {"player_slot": 0, "account_id": 11, "hero_id": 29, "lane": 3, "lane_role": 3, "net_worth": 15000, "last_hits": 180, "kills": 5, "deaths": 2, "assists": 8, "hero_damage": 16000, "gold_t": [0, 300, 700, 1200, 1800, 2400, 3100, 3800], "xp_t": [0, 250, 600, 1000, 1500, 2100, 2800, 3500], "purchase_log": [{"time": 500, "key": "blink"}], "kills_log": [{"time": 212, "key": "npc_dota_hero_faceless_void"}]},
                {"player_slot": 1, "account_id": 12, "hero_id": 29, "net_worth": 16000, "last_hits": 200},
                {"player_slot": 2, "account_id": 13, "hero_id": 29, "net_worth": 14000, "last_hits": 160},
                {
                    "player_slot": 3,
                    "account_id": 173389887,
                    "hero_id": 121,
                    "lane": 3,
                    "lane_role": 3,
                    "kills": 2,
                    "deaths": 2,
                    "assists": 10,
                    "net_worth": 7500,
                    "last_hits": 35,
                    "hero_damage": 9000,
                    "lh_t": [0, 1, 2, 4, 9, 12, 12, 16],
                    "gold_t": [0, 150, 320, 700, 1300, 1600, 1750, 2200],
                    "xp_t": [0, 180, 400, 800, 1300, 1700, 1780, 2300],
                    "hero_damage_t": [0, 120, 350, 950, 1200, 1300, 1340, 1900],
                    "camps_stacked_t": [0, 0, 1, 1, 2, 2, 2, 2],
                    "purchase_log": [
                        {"time": -40, "key": "ward_sentry"},
                        {"time": -40, "key": "blood_grenade"},
                        {"time": 120, "key": "glimmer_cape"},
                        {"time": 520, "key": "smoke_of_deceit"},
                    ],
                    "item_uses": {"famango": 2, "smoke_of_deceit": 1},
                    "ability_uses": {"ability_lamp_use": 4, "ability_capture": 1},
                    "runes_log": [{"time": 422, "key": "8"}],
                    "obs_log": [{"time": 380, "x": 146.2, "y": 155.9, "ehandle": 777}],
                    "obs_left_log": [{"time": 412, "x": 146.2, "y": 155.9, "ehandle": 777, "attackername": "npc_dota_hero_faceless_void"}],
                    "sen_log": [{"time": 50, "x": 97.5, "y": 165.0}],
                },
                {"player_slot": 4, "account_id": 15, "hero_id": 29, "net_worth": 5000, "last_hits": 12, "obs_placed": 10, "sen_placed": 14},
                {"player_slot": 128, "account_id": 21, "hero_id": 41, "lane": 3, "net_worth": 15500, "gold_t": [0, 320, 750, 1250, 1850, 2300, 2900, 3600], "xp_t": [0, 240, 580, 990, 1450, 2000, 2600, 3300], "kills_log": [{"time": 205, "key": "npc_dota_hero_grimstroke"}, {"time": 395, "key": "npc_dota_hero_grimstroke"}]},
                {"player_slot": 129, "account_id": 22, "hero_id": 41},
                {"player_slot": 130, "account_id": 23, "hero_id": 41},
                {"player_slot": 131, "account_id": 24, "hero_id": 41},
                {"player_slot": 132, "account_id": 25, "hero_id": 41},
            ],
        }
        bundle = ing.normalize_match_json(match_json)
        # Inject L3_DEM ticks around second 180..240 and death at 395 (isolated in enemy half!)
        bundle.data_tier = "L3_DEM"
        bundle.tick_positions = {
            "190": [
                {"slot": 3, "hero_id": 121, "x": 145.0, "y": 150.0, "hp": 600, "max_hp": 700, "mana": 300, "max_mana": 400, "alive": True, "level": 3},
                {"slot": 1, "hero_id": 29, "x": 140.0, "y": 145.0, "hp": 900, "max_hp": 900, "mana": 300, "max_mana": 400, "alive": True, "level": 4},
            ],
            "393": [
                {"slot": 3, "hero_id": 121, "x": 150.0, "y": 155.0, "hp": 500, "max_hp": 700, "mana": 300, "max_mana": 400, "alive": True, "level": 5},
                {"slot": 1, "hero_id": 29, "x": 85.0, "y": 85.0, "hp": 900, "max_hp": 900, "mana": 300, "max_mana": 400, "alive": True, "level": 6},
                {"slot": 5, "hero_id": 41, "x": 152.0, "y": 154.0, "hp": 1000, "max_hp": 1000, "mana": 400, "max_mana": 400, "alive": True, "level": 6},
            ],
        }
        bundle.dem_lane_events = [
            {"time_sec": 108, "event_type": "neutral_pull", "wave_side": "radiant_wave", "detail": "pull"},
            {"time_sec": 160, "slot": 3, "event_type": "wave_cut_or_drag", "x": 90.0, "y": 166.0, "detail": "drag"},
        ]

        fb = FeatureBuilder().build_features(bundle, account_id=173389887)
        self.assertIsNotNone(fb)
        self.assertEqual(fb.detected_role, 4)
        self.assertEqual(fb.laning.lotus_used_count, 2)
        self.assertEqual(fb.laning.pull_events_count, 1)
        self.assertEqual(fb.laning.wave_drag_events_count, 1)
        self.assertTrue(fb.laning.camp_block_or_unblock_sentry_3m)
        self.assertTrue(fb.rotation.team_secured_7m_wisdom)

        # Teamfight verification
        self.assertEqual(len(fb.teamfights), 1)
        tf0 = fb.teamfights[0]
        self.assertEqual(tf0.our_participants, 2)
        self.assertEqual(tf0.enemy_participants, 2)
        self.assertTrue(tf0.player_died_first_on_team)
        self.assertTrue(tf0.won_fight)
        self.assertTrue(any("敌方上路一塔" in c for c in tf0.objectives_converted_65s))

        # Ward lifespan & early deward verification (380 -> 412 = 32s dewarded!)
        obs_wards = [w for w in fb.wards if w.ward_type == "observer"]
        self.assertEqual(len(obs_wards), 1)
        self.assertEqual(obs_wards[0].lifespan_sec, 32)
        self.assertTrue(obs_wards[0].was_dewarded_early)
        self.assertTrue(obs_wards[0].is_cliff_pillar)

        # Death 2 (at 395s): outside teamfight, all_t1_fallen=True, warding_within_20s=True (380->395=15s), L3 isolated=True!
        self.assertEqual(len(fb.deaths_list), 2)
        d0, d1 = fb.deaths_list[0], fb.deaths_list[1]
        self.assertIn("微光披风", d0.unused_owned_save_items_cn)
        self.assertTrue(d1.warding_within_20s_before)
        self.assertTrue(d1.all_t1_fallen)
        self.assertTrue(d1.isolated_no_ally_1800)
        self.assertTrue(d1.in_enemy_half)

        # Power spike latency: ally Tide bought blink at 500s -> smoke at 520s => latency 20s
        blink_sp = next(s for s in fb.power_spikes if s.item_key == "blink")
        self.assertEqual(blink_sp.response_latency_sec, 20)

        # Macro state slicing & round-trip dict serialization
        states = {s.minute: s.macro_state for s in fb.minute_slices}
        self.assertEqual(states[3], MacroState.AHEAD)
        self.assertEqual(states[6], MacroState.DEFICIT)

        # Per-chapter spatial heatmap & map_events + 22 towers verification
        self.assertEqual(len(fb.towers), 22)
        mid_t1 = next(tw for tw in fb.towers if tw.key == "npc_dota_goodguys_tower1_mid")
        self.assertEqual(mid_t1.destroyed_sec, 300)
        self.assertTrue(mid_t1.is_ally)

        self.assertGreaterEqual(len(fb.timeline_chapters), 4)
        ch2 = fb.timeline_chapters[1]  # 03:00 - 07:30 (180..450s)
        self.assertGreaterEqual(len(ch2.heatmap_cells), 1)
        ch2_kinds = {ev["kind"] for ev in ch2.map_events}
        self.assertIn("obs", ch2_kinds)
        self.assertIn("death", ch2_kinds)
        self.assertIn("action", ch2_kinds)  # 422s wisdom rune!

        restored = MatchFeatureBundle.from_dict(fb.to_dict())
        self.assertEqual(len(restored.teamfights), 1)
        self.assertEqual(len(restored.deaths_list), 2)
        self.assertEqual(len(restored.towers), 22)
        self.assertEqual(len(restored.timeline_chapters[1].map_events), len(ch2.map_events))

    def test_real_match_9159817415_feature_extraction(self) -> None:
        real_path = Path("data/raw/matches/9159817415.json")
        if not real_path.exists():
            return
        from src.ingestion import DemIngestor
        bundle = OpenDotaIngestor().normalize_match_json(json.loads(real_path.read_text(encoding="utf-8")))
        DemIngestor().enrich_bundle(bundle, auto_download=False)
        fb = FeatureBuilder().build_features(bundle, account_id=173389887)
        self.assertIsNotNone(fb)
        self.assertEqual(fb.laning.lotus_used_count, 2)
        self.assertEqual(fb.rotation.watcher_captures, 12)
        self.assertTrue(fb.rotation.team_secured_7m_wisdom)
        self.assertGreaterEqual(len(fb.teamfights), 8)
        self.assertGreaterEqual(len(fb.wards), 20)

        # V3 Draft Profile, Chronological Chapters & Micro Play-by-Play Windows
        self.assertIsNotNone(fb.draft_profile)
        self.assertEqual(fb.draft_profile.tempo_urgency, "MUST_SNOWBALL_EARLY")
        self.assertGreaterEqual(len(fb.timeline_chapters), 5)
        self.assertGreaterEqual(len(fb.micro_windows), 3)
        if bundle.dem_combat_events:
            tf_windows = [w for w in fb.micro_windows if w.window_type == "KEY_TEAMFIGHT"]
            self.assertGreaterEqual(len(tf_windows), 2)
            self.assertTrue(any(len(w.steps) >= 3 for w in tf_windows))
            # Verify 2D Combat Replay payload generation (frames, auto-zoom bbox, heroes, towers, attacks, 10-hero actions)
            rp = tf_windows[0].replay_payload
            self.assertIsNotNone(rp)
            self.assertGreaterEqual(len(rp["frames"]), 5)
            self.assertEqual(len(rp["heroes"]), 10)
            self.assertEqual(len(rp["towers"]), 22)
            self.assertGreater(len(rp["attacks"]), 0)
            self.assertTrue(len(tf_windows[0].ally_key_actions_summary) > 0 or len(tf_windows[0].enemy_key_actions_summary) > 0)
            self.assertIn("demo_gototick", rp["console_cmd"])
            bbox = rp["bbox"]
            self.assertLess(bbox["max_x"] - bbox["min_x"], 90.0)
            self.assertAlmostEqual(bbox["max_x"] - bbox["min_x"], bbox["max_y"] - bbox["min_y"], places=1)

        # Verify round-trip dict serialization with new V3 entities
        roundtrip = MatchFeatureBundle.from_dict(fb.to_dict())
        self.assertIsNotNone(roundtrip.draft_profile)
        self.assertEqual(len(roundtrip.timeline_chapters), len(fb.timeline_chapters))
        self.assertEqual(len(roundtrip.micro_windows), len(fb.micro_windows))


if __name__ == "__main__":
    unittest.main()
