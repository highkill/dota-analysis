"""Unit tests for Module 3 (`src/strategies/`):
Verifies pluggable StrategyRegistry, symmetric STRENGTH & WEAKNESS extraction,
all 5 Pos-4 scenarios (Lane Pivot, Ahead Suppression, Even Window, Deficit Macro, Dark-Map Vision),
and real match 9159817415 evaluation.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.features import (
    DeathContext,
    FeatureBuilder,
    LaningProcess,
    MacroState,
    MatchFeatureBundle,
    MinuteMacroSlice,
    PowerSpikeWindow,
    RotationTimeline,
    TeamfightEpisode,
    TurningPointEpisode,
    WardLifecycle,
)
from src.ingestion import OpenDotaIngestor
from src.strategies import FindingPolarity, StrategyRegistry


class TestModule3Strategies(unittest.TestCase):
    def _build_synthetic_feature_bundle(self) -> MatchFeatureBundle:
        return MatchFeatureBundle(
            match_id=9500,
            account_id=173389887,
            start_time=1798000000,
            match_date="2026-12-25 20:00",
            patch_name="7.42",
            duration_sec=2400,
            data_tier="L3_DEM",
            queue_category="solo_ranked",
            queue_label="单排天梯",
            league_name="",
            is_radiant=True,
            win=False,
            hero_id=121,
            hero_npc="npc_dota_hero_grimstroke",
            hero_cn="天涯墨客",
            facet_name="7.42内置先天机制",
            detected_role=4,
            kills=3,
            deaths=10,
            assists=15,
            kda_ratio=1.8,
            team_kills=26,
            kill_participation=0.69,
            gold_per_min=290,
            xp_per_min=480,
            net_worth=9200,
            last_hits=32,
            denies=3,
            hero_damage=14000,
            damage_share=0.14,
            tower_damage=200,
            hero_healing=0,
            stuns_sec=18.5,
            obs_placed=8,
            sen_placed=14,
            obs_killed=1,
            sen_killed=1,
            camps_stacked=0,
            teamfight_participation=0.65,
            first_core_item="ultimate_scepter",
            first_core_item_cn="阿哈利姆神杖(A杖)",
            first_core_time_sec=1420,
            shard_time_sec=None,
            key_item_timings=[{"item": "ultimate_scepter", "item_cn": "阿哈利姆神杖(A杖)", "time_sec": 1420}],
            final_items=["arcane_boots", "ultimate_scepter"],
            final_items_cn=["奥术鞋(秘法)", "阿哈利姆神杖(A杖)"],
            ally_lineup_cn=["天涯墨客", "潮汐猎人", "帕克", "主宰", "水晶室女"],
            enemy_lineup_cn=["幻影刺客", "莱恩", "宙斯", "斧王", "巫医"],
            enemy_hero_ids=[44, 26, 22, 2, 30],
            laning=LaningProcess(
                my_lane=3,
                is_offlane=True,
                ally_heroes_cn=["潮汐猎人"],
                enemy_heroes_cn=["幻影刺客", "巫医"],
                camp_block_or_unblock_sentry_3m=True,
                lotus_used_count=2,
                deaths_before_6m=2,
                deaths_before_10m=4,
                first_two_deaths_sec=[140, 290],
                core_gold_diff_6m=-800,
                core_gold_diff_10m=-1600,
                zone_dwell_pct={"上路兵线与树林带": 82.0, "河道符点/肉山走廊": 18.0},
            ),
            rotation=RotationTimeline(
                team_secured_7m_wisdom=True,
                wisdom_runes_claimed_sec=[425],
                watcher_captures=8,
                total_stacks=0,
            ),
            minute_slices=[
                # 4 ahead minutes with low enemy half presence
                *[
                    MinuteMacroSlice(m, 3800, MacroState.AHEAD, 0, False, 0, 180, 220, 100, 0, 0, "ROTATE_POSITION", enemy_half_pct=15.0, babysit_core_pct=20.0)
                    for m in range(11, 15)
                ],
                # 4 even minutes
                *[
                    MinuteMacroSlice(m, 500, MacroState.EVEN, 1, False, 0, 110, 90, 40, 0, 0, "IDLE_WANDER", enemy_half_pct=10.0, babysit_core_pct=25.0)
                    for m in range(15, 19)
                ],
                # 4 deficit minutes with all T1 fallen
                *[
                    MinuteMacroSlice(m, -4200, MacroState.DEFICIT, 3, True, 0, 100, 80, 20, 0, 0, "IDLE_WANDER", enemy_half_pct=5.0, babysit_core_pct=42.0)
                    for m in range(19, 23)
                ],
            ],
            teamfights=[
                # Ahead high-ground throw without Aegis + first allied death
                TeamfightEpisode(
                    index=1, start_sec=810, end_sec=835, macro_state=MacroState.AHEAD, our_gold_adv_before=4000,
                    our_participants=5, enemy_participants=5, numbers_advantage=0, player_participated=True,
                    player_died=True, player_died_first_on_team=True, our_deaths=4, enemy_deaths=1,
                    our_gold_swing=-3200, won_fight=False, player_damage=600, player_healing=0,
                    high_ground_siege_without_aegis=True, objectives_converted_65s=[],
                ),
                # Even outnumbered fight loss + second first-allied-death
                TeamfightEpisode(
                    index=2, start_sec=1020, end_sec=1045, macro_state=MacroState.EVEN, our_gold_adv_before=200,
                    our_participants=3, enemy_participants=5, numbers_advantage=-2, player_participated=True,
                    player_died=True, player_died_first_on_team=True, our_deaths=3, enemy_deaths=0,
                    our_gold_swing=-2100, won_fight=False, player_damage=400, player_healing=0,
                ),
            ],
            deaths_list=[
                DeathContext(
                    time_sec=1220, killer_cn="幻影刺客", macro_state=MacroState.DEFICIT, all_t1_fallen=True,
                    in_teamfight=False, first_allied_death_in_fight=False, warding_within_20s_before=True,
                    unused_owned_save_items_cn=["微光披风"], traded_within_12s=False, isolated_no_ally_1800=True,
                )
            ],
            wards=[
                # Passive ahead wards in own half
                WardLifecycle("observer", 700, 1060, 360, False, "", 105.0, 110.0, "own_jungle", "己方主野区", False, False, MacroState.AHEAD, False, False),
                WardLifecycle("observer", 760, 1120, 360, False, "", 102.0, 120.0, "own_jungle", "己方三角区", False, False, MacroState.AHEAD, False, False),
                # Fast-dewarded cliff ward in dark map
                WardLifecycle("observer", 1205, 1235, 30, True, "巫医", 146.0, 156.0, "enemy_jungle", "敌方主野区", True, True, MacroState.DEFICIT, True, False),
            ],
            power_spikes=[
                PowerSpikeWindow("潮汐猎人", False, "blink", "闪烁匕首(跳刀)", 910, MacroState.EVEN, 1120, 210, False)
            ],
            turning_points=[
                TurningPointEpisode(13, 16, -3800, 4000, 200, ["13:35 高地团灭"], player_deaths_in_window=1, buybacks_in_window=0)
            ],
        )

    def test_all_five_scenarios_and_symmetric_strengths_weaknesses(self) -> None:
        fb = self._build_synthetic_feature_bundle()
        reg = StrategyRegistry()
        rep = reg.evaluate_match(fb)

        # Must produce BOTH strengths (lotus, camp sentry, 7m wisdom, watchers, babysit) AND weaknesses
        self.assertGreaterEqual(len(rep.strengths), 3)
        self.assertGreaterEqual(len(rep.weaknesses), 6)

        titles = " | ".join(f.title for f in rep.findings)
        # Check Scenario A (Overstaying lost lane)
        self.assertIn("死赖坐牢", titles)
        # Check Scenario B (Ahead passive vision & no-Aegis HG throw)
        self.assertIn("顺风压制不足", titles)
        self.assertIn("无不朽盾强冲敌方高地", titles)
        # Check Scenario C (Even power-spike delay & outnumbered fight)
        self.assertIn("均势错失强势窗", titles)
        self.assertIn("均势少人硬接团", titles)
        # Check Scenario D (Idle wandering + rigid deficit itemization)
        self.assertIn("无效逛街空窗期", titles)
        self.assertIn("逆风出装僵化", titles)
        # Check Scenario E (Dark-map warding death + blind sentry spam)
        self.assertIn("暗图做眼送头", titles)
        self.assertIn("真眼盲排空耗", titles)
        # Check Teamfight first-death & unused save item
        self.assertIn("团战站位越界", titles)
        self.assertIn("装备死在包里", titles)

    def test_real_match_9159817415_strategy_evaluation(self) -> None:
        real_path = Path("data/raw/matches/9159817415.json")
        if not real_path.exists():
            return
        from src.ingestion import DemIngestor
        bundle = OpenDotaIngestor().normalize_match_json(json.loads(real_path.read_text(encoding="utf-8")))
        DemIngestor().enrich_bundle(bundle, auto_download=False)
        fb = FeatureBuilder().build_features(bundle, account_id=173389887)
        rep = StrategyRegistry().evaluate_match(fb)
        self.assertGreaterEqual(len(rep.strengths), 2)
        self.assertGreaterEqual(len(rep.weaknesses), 2)

        # V3 4-Chapter Narrative Strategy Outputs Verification
        self.assertIsNotNone(rep.draft_plan)
        self.assertGreaterEqual(len(rep.draft_plan.team_win_conditions), 3)
        self.assertGreaterEqual(len(rep.draft_plan.pos4_match_mandates), 3)
        self.assertGreaterEqual(len(rep.chapter_evaluations), 5)
        self.assertTrue(any(c.rating_tier == "DEVIATED" for c in rep.chapter_evaluations))
        self.assertGreaterEqual(len(rep.micro_evaluations), 3)
        self.assertTrue(any("敌方关键技能与道具" in m.team_exchange_note for m in rep.micro_evaluations))
        self.assertIsNotNone(rep.closing_summary)
        self.assertIn(rep.closing_summary.overall_grade, ("S", "A", "A-", "B+", "B", "C"))
        self.assertGreaterEqual(len(rep.closing_summary.top_2_next_game_mandates), 1)

        db_row = rep.to_tactical_db_row(fb)
        self.assertEqual(db_row["match_id"], 9159817415)
        self.assertEqual(db_row["lotus_count"], 2)
        self.assertEqual(db_row["watcher_captures"], 12)


if __name__ == "__main__":
    unittest.main()
