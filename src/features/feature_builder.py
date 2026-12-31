"""Feature Builder (Module 2): Transforms `RawMatchBundle` into `MatchFeatureBundle`.
Single source of truth for all derived tactical domain objects.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from src.constants_zh import (
    CORE_TIMING_ITEMS,
    HERO_CN_NAMES,
    UPGRADED_BOOTS,
    get_hero_cn,
    get_item_cn,
)
from src.features.entities import (
    DeathContext,
    LaningProcess,
    MacroState,
    MatchFeatureBundle,
    MinuteMacroSlice,
    PowerSpikeWindow,
    RotationTimeline,
    TeamfightEpisode,
    TowerStatus,
    TurningPointEpisode,
    WardLifecycle,
)
from src.features.map_geometry import (
    STANDARD_742_TOWERS,
    classify_map_zone,
    grid_distance,
    is_enemy_high_ground,
    is_in_enemy_half,
    is_pull_or_camp_block_zone,
)
from src.features.narrative_builder import NarrativeFeatureExtractor
from src.ingestion.models import DataTier, RawMatchBundle, RawPlayerRecord
from src.storage import classify_queue_category, infer_player_role

CST = timezone(timedelta(hours=8))


def format_building_cn(raw_key: str, my_is_radiant: Optional[bool] = None) -> str:
    k = raw_key.replace("npc_dota_", "")
    side_cn = ""
    if k.startswith("goodguys_"):
        if my_is_radiant is not None:
            side_cn = "己方" if my_is_radiant else "敌方"
        else:
            side_cn = "天辉"
        k = k[len("goodguys_"):]
    elif k.startswith("badguys_"):
        if my_is_radiant is not None:
            side_cn = "敌方" if my_is_radiant else "己方"
        else:
            side_cn = "夜魇"
        k = k[len("badguys_"):]

    lane_map = {"top": "上路", "mid": "中路", "bot": "下路"}
    lane_cn = ""
    for lk, lv in lane_map.items():
        if k.endswith(f"_{lk}"):
            lane_cn = lv
            k = k[: -(len(lk) + 1)]
            break

    b_map = {
        "tower1": "一塔",
        "tower2": "二塔",
        "tower3": "高地塔",
        "tower4": "基地双子塔",
        "melee_rax": "近战兵营",
        "range_rax": "远程兵营",
        "fort": "基地遗迹",
        "healers": "圣坛/建筑",
    }
    b_cn = b_map.get(k, k)
    return f"{side_cn}{lane_cn}{b_cn}"


RUNE_CN_MAP = {
    "0": "双倍神符",
    "1": "加速神符",
    "2": "幻象神符",
    "3": "隐身神符",
    "4": "恢复神符",
    "5": "赏金神符",
    "6": "奥术神符",
    "7": "圣水神符",
    "8": "智慧神符(经验符)",
    "9": "护盾神符",
}

ACTIVE_SAVE_ITEMS = {
    "glimmer_cape",
    "force_staff",
    "hurricane_pike",
    "cyclone",
    "wind_waker",
    "ghost",
    "lotus_orb",
    "essence_distiller",
    "black_king_bar",
}

SPIKE_WATCH_ITEMS = {
    "blink",
    "black_king_bar",
    "orchid",
    "rod_of_atos",
    "essence_distiller",
    "cyclone",
    "force_staff",
    "glimmer_cape",
}

REGEN_KEYS = {"tango", "flask", "enchanted_mango", "clarity", "faerie_fire", "blood_grenade"}


def _npc_to_cn(npc_name: str, npc_to_id: Dict[str, int]) -> str:
    if not npc_name:
        return "未知单位"
    hid = npc_to_id.get(npc_name)
    if hid:
        return get_hero_cn(hid)
    if "tower" in npc_name:
        return "防御塔"
    if "roshan" in npc_name:
        return "肉山"
    if "miniboss" in npc_name or "tormentor" in npc_name:
        return "魔方"
    if "creep" in npc_name or "neutral" in npc_name:
        return "小兵/野怪"
    return npc_name.replace("npc_dota_hero_", "")


class FeatureBuilder:
    def __init__(
        self,
        ahead_threshold: int = 3000,
        deficit_threshold: int = -3000,
    ) -> None:
        self.ahead_threshold = ahead_threshold
        self.deficit_threshold = deficit_threshold
        self.narrative_extractor = NarrativeFeatureExtractor()

    def _macro_state_for_adv(self, our_adv: int) -> str:
        if our_adv >= self.ahead_threshold:
            return MacroState.AHEAD
        if our_adv <= self.deficit_threshold:
            return MacroState.DEFICIT
        return MacroState.EVEN

    def build_features(self, bundle: RawMatchBundle, account_id: int) -> Optional[MatchFeatureBundle]:
        me = bundle.find_player(account_id)
        if me is None:
            return None

        npc_to_id = {p.hero_npc: p.hero_id for p in bundle.players if p.hero_npc and p.hero_id}
        teammates = [p for p in bundle.players if p.is_radiant == me.is_radiant]
        enemies = [p for p in bundle.players if p.is_radiant != me.is_radiant]

        # Infer role using existing calibrated team farm/lane/ward/hero logic
        tm_dicts = [
            {
                "player_slot": p.player_slot,
                "hero_id": p.hero_id,
                "last_hits": p.last_hits,
                "gold_per_min": p.gold_per_min,
                "net_worth": p.net_worth,
                "duration": bundle.duration,
                "obs_placed": p.obs_placed,
                "sen_placed": p.sen_placed,
                "lane_role": p.lane_role,
                "is_roaming": p.is_roaming,
            }
            for p in teammates
        ]
        me_dict = next(d for d in tm_dicts if d["player_slot"] == me.player_slot)
        detected_role = infer_player_role(me_dict, tm_dicts)

        queue_cat, queue_label = classify_queue_category(
            bundle.lobby_type, bundle.game_mode, me.party_size, bundle.league_id
        )

        win = (me.is_radiant == bundle.radiant_win)
        team_kills = sum(p.kills for p in teammates)
        team_damage = sum(p.hero_damage for p in teammates)
        kda_ratio = round((me.kills + me.assists) / max(1, me.deaths), 2)
        kp = round((me.kills + me.assists) / max(1, team_kills), 4) if team_kills > 0 else 0.0
        dmg_share = round(me.hero_damage / max(1, team_damage), 4) if team_damage > 0 else 0.0

        # Basic item progression extraction
        first_core_item: Optional[str] = None
        first_core_sec: Optional[int] = None
        shard_sec: Optional[int] = None
        key_timings: List[Dict[str, Any]] = []
        smoke_purchase_secs: List[int] = []

        seen_core = set()
        for entry in me.purchase_log:
            ikey = entry.get("key", "")
            itime = int(entry.get("time", 0))
            if ikey == "smoke_of_deceit":
                smoke_purchase_secs.append(itime)
            if ikey in CORE_TIMING_ITEMS and first_core_item is None:
                first_core_item = ikey
                first_core_sec = itime
            if ikey == "aghanims_shard" and shard_sec is None:
                shard_sec = itime
            if (ikey in CORE_TIMING_ITEMS or ikey in UPGRADED_BOOTS or ikey == "aghanims_shard") and ikey not in seen_core:
                seen_core.add(ikey)
                key_timings.append({"item": ikey, "item_cn": get_item_cn(ikey), "time_sec": itime})

        # Also collect team smoke purchases
        all_team_smokes = sorted(
            int(e.get("time", 0))
            for tp in teammates
            for e in tp.purchase_log
            if e.get("key") == "smoke_of_deceit"
        )

        match_date = (
            datetime.fromtimestamp(bundle.start_time, tz=CST).strftime("%Y-%m-%d %H:%M")
            if bundle.start_time
            else ""
        )

        feature_bundle = MatchFeatureBundle(
            match_id=bundle.match_id,
            account_id=account_id,
            start_time=bundle.start_time,
            match_date=match_date,
            patch_name=bundle.patch_name,
            duration_sec=bundle.duration,
            data_tier=bundle.data_tier,
            queue_category=queue_cat,
            queue_label=queue_label,
            league_name=bundle.league_name,
            is_radiant=me.is_radiant,
            win=win,
            hero_id=me.hero_id,
            hero_npc=me.hero_npc,
            hero_cn=get_hero_cn(me.hero_id),
            facet_name=f"命石#{me.hero_variant}" if me.hero_variant else "7.42内置先天机制",
            detected_role=detected_role,
            kills=me.kills,
            deaths=me.deaths,
            assists=me.assists,
            kda_ratio=kda_ratio,
            team_kills=team_kills,
            kill_participation=kp,
            gold_per_min=me.gold_per_min,
            xp_per_min=me.xp_per_min,
            net_worth=me.net_worth,
            last_hits=me.last_hits,
            denies=me.denies,
            hero_damage=me.hero_damage,
            damage_share=dmg_share,
            tower_damage=me.tower_damage,
            hero_healing=me.hero_healing,
            stuns_sec=me.stuns,
            obs_placed=me.obs_placed,
            sen_placed=me.sen_placed,
            obs_killed=me.obs_killed,
            sen_killed=me.sen_killed,
            camps_stacked=me.camps_stacked,
            teamfight_participation=me.teamfight_participation,
            first_core_item=first_core_item,
            first_core_item_cn=get_item_cn(first_core_item) if first_core_item else "",
            first_core_time_sec=first_core_sec,
            shard_time_sec=shard_sec,
            key_item_timings=key_timings,
            final_items=list(me.final_items),
            final_items_cn=[get_item_cn(it) for it in me.final_items],
            ally_lineup_cn=[get_hero_cn(p.hero_id) for p in teammates],
            enemy_lineup_cn=[get_hero_cn(p.hero_id) for p in enemies],
            enemy_hero_ids=[p.hero_id for p in enemies],
            benchmarks=dict(me.benchmarks),
            smoke_uses=int(me.item_uses.get("smoke_of_deceit", 0)),
            dust_uses=int(me.item_uses.get("dust", 0)),
            smoke_purchase_secs=smoke_purchase_secs,
        )

        if bundle.data_tier == DataTier.L1_BASIC:
            feature_bundle.draft_profile = self.narrative_extractor.build_draft_profile(
                bundle, me, teammates, enemies, feature_bundle
            )
            return feature_bundle

        # Precompute our team gold advantage curve & outer T1 tower fall times
        our_gold_adv_by_min: List[int] = [
            (val if me.is_radiant else -val) for val in bundle.radiant_gold_adv
        ]
        if not our_gold_adv_by_min:
            our_gold_adv_by_min = [0] * max(1, bundle.duration // 60 + 1)

        our_t1_tag = "goodguys_tower1" if me.is_radiant else "badguys_tower1"
        our_t1_fall_secs: List[Tuple[int, str]] = []
        our_offlane_t1_key = "goodguys_tower1_top" if me.is_radiant else "badguys_tower1_bot"
        offlane_t1_lost_sec: Optional[int] = None

        for obj in bundle.objectives:
            if obj.get("type") == "building_kill":
                bkey = str(obj.get("key") or "")
                btime = int(obj.get("time") or 0)
                if our_t1_tag in bkey:
                    our_t1_fall_secs.append((btime, bkey))
                    if our_offlane_t1_key in bkey and offlane_t1_lost_sec is None:
                        offlane_t1_lost_sec = btime

        def get_adv_at_sec(sec: int) -> int:
            m_idx = max(0, min(len(our_gold_adv_by_min) - 1, sec // 60))
            return our_gold_adv_by_min[m_idx]

        def get_t1_status_at_sec(sec: int) -> Tuple[int, bool]:
            fallen = [k for t, k in our_t1_fall_secs if t <= sec]
            cnt = len(fallen)
            mid_fallen = any("tower1_mid" in k for k in fallen)
            dark_outer = cnt >= 3 or (cnt >= 2 and mid_fallen)
            return cnt, dark_outer

        # Reconstruct all deaths of our player chronologically
        my_deaths_raw = self._collect_my_deaths(me, enemies, npc_to_id)

        # Build Rich Entities
        feature_bundle.laning = self._build_laning(
            bundle, me, teammates, enemies, my_deaths_raw, npc_to_id
        )
        feature_bundle.rotation = self._build_rotation(
            bundle, me, teammates, enemies, offlane_t1_lost_sec
        )
        feature_bundle.wards = self._build_wards(
            me, npc_to_id, get_adv_at_sec, get_t1_status_at_sec, all_team_smokes
        )
        feature_bundle.towers = self._build_towers(bundle, me, npc_to_id)
        feature_bundle.minute_slices = self._build_minute_slices(
            bundle, me, teammates, our_gold_adv_by_min, get_t1_status_at_sec, feature_bundle.wards
        )
        feature_bundle.teamfights = self._build_teamfights(
            bundle, me, teammates, enemies, my_deaths_raw, get_adv_at_sec
        )
        feature_bundle.deaths_list = self._build_death_contexts(
            bundle,
            me,
            teammates,
            enemies,
            my_deaths_raw,
            feature_bundle.teamfights,
            feature_bundle.wards,
            get_adv_at_sec,
            get_t1_status_at_sec,
        )
        feature_bundle.power_spikes = self._build_power_spikes(
            me, teammates, feature_bundle.teamfights, all_team_smokes, get_adv_at_sec
        )
        feature_bundle.turning_points = self._build_turning_points(
            bundle, me, our_gold_adv_by_min, my_deaths_raw
        )

        # V3 Narrative Deep-Review Feature Entities (Draft, Chronological Chapters, Micro Play-by-Play)
        feature_bundle.draft_profile = self.narrative_extractor.build_draft_profile(
            bundle, me, teammates, enemies, feature_bundle
        )
        feature_bundle.timeline_chapters = self.narrative_extractor.build_timeline_chapters(
            bundle, me, teammates, feature_bundle, get_adv_at_sec, format_building_cn
        )
        feature_bundle.micro_windows = self.narrative_extractor.build_micro_windows(
            bundle, me, teammates, enemies, feature_bundle, get_adv_at_sec
        )
        return feature_bundle

    def _build_towers(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        npc_to_id: Dict[str, int],
    ) -> List[TowerStatus]:
        """Construct all 22 towers with ground-truth coordinates (snapped to .dem if present) and exact fall timestamps."""
        kill_by_key: Dict[str, List[Tuple[int, str]]] = {}
        for obj in bundle.objectives:
            if str(obj.get("type") or "") != "building_kill":
                continue
            okey = str(obj.get("key") or "")
            if "tower" not in okey:
                continue
            ot = int(obj.get("time") or 0)
            unit_raw = str(obj.get("unit") or "")
            killer_cn = _npc_to_cn(unit_raw, npc_to_id) if unit_raw.startswith("npc_dota_hero_") else ("反补/小兵" if unit_raw else "")
            kill_by_key.setdefault(okey, []).append((ot, killer_cn))

        for k_list in kill_by_key.values():
            k_list.sort(key=lambda item: item[0])

        t4_rad_kills = list(kill_by_key.get("npc_dota_goodguys_tower4", []))
        t4_dire_kills = list(kill_by_key.get("npc_dota_badguys_tower4", []))

        towers_out: List[TowerStatus] = []
        for c_key, is_rad_tw, tier, short_cn, std_x, std_y in STANDARD_742_TOWERS:
            tx, ty = std_x, std_y
            if bundle.dem_towers:
                expected_team = 2 if is_rad_tw else 3
                same_team = [
                    dt for dt in bundle.dem_towers
                    if int(dt.get("team", 0)) == expected_team and dt.get("x") is not None and dt.get("y") is not None
                ]
                if same_team:
                    closest = min(same_team, key=lambda dt: grid_distance(std_x, std_y, float(dt["x"]), float(dt["y"])))
                    if grid_distance(std_x, std_y, float(closest["x"]), float(closest["y"])) <= 3.5:
                        tx, ty = round(float(closest["x"]), 2), round(float(closest["y"]), 2)

            d_sec: Optional[int] = None
            d_by = ""
            if c_key in kill_by_key and kill_by_key[c_key]:
                d_sec, d_by = kill_by_key[c_key][0]
            elif tier == 4:
                pool = t4_rad_kills if is_rad_tw else t4_dire_kills
                if pool:
                    d_sec, d_by = pool.pop(0)

            is_ally_tw = (is_rad_tw == me.is_radiant)
            side_prefix = "己方" if is_ally_tw else "敌方"
            towers_out.append(
                TowerStatus(
                    key=c_key,
                    is_radiant_tower=is_rad_tw,
                    is_ally=is_ally_tw,
                    tier=tier,
                    name_cn=f"{side_prefix}{short_cn}",
                    x=tx,
                    y=ty,
                    destroyed_sec=d_sec,
                    destroyed_by_cn=d_by,
                )
            )
        return towers_out

    def _collect_my_deaths(
        self,
        me: RawPlayerRecord,
        enemies: List[RawPlayerRecord],
        npc_to_id: Dict[str, int],
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        if me.deaths_log:
            for dl in me.deaths_log:
                t = int(dl.get("time", 0))
                k_raw = str(dl.get("key") or dl.get("killer") or "")
                results.append(
                    {
                        "time_sec": t,
                        "killer_cn": _npc_to_cn(k_raw, npc_to_id),
                        "gold_lost": dl.get("gold_lost"),
                        "respawn_sec": dl.get("time_dead"),
                    }
                )
        elif me.hero_npc:
            for ep in enemies:
                e_cn = get_hero_cn(ep.hero_id)
                for kl in ep.kills_log:
                    if kl.get("key") == me.hero_npc:
                        results.append(
                            {
                                "time_sec": int(kl.get("time", 0)),
                                "killer_cn": e_cn,
                                "gold_lost": None,
                                "respawn_sec": None,
                            }
                        )
        results.sort(key=lambda x: x["time_sec"])
        return results

    def _build_laning(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        enemies: List[RawPlayerRecord],
        my_deaths_raw: List[Dict[str, Any]],
        npc_to_id: Dict[str, int],
    ) -> LaningProcess:
        my_lane = me.lane
        is_off = (me.lane_role == 3) or (me.is_radiant and my_lane == 3) or ((not me.is_radiant) and my_lane == 1)

        lane_allies = [p for p in teammates if p.player_slot != me.player_slot and p.lane == my_lane and my_lane is not None]
        lane_enemies = [p for p in enemies if p.lane == my_lane and my_lane is not None]

        starting_items_cn: List[str] = []
        has_start_sen = False
        has_grenade = False
        regen_8m = 0
        boots_sec: Optional[int] = None
        up_boots_cn = ""
        up_boots_sec: Optional[int] = None
        wand_sec: Optional[int] = None

        for pl in me.purchase_log:
            k = str(pl.get("key") or "")
            t = int(pl.get("time") or 0)
            if t <= 10:
                starting_items_cn.append(get_item_cn(k))
                if k == "ward_sentry":
                    has_start_sen = True
                if k == "blood_grenade":
                    has_grenade = True
            if t <= 480 and k in REGEN_KEYS:
                regen_8m += 1
            if k == "boots" and boots_sec is None:
                boots_sec = t
            if k in UPGRADED_BOOTS and up_boots_sec is None:
                up_boots_sec = t
                up_boots_cn = get_item_cn(k)
            if k == "magic_wand" and wand_sec is None:
                wand_sec = t

        camp_sen_3m = any(
            int(s.get("time", 999)) <= 210
            and is_pull_or_camp_block_zone(float(s.get("x", 0)), float(s.get("y", 0)))[0]
            for s in me.sen_log
        ) or has_start_sen

        # Positioning heatmap & dwell %
        zone_counts: Dict[str, int] = {}
        heatmap_cells: List[Dict[str, Any]] = []
        if bundle.data_tier == DataTier.L3_DEM and bundle.tick_positions:
            cell_agg: Dict[Tuple[int, int], int] = {}
            for sec_str, snaps in bundle.tick_positions.items():
                sec = int(sec_str)
                if 0 <= sec <= 600:
                    mine = next((s for s in snaps if s.get("slot") == me.slot), None)
                    if mine:
                        gx, gy = float(mine["x"]), float(mine["y"])
                        _, z_cn, _, _ = classify_map_zone(gx, gy, me.is_radiant)
                        zone_counts[z_cn] = zone_counts.get(z_cn, 0) + 1
                        ck = (int(round(gx)), int(round(gy)))
                        cell_agg[ck] = cell_agg.get(ck, 0) + 1
            for (cx, cy), w in sorted(cell_agg.items(), key=lambda kv: kv[1], reverse=True)[:45]:
                heatmap_cells.append({"x": cx, "y": cy, "weight": w})
        else:
            for x_str, y_dict in me.lane_pos.items():
                if not isinstance(y_dict, dict):
                    continue
                for y_str, w_val in y_dict.items():
                    gx, gy, w = float(x_str), float(y_str), int(w_val)
                    _, z_cn, _, _ = classify_map_zone(gx, gy, me.is_radiant)
                    zone_counts[z_cn] = zone_counts.get(z_cn, 0) + w
                    heatmap_cells.append({"x": gx, "y": gy, "weight": w})
            heatmap_cells.sort(key=lambda c: c["weight"], reverse=True)
            heatmap_cells = heatmap_cells[:45]

        total_w = max(1, sum(zone_counts.values()))
        zone_dwell_pct = {
            k: round(v / total_w * 100.0, 1)
            for k, v in sorted(zone_counts.items(), key=lambda kv: kv[1], reverse=True)
        }

        # Pull & wave drag counts
        if bundle.data_tier == DataTier.L3_DEM:
            expected_wave = "radiant_wave" if me.is_radiant else "dire_wave"
            pull_cnt = sum(
                1 for ev in bundle.dem_lane_events
                if (ev.get("event_type") == "neutral_pull" and ev.get("wave_side") == expected_wave)
                or (ev.get("event_type") == "stack_pull_hit" and ev.get("slot") == me.slot and int(ev.get("time_sec", 999)) <= 600)
            )
            drag_cnt = sum(
                1 for ev in bundle.dem_lane_events
                if ev.get("event_type") == "wave_cut_or_drag" and ev.get("slot") == me.slot
            )
        else:
            pull_dwell = sum(
                c["weight"] for c in heatmap_cells
                if is_pull_or_camp_block_zone(float(c["x"]), float(c["y"]))[0]
            )
            pull_cnt = max(0, pull_dwell // 5)
            drag_cnt = 0

        lotus_cnt = (
            int(me.item_uses.get("famango", 0))
            + int(me.item_uses.get("great_famango", 0))
            + int(me.item_uses.get("greater_famango", 0))
        )

        # 2v2 Core vs Core comparison at 6m & 10m
        ally_core = max(lane_allies, key=lambda p: p.net_worth, default=None)
        enemy_core = max(lane_enemies, key=lambda p: p.net_worth, default=None)

        def _arr_diff(a_list: List[int], b_list: List[int], idx: int) -> Optional[int]:
            if len(a_list) > idx and len(b_list) > idx:
                return int(a_list[idx]) - int(b_list[idx])
            return None

        c_g6 = _arr_diff(ally_core.gold_t, enemy_core.gold_t, 6) if (ally_core and enemy_core) else None
        c_g10 = _arr_diff(ally_core.gold_t, enemy_core.gold_t, 10) if (ally_core and enemy_core) else None
        c_x6 = _arr_diff(ally_core.xp_t, enemy_core.xp_t, 6) if (ally_core and enemy_core) else None
        c_x10 = _arr_diff(ally_core.xp_t, enemy_core.xp_t, 10) if (ally_core and enemy_core) else None

        # Damage traded with lane enemies
        dmg_to_enemies: Dict[str, int] = {}
        dmg_from_enemies: Dict[str, int] = {}
        for ep in lane_enemies:
            ecn = get_hero_cn(ep.hero_id)
            tot_dealt = 0
            for _, target_map in me.damage_targets.items():
                if isinstance(target_map, dict) and ep.hero_npc in target_map:
                    tot_dealt += int(target_map[ep.hero_npc])
            if tot_dealt > 0:
                dmg_to_enemies[ecn] = tot_dealt
            if ep.hero_npc in me.damage_taken:
                dmg_from_enemies[ecn] = int(me.damage_taken[ep.hero_npc])

        d_before_6 = [d["time_sec"] for d in my_deaths_raw if d["time_sec"] < 360]
        d_before_10 = [d["time_sec"] for d in my_deaths_raw if d["time_sec"] < 600]

        # Estimate level at 6m and 10m from xp_t thresholds (Dota 2 cumulative XP table)
        xp_thresholds = [0, 240, 640, 1160, 1760, 2440, 3200, 4000, 4900]
        def _xp_to_lvl(xp_val: Optional[int]) -> int:
            if xp_val is None:
                return 1
            lvl = 1
            for idx_l, req in enumerate(xp_thresholds, start=1):
                if xp_val >= req:
                    lvl = idx_l
            return lvl

        xp6 = me.xp_t[6] if len(me.xp_t) > 6 else None
        xp10 = me.xp_t[10] if len(me.xp_t) > 10 else None
        ka_before_10 = sum(1 for k in me.kills_log if int(k.get("time", 999)) < 600)

        return LaningProcess(
            my_lane=my_lane,
            is_offlane=is_off,
            ally_heroes_cn=[get_hero_cn(p.hero_id) for p in lane_allies],
            enemy_heroes_cn=[get_hero_cn(p.hero_id) for p in lane_enemies],
            starting_items_cn=starting_items_cn,
            has_starting_sentry=has_start_sen,
            has_blood_grenade=has_grenade,
            regen_items_bought_8m=regen_8m,
            boots_time_sec=boots_sec,
            upgraded_boots_cn=up_boots_cn,
            upgraded_boots_sec=up_boots_sec,
            wand_time_sec=wand_sec,
            camp_block_or_unblock_sentry_3m=camp_sen_3m,
            pull_events_count=pull_cnt,
            wave_drag_events_count=drag_cnt,
            lotus_used_count=lotus_cnt,
            lh_at_5=me.lh_t[5] if len(me.lh_t) > 5 else None,
            lh_at_10=me.lh_t[10] if len(me.lh_t) > 10 else None,
            dn_at_10=me.dn_t[10] if len(me.dn_t) > 10 else None,
            xp_at_10=xp10,
            gold_at_10=me.gold_t[10] if len(me.gold_t) > 10 else None,
            level_at_6m=_xp_to_lvl(xp6),
            level_at_10m=_xp_to_lvl(xp10),
            deaths_before_6m=len(d_before_6),
            deaths_before_10m=len(d_before_10),
            first_two_deaths_sec=d_before_10[:2],
            kills_or_assists_before_10m=ka_before_10,
            ally_core_cn=get_hero_cn(ally_core.hero_id) if ally_core else "",
            enemy_core_cn=get_hero_cn(enemy_core.hero_id) if enemy_core else "",
            core_gold_diff_6m=c_g6,
            core_gold_diff_10m=c_g10,
            core_xp_diff_6m=c_x6,
            core_xp_diff_10m=c_x10,
            damage_dealt_to_lane_enemies=dmg_to_enemies,
            damage_taken_from_lane_enemies=dmg_from_enemies,
            zone_dwell_pct=zone_dwell_pct,
            heatmap_cells=heatmap_cells,
        )

    def _build_rotation(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        enemies: List[RawPlayerRecord],
        offlane_t1_lost_sec: Optional[int],
    ) -> RotationTimeline:
        river_runes_12m: List[Dict[str, Any]] = []
        wisdom_secs: List[int] = []
        for rl in me.runes_log:
            rk = str(rl.get("key", ""))
            rt = int(rl.get("time", 0))
            if rk == "8":
                wisdom_secs.append(rt)
            elif rt <= 750:
                river_runes_12m.append({"time_sec": rt, "rune_cn": RUNE_CN_MAP.get(rk, f"神符#{rk}")})

        team_7m_wis = any(
            str(r.get("key", "")) == "8" and 410 <= int(r.get("time", 0)) <= 520
            for tp in teammates
            for r in tp.runes_log
        )
        team_14m_wis = any(
            str(r.get("key", "")) == "8" and 830 <= int(r.get("time", 0)) <= 960
            for tp in teammates
            for r in tp.runes_log
        )

        stack_mins: List[int] = []
        for m_idx in range(1, len(me.camps_stacked_t)):
            if me.camps_stacked_t[m_idx] > me.camps_stacked_t[m_idx - 1]:
                stack_mins.append(m_idx)

        # Early rotations producing kills on non-lane enemies before 13m
        other_lane_npcs = {ep.hero_npc for ep in enemies if ep.lane != me.lane and ep.hero_npc}
        early_rot_kills = sum(
            1 for kl in me.kills_log
            if int(kl.get("time", 999)) <= 780 and kl.get("key") in other_lane_npcs
        )

        ready_7m: Optional[bool] = None
        ready_20m: Optional[bool] = None
        if bundle.data_tier == DataTier.L3_DEM and bundle.tick_positions:
            # Wisdom rune / shrine areas: left offlane (x~78, y~132) or right offlane (x~178, y~124)
            ready_7m = False
            for check_s in range(385, 422):
                snaps = bundle.tick_positions.get(str(check_s)) or []
                mine = next((s for s in snaps if s.get("slot") == me.slot), None)
                if mine and (mine["x"] <= 92 or mine["x"] >= 164):
                    ready_7m = True
                    break
            if bundle.duration >= 1230:
                ready_20m = False
                for check_s in range(1165, 1210):
                    snaps = bundle.tick_positions.get(str(check_s)) or []
                    mine = next((s for s in snaps if s.get("slot") == me.slot), None)
                    if mine:
                        ready_20m = True
                        break

        return RotationTimeline(
            river_runes_12m=river_runes_12m,
            wisdom_runes_claimed_sec=wisdom_secs,
            team_secured_7m_wisdom=team_7m_wis,
            team_secured_14m_wisdom=team_14m_wis,
            ready_at_7m_wisdom_30s_early=ready_7m,
            ready_at_20m_tormentor_30s_early=ready_20m,
            twin_gate_uses=int(me.ability_uses.get("ability_capture", 0)),
            watcher_captures=int(me.ability_uses.get("ability_lamp_use", 0)),
            tp_uses_total=int(me.item_uses.get("tpscroll", 0)),
            stack_minutes=stack_mins,
            total_stacks=int(me.camps_stacked or len(stack_mins)),
            early_other_lane_kills_assists=early_rot_kills,
            our_offlane_t1_lost_sec=offlane_t1_lost_sec,
        )

    def _build_wards(
        self,
        me: RawPlayerRecord,
        npc_to_id: Dict[str, int],
        get_adv_at_sec: Any,
        get_t1_status_at_sec: Any,
        all_team_smokes: List[int],
    ) -> List[WardLifecycle]:
        wards: List[WardLifecycle] = []
        obs_left_by_handle = {w.get("ehandle"): w for w in me.obs_left_log if w.get("ehandle") is not None}

        for ob in me.obs_log:
            p_sec = int(ob.get("time", 0))
            wx, wy = float(ob.get("x", 128.0)), float(ob.get("y", 128.0))
            eh = ob.get("ehandle")
            left = obs_left_by_handle.get(eh)
            if left is None:
                # Fallback spatial match
                left = next(
                    (
                        lw for lw in me.obs_left_log
                        if int(lw.get("time", -999)) >= p_sec
                        and grid_distance(wx, wy, float(lw.get("x", 0)), float(lw.get("y", 0))) <= 1.8
                    ),
                    None,
                )
            rem_sec = int(left["time"]) if left and "time" in left else None
            lifespan = (rem_sec - p_sec) if rem_sec is not None else None
            atk_raw = str((left or {}).get("attackername") or "")
            dewarded = bool(
                lifespan is not None
                and lifespan < 335
                and atk_raw
                and atk_raw != me.hero_npc
            )
            killer_cn = _npc_to_cn(atk_raw, npc_to_id) if dewarded else ""

            z_key, z_cn, is_enemy_terr, is_cliff = classify_map_zone(wx, wy, me.is_radiant)
            adv = get_adv_at_sec(max(0, p_sec))
            _, dark_outer = get_t1_status_at_sec(max(0, p_sec))
            near_smoke = any(0 <= (p_sec - st) <= 65 for st in all_team_smokes)

            wards.append(
                WardLifecycle(
                    ward_type="observer",
                    placed_sec=p_sec,
                    removed_sec=rem_sec,
                    lifespan_sec=lifespan,
                    was_dewarded_early=dewarded,
                    destroyed_by_cn=killer_cn,
                    x=wx,
                    y=wy,
                    zone_key=z_key,
                    zone_cn=z_cn,
                    is_enemy_territory=is_enemy_terr,
                    is_cliff_pillar=is_cliff,
                    macro_state=self._macro_state_for_adv(adv),
                    all_t1_fallen=dark_outer,
                    placed_near_smoke=near_smoke,
                )
            )

        for sn in me.sen_log:
            p_sec = int(sn.get("time", 0))
            wx, wy = float(sn.get("x", 128.0)), float(sn.get("y", 128.0))
            z_key, z_cn, is_enemy_terr, is_cliff = classify_map_zone(wx, wy, me.is_radiant)
            adv = get_adv_at_sec(max(0, p_sec))
            _, dark_outer = get_t1_status_at_sec(max(0, p_sec))
            near_smoke = any(0 <= (p_sec - st) <= 65 for st in all_team_smokes)
            wards.append(
                WardLifecycle(
                    ward_type="sentry",
                    placed_sec=p_sec,
                    removed_sec=None,
                    lifespan_sec=None,
                    was_dewarded_early=False,
                    destroyed_by_cn="",
                    x=wx,
                    y=wy,
                    zone_key=z_key,
                    zone_cn=z_cn,
                    is_enemy_territory=is_enemy_terr,
                    is_cliff_pillar=is_cliff,
                    macro_state=self._macro_state_for_adv(adv),
                    all_t1_fallen=dark_outer,
                    placed_near_smoke=near_smoke,
                )
            )
        wards.sort(key=lambda w: w.placed_sec)
        return wards

    def _build_minute_slices(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        our_gold_adv_by_min: List[int],
        get_t1_status_at_sec: Any,
        wards: List[WardLifecycle],
    ) -> List[MinuteMacroSlice]:
        max_m = min(
            len(our_gold_adv_by_min),
            max(len(me.gold_t), len(me.lh_t), bundle.duration // 60 + 1),
        )
        # Identify highest-networth allied core (excluding self) for babysitting proximity
        ally_cores = sorted(
            [p for p in teammates if p.player_slot != me.player_slot],
            key=lambda p: p.net_worth,
            reverse=True,
        )
        top_core_slots = [p.slot for p in ally_cores[:2]]

        slices: List[MinuteMacroSlice] = []
        for m in range(1, max_m):
            adv = our_gold_adv_by_min[m] if m < len(our_gold_adv_by_min) else 0
            m_state = self._macro_state_for_adv(adv)
            t1_cnt, dark_outer = get_t1_status_at_sec(m * 60)

            lh_d = (me.lh_t[m] - me.lh_t[m - 1]) if len(me.lh_t) > m else 0
            g_d = (me.gold_t[m] - me.gold_t[m - 1]) if len(me.gold_t) > m else 0
            x_d = (me.xp_t[m] - me.xp_t[m - 1]) if len(me.xp_t) > m else 0
            hd_d = (me.hero_damage_t[m] - me.hero_damage_t[m - 1]) if len(me.hero_damage_t) > m else 0
            st_d = (me.camps_stacked_t[m] - me.camps_stacked_t[m - 1]) if len(me.camps_stacked_t) > m else 0
            w_cnt = sum(1 for w in wards if (m - 1) * 60 <= w.placed_sec < m * 60)

            if hd_d >= 450:
                act = "FIGHT"
            elif lh_d >= 3:
                act = "FARM_WAVE"
            elif w_cnt > 0 or st_d > 0:
                act = "VISION_STACK"
            elif x_d < 140 and lh_d == 0 and hd_d < 120:
                act = "IDLE_WANDER"
            else:
                act = "ROTATE_POSITION"

            enemy_half_pct: Optional[float] = None
            babysit_pct: Optional[float] = None
            if bundle.data_tier == DataTier.L3_DEM and bundle.tick_positions:
                alive_secs = 0
                eh_secs = 0
                bs_secs = 0
                for s in range((m - 1) * 60, m * 60):
                    snaps = bundle.tick_positions.get(str(s))
                    if not snaps:
                        continue
                    mine = next((x for x in snaps if x.get("slot") == me.slot and x.get("alive")), None)
                    if not mine:
                        continue
                    alive_secs += 1
                    mx, my = float(mine["x"]), float(mine["y"])
                    if is_in_enemy_half(mx, my, me.is_radiant):
                        eh_secs += 1
                    for cslot in top_core_slots:
                        csnap = next((x for x in snaps if x.get("slot") == cslot and x.get("alive")), None)
                        if csnap:
                            dist = grid_distance(mx, my, float(csnap["x"]), float(csnap["y"]))
                            if 3.2 <= dist <= 11.5:
                                bs_secs += 1
                                break
                if alive_secs > 0:
                    enemy_half_pct = round(eh_secs / alive_secs * 100.0, 1)
                    babysit_pct = round(bs_secs / alive_secs * 100.0, 1)

            slices.append(
                MinuteMacroSlice(
                    minute=m,
                    our_gold_adv=adv,
                    macro_state=m_state,
                    our_t1_fallen_count=t1_cnt,
                    all_our_t1_fallen=dark_outer,
                    lh_delta=lh_d,
                    gold_delta=g_d,
                    xp_delta=x_d,
                    hero_dmg_delta=hd_d,
                    stacks_delta=st_d,
                    wards_placed=w_cnt,
                    activity=act,
                    enemy_half_pct=enemy_half_pct,
                    babysit_core_pct=babysit_pct,
                )
            )
        return slices

    def _build_teamfights(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        enemies: List[RawPlayerRecord],
        my_deaths_raw: List[Dict[str, Any]],
        get_adv_at_sec: Any,
    ) -> List[TeamfightEpisode]:
        episodes: List[TeamfightEpisode] = []
        aegis_times = [
            int(o.get("time", 0))
            for o in bundle.objectives
            if o.get("type") == "CHAT_MESSAGE_AEGIS"
            and ((int(o.get("player_slot", 0)) < 128) == me.is_radiant)
        ]

        # Collect all allied death timestamps for first-allied-death check
        allied_deaths_all: List[Tuple[int, int]] = []
        my_team_npcs = {tp.hero_npc: tp.slot for tp in teammates if tp.hero_npc}
        for ep in enemies:
            for kl in ep.kills_log:
                knpc = kl.get("key")
                if knpc in my_team_npcs:
                    allied_deaths_all.append((int(kl.get("time", 0)), my_team_npcs[knpc]))
        allied_deaths_all.sort(key=lambda x: x[0])

        for idx, tf in enumerate(bundle.raw_teamfights, start=1):
            t_start = int(tf.get("start", 0))
            t_end = int(tf.get("end", t_start + 15))
            tf_players = tf.get("players") or []
            if len(tf_players) < 10:
                continue

            adv_before = get_adv_at_sec(max(0, t_start))
            m_state = self._macro_state_for_adv(adv_before)

            our_part = 0
            enemy_part = 0
            our_deaths = 0
            enemy_deaths = 0
            our_gold_swing = 0
            enemy_gold_swing = 0

            for slot_i, tfp in enumerate(tf_players[:10]):
                p_is_rad = slot_i < 5
                active = (
                    int(tfp.get("deaths") or 0) > 0
                    or int(tfp.get("damage") or 0) > 60
                    or int(tfp.get("healing") or 0) > 60
                    or bool(tfp.get("ability_uses"))
                )
                if p_is_rad == me.is_radiant:
                    if active:
                        our_part += 1
                    our_deaths += int(tfp.get("deaths") or 0)
                    our_gold_swing += int(tfp.get("gold_delta") or 0)
                else:
                    if active:
                        enemy_part += 1
                    enemy_deaths += int(tfp.get("deaths") or 0)
                    enemy_gold_swing += int(tfp.get("gold_delta") or 0)

            my_tf = tf_players[me.slot]
            me_died = int(my_tf.get("deaths") or 0) > 0
            me_part = (
                me_died
                or int(my_tf.get("damage") or 0) > 50
                or int(my_tf.get("healing") or 0) > 50
                or bool(my_tf.get("ability_uses"))
            )

            died_first = False
            if me_died:
                fight_ally_deaths = [
                    slot_id for dt, slot_id in allied_deaths_all if (t_start - 3) <= dt <= (t_end + 3)
                ]
                if fight_ally_deaths and fight_ally_deaths[0] == me.slot:
                    died_first = True

            net_swing = our_gold_swing - enemy_gold_swing
            won = (enemy_deaths > our_deaths) or (enemy_deaths == our_deaths and net_swing > 0)

            # Check objectives converted within 65s after fight end
            enemy_bldg_tag = "badguys" if me.is_radiant else "goodguys"
            converted: List[str] = []
            for obj in bundle.objectives:
                ot = int(obj.get("time") or 0)
                if t_start <= ot <= t_end + 65:
                    otype = str(obj.get("type") or "")
                    okey = str(obj.get("key") or "")
                    if otype == "building_kill" and enemy_bldg_tag in okey:
                        converted.append(f"推掉{format_building_cn(okey, me.is_radiant)}")
                    elif otype in ("CHAT_MESSAGE_ROSHAN_KILL", "CHAT_MESSAGE_AEGIS"):
                        p_slot_o = obj.get("player_slot")
                        o_team = obj.get("team")
                        if (p_slot_o is not None and (int(p_slot_o) < 128) == me.is_radiant) or (
                            o_team == (2 if me.is_radiant else 3)
                        ):
                            converted.append("控下肉山/不朽盾")
                    elif "MINIBOSS" in otype or "tormentor" in okey.lower():
                        converted.append("击杀魔方(拿魔晶)")

            # Check high-ground siege throw without Aegis
            has_aegis = any(0 <= (t_start - at) <= 300 for at in aegis_times)
            on_enemy_hg = False
            for slot_i, tfp in enumerate(tf_players[:10]):
                if (slot_i < 5) == me.is_radiant:
                    for x_str, yd in (tfp.get("deaths_pos") or {}).items():
                        if isinstance(yd, dict):
                            for y_str in yd.keys():
                                if is_enemy_high_ground(float(x_str), float(y_str), me.is_radiant):
                                    on_enemy_hg = True
            hg_throw = bool(adv_before >= 3000 and (not has_aegis) and on_enemy_hg and (not won) and our_deaths >= 2)

            episodes.append(
                TeamfightEpisode(
                    index=idx,
                    start_sec=t_start,
                    end_sec=t_end,
                    macro_state=m_state,
                    our_gold_adv_before=adv_before,
                    our_participants=our_part,
                    enemy_participants=enemy_part,
                    numbers_advantage=our_part - enemy_part,
                    player_participated=me_part,
                    player_died=me_died,
                    player_died_first_on_team=died_first,
                    our_deaths=our_deaths,
                    enemy_deaths=enemy_deaths,
                    our_gold_swing=net_swing,
                    won_fight=won,
                    player_damage=int(my_tf.get("damage") or 0),
                    player_healing=int(my_tf.get("healing") or 0),
                    player_spells_cast=dict(my_tf.get("ability_uses") or {}),
                    player_items_used=dict(my_tf.get("item_uses") or {}),
                    high_ground_siege_without_aegis=hg_throw,
                    objectives_converted_65s=converted,
                )
            )
        return episodes

    def _build_death_contexts(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        enemies: List[RawPlayerRecord],
        my_deaths_raw: List[Dict[str, Any]],
        teamfights: List[TeamfightEpisode],
        wards: List[WardLifecycle],
        get_adv_at_sec: Any,
        get_t1_status_at_sec: Any,
    ) -> List[DeathContext]:
        # All enemy deaths timestamps for `traded_within_12s`
        enemy_death_secs: List[int] = []
        enemy_npcs = {ep.hero_npc for ep in enemies if ep.hero_npc}
        for tp in teammates:
            for kl in tp.kills_log:
                if kl.get("key") in enemy_npcs:
                    enemy_death_secs.append(int(kl.get("time", 0)))

        # Active save items purchased timestamp lookup
        owned_save_at: Dict[str, int] = {}
        for pl in me.purchase_log:
            k = str(pl.get("key") or "")
            if k in ACTIVE_SAVE_ITEMS and k not in owned_save_at:
                owned_save_at[k] = int(pl.get("time", 0))

        contexts: List[DeathContext] = []
        for d in my_deaths_raw:
            t = int(d["time_sec"])
            adv = get_adv_at_sec(max(0, t))
            _, dark_outer = get_t1_status_at_sec(max(0, t))

            tf_match = next(
                (tf for tf in teamfights if (tf.start_sec - 4) <= t <= (tf.end_sec + 4)),
                None,
            )
            in_tf = tf_match is not None
            first_ally_d = bool(tf_match and tf_match.player_died_first_on_team)

            warding_20s = any(0 <= (t - w.placed_sec) <= 22 for w in wards)
            traded_12s = any(-10 <= (ed - t) <= 12 for ed in enemy_death_secs)

            unused_saves_cn: List[str] = []
            for s_item, acq_t in owned_save_at.items():
                if acq_t <= t - 15:
                    if tf_match is not None:
                        if tf_match.player_items_used.get(s_item, 0) == 0:
                            unused_saves_cn.append(get_item_cn(s_item))
                    elif me.item_uses.get(s_item, 0) == 0:
                        unused_saves_cn.append(get_item_cn(s_item))

            iso: Optional[bool] = None
            near_enemies: Optional[int] = None
            in_eh: Optional[bool] = None
            dx: Optional[float] = None
            dy: Optional[float] = None

            if bundle.data_tier == DataTier.L3_DEM and bundle.tick_positions:
                # Sample 2 seconds before death to get true pre-death position
                snaps = (
                    bundle.tick_positions.get(str(t - 2))
                    or bundle.tick_positions.get(str(t - 1))
                    or bundle.tick_positions.get(str(t))
                )
                if snaps:
                    mine = next((s for s in snaps if s.get("slot") == me.slot), None)
                    if mine:
                        dx, dy = float(mine["x"]), float(mine["y"])
                        in_eh = is_in_enemy_half(dx, dy, me.is_radiant)
                        ally_near = 0
                        enemy_near = 0
                        for s in snaps:
                            s_slot = int(s.get("slot", -1))
                            if s_slot == me.slot or not s.get("alive"):
                                continue
                            dist = grid_distance(dx, dy, float(s["x"]), float(s["y"]))
                            if dist <= 14.0:  # ~1792 units
                                if (s_slot < 5) == me.is_radiant:
                                    ally_near += 1
                                else:
                                    enemy_near += 1
                        iso = (ally_near == 0)
                        near_enemies = enemy_near

            contexts.append(
                DeathContext(
                    time_sec=t,
                    killer_cn=d["killer_cn"],
                    macro_state=self._macro_state_for_adv(adv),
                    all_t1_fallen=dark_outer,
                    in_teamfight=in_tf,
                    first_allied_death_in_fight=first_ally_d,
                    gold_lost=d.get("gold_lost"),
                    respawn_sec=d.get("respawn_sec"),
                    warding_within_20s_before=warding_20s,
                    unused_owned_save_items_cn=unused_saves_cn,
                    traded_within_12s=traded_12s,
                    isolated_no_ally_1800=iso,
                    nearby_enemies_count=near_enemies,
                    in_enemy_half=in_eh,
                    x=dx,
                    y=dy,
                )
            )
        return contexts

    def _build_power_spikes(
        self,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        teamfights: List[TeamfightEpisode],
        all_team_smokes: List[int],
        get_adv_at_sec: Any,
    ) -> List[PowerSpikeWindow]:
        spikes: List[PowerSpikeWindow] = []
        for tp in teammates:
            is_self = (tp.player_slot == me.player_slot)
            seen_sp = set()
            for pl in tp.purchase_log:
                k = str(pl.get("key") or "")
                t = int(pl.get("time") or 0)
                if k in SPIKE_WATCH_ITEMS and k not in seen_sp and 420 <= t <= 1900:
                    seen_sp.add(k)
                    next_sm = next((st for st in all_team_smokes if st >= t - 10), None)
                    next_tf = next((tf for tf in teamfights if tf.start_sec >= t), None)
                    candidates = [x for x in (next_sm, next_tf.start_sec if next_tf else None) if x is not None]
                    first_act = min(candidates) if candidates else None
                    latency = max(0, first_act - t) if first_act is not None else None
                    conv = bool(next_tf and (next_tf.start_sec - t) <= 150 and next_tf.won_fight)
                    spikes.append(
                        PowerSpikeWindow(
                            owner_cn=get_hero_cn(tp.hero_id),
                            is_self=is_self,
                            item_key=k,
                            item_cn=get_item_cn(k),
                            acquired_sec=t,
                            macro_state=self._macro_state_for_adv(get_adv_at_sec(t)),
                            next_smoke_or_fight_sec=first_act,
                            response_latency_sec=latency,
                            converted_objective_or_kill=conv,
                        )
                    )
        spikes.sort(key=lambda s: s.acquired_sec)
        return spikes

    def _build_turning_points(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        our_gold_adv_by_min: List[int],
        my_deaths_raw: List[Dict[str, Any]],
    ) -> List[TurningPointEpisode]:
        if len(our_gold_adv_by_min) < 8:
            return []
        candidates: List[Tuple[int, int, int]] = []
        for m in range(5, len(our_gold_adv_by_min) - 3):
            swing = our_gold_adv_by_min[m + 3] - our_gold_adv_by_min[m]
            if abs(swing) >= 2500:
                candidates.append((abs(swing), m, swing))
        candidates.sort(key=lambda x: x[0], reverse=True)

        chosen_mins: List[int] = []
        episodes: List[TurningPointEpisode] = []
        for _, m, swing in candidates:
            if any(abs(m - cm) <= 3 for cm in chosen_mins):
                continue
            chosen_mins.append(m)
            w_start, w_end = m * 60, (m + 3) * 60
            evs: List[str] = []
            for obj in bundle.objectives:
                ot = int(obj.get("time") or 0)
                if w_start <= ot <= w_end:
                    otype = str(obj.get("type") or "")
                    okey = str(obj.get("key") or "")
                    if otype == "building_kill":
                        evs.append(f"{ot // 60:02d}:{ot % 60:02d} 摧毁{format_building_cn(okey, me.is_radiant)}")
                    elif "ROSHAN" in otype or "AEGIS" in otype:
                        evs.append(f"{ot // 60:02d}:{ot % 60:02d} 肉山/不朽盾易主")
            my_d_cnt = sum(1 for d in my_deaths_raw if w_start <= d["time_sec"] <= w_end)
            bb_cnt = sum(1 for b in me.buyback_log if w_start <= int(b.get("time", -1)) <= w_end)
            episodes.append(
                TurningPointEpisode(
                    start_min=m,
                    end_min=m + 3,
                    gold_swing=swing,
                    adv_before=our_gold_adv_by_min[m],
                    adv_after=our_gold_adv_by_min[m + 3],
                    key_events=evs[:5],
                    player_deaths_in_window=my_d_cnt,
                    buybacks_in_window=bb_cnt,
                )
            )
            if len(episodes) >= 2:
                break
        episodes.sort(key=lambda e: e.start_min)
        return episodes
