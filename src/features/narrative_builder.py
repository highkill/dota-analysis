"""V3 Narrative Feature Builder (Module 2 `src/features/narrative_builder.py`).
Transforms `RawMatchBundle` + base `MatchFeatureBundle` into:
  1) `DraftAnalysisProfile` (5v5 capability comparison, timing curves, 2v2 lane matchup, Pos 4 counter-items & targets)
  2) `List[TimelineChapter]` (5~6 chronological match segments with `.dem` movement & action timelines)
  3) `List[MicroSequenceWindow]` (second-by-second play-by-play reconstruction for laning skirmishes & top 3 teamfights)
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from src.constants_zh import get_hero_cn, get_item_cn
from src.features.entities import (
    DraftAnalysisProfile,
    MacroState,
    MatchFeatureBundle,
    MicroActionStep,
    MicroSequenceWindow,
    TeamfightEpisode,
    TimelineChapter,
)
from src.features.hero_tactical_db import HeroTacticalDB, get_ability_cn
from src.features.map_geometry import (
    MAP_GRID_MAX,
    MAP_GRID_MIN,
    classify_map_zone,
    grid_distance,
)
from src.ingestion.models import RawMatchBundle, RawPlayerRecord

MAJOR_ALLY_ULTS = {
    "magnataur_reverse_polarity",
    "earthshaker_echo_slam",
    "faceless_void_chronosphere",
    "faceless_void_time_zone",
    "tidehunter_ravage",
    "sandking_epicenter",
    "nevermore_requiem",
    "puck_dream_coil",
    "enigma_black_hole",
    "mars_arena_of_blood",
    "monkey_king_wukongs_command",
    "treant_overgrowth",
    "queenofpain_sonic_wave",
    "razor_eye_of_the_storm",
    "beastmaster_primal_roar",
    "axe_berserkers_call",
    "juggernaut_omni_slash",
    "spectre_haunt",
    "disruptor_static_storm",
    "silencer_global_silence",
    "winter_wyvern_winters_curse",
    "omniknight_guardian_angel",
    "oracle_false_promise",
    "necrolyte_reapers_scythe",
    "primal_beast_pulverize",
}

HIGH_IMPACT_ABILITY_KEYWORDS = (
    "reverse_polarity", "echo_slam", "chronosphere", "time_zone", "ravage",
    "epicenter", "requiem", "dream_coil", "black_hole", "arena_of_blood",
    "wukongs_command", "overgrowth", "sonic_wave", "eye_of_the_storm",
    "time_lapse", "reapers_scythe", "guardian_angel", "martyr", "false_promise",
    "fates_edict", "primal_roar", "berserkers_call", "culling_blade",
    "omni_slash", "blade_fury", "healing_ward", "haunt", "shadow_step",
    "pulverize", "onslaught", "tempest_double", "magnetic_field", "suicide",
    "global_silence", "static_storm", "glimpse", "winters_curse", "cold_embrace",
    "disruption", "demonic_purge", "borrowed_time", "aphotic_shield", "doom",
    "hookshot", "ghostship", "stampede", "hoof_stomp", "finger_of_death",
    "mass_serpent_ward", "shackles", "voodoo", "impale", "burrowstrike",
    "fissure", "telekinesis", "spell_steal", "hellfire_blast", "storm_bolt",
    "dragon_tail", "elder_dragon_form", "avalanche", "toss", "meat_hook",
    "dismember", "spear", "pounce", "shadow_dance", "sinister_gaze",
    "chain_frost", "frost_shield", "static_link", "living_armor", "purification",
)

ALLY_INITIATION_KEYWORDS = (
    "reverse_polarity", "echo_slam", "chronosphere", "ravage", "burrowstrike",
    "fissure", "arena_of_blood", "overgrowth", "primal_roar", "berserkers_call",
    "avalanche", "toss", "dragon_tail", "hoof_stomp", "storm_bolt", "hellfire_blast",
    "impale", "voodoo", "shackles", "sinister_gaze", "meat_hook", "dismember",
    "hookshot", "spear", "telekinesis", "dream_coil",
)

NOISY_OR_TOGGLE_SPELLS = {
    "ability_lamp_use", "ability_capture", "ability_pluck_famango",
    "rubick_telekinesis_land", "hoodwink_sharpshooter_release",
    "templar_assassin_trap", "pudge_rot", "witch_doctor_voodoo_restoration",
    "clinkz_searing_arrows", "drow_ranger_frost_arrows", "viper_poison_attack",
    "huskar_burning_spear", "silencer_glaives_of_wisdom", "jakiro_liquid_fire",
    "jakiro_liquid_frost", "kunkka_tidebringer", "medusa_mana_shield",
    "morphling_morph_agi", "morphling_morph_str", "leshrac_pulse_nova",
}

KEY_TACTICAL_ITEMS = {
    "blink", "overwhelming_blink", "swift_blink", "arcane_blink",
    "black_king_bar", "glimmer_cape", "force_staff", "hurricane_pike",
    "ghost", "ethereal_blade", "cyclone", "wind_waker", "lotus_orb",
    "sheepstick", "orchid", "bloodthorn", "abyssal_blade", "heavens_halberd",
    "harpoon", "aeon_disk", "pipe", "mekansm", "guardian_greaves",
    "crimson_guard", "solar_crest", "pavise", "consecrated_wraps",
    "essence_distiller", "spirit_vessel", "urn_of_shadows",
    "satanic", "refresher", "manta", "shivas_guard", "nullifier",
    "blade_mail", "silver_edge", "invis_sword", "smoke_of_deceit", "dust",
    "cheese", "roshans_banner",
}

IMMUNE_OR_BAD_TARGET_MODS = (
    "black_king_bar",
    "bkb",
    "repel",
    "martyr",
    "heavenly_grace",
    "guardian_angel",
    "borrowed_time",
    "cold_embrace",
)

SAVE_AND_WAND_ITEMS = {
    "glimmer_cape",
    "force_staff",
    "hurricane_pike",
    "ghost",
    "cyclone",
    "wind_waker",
    "lotus_orb",
    "consecrated_wraps",
    "pavise",
    "solar_crest",
    "magic_wand",
    "magic_stick",
    "essence_distiller",
    "urn_of_shadows",
    "spirit_vessel",
}


def _fmt_mmss(sec: int) -> str:
    neg = sec < 0
    s = abs(int(sec))
    return f"{'-' if neg else ''}{s // 60:02d}:{s % 60:02d}"


def _unit_name_cn(raw_name: str, npc_to_cn: Dict[str, str]) -> str:
    if not raw_name or raw_name == "dota_unknown":
        return ""
    if raw_name in npc_to_cn:
        return npc_to_cn[raw_name]
    low = raw_name.lower()
    if "flagbearer" in low:
        return "夜魇旗手小兵" if "badguys" in low else "天辉旗手小兵"
    if "siege" in low:
        return "夜魇攻城车" if "badguys" in low else "天辉攻城车"
    if "beastmaster_hawk" in low or low.endswith("_hawk"):
        return "兽王战鹰"
    if "beastmaster_boar" in low or low.endswith("_boar"):
        return "兽王豪猪"
    if "eidolon" in low:
        return "小谜团"
    if "furion_treant" in low or low.endswith("_treant"):
        return "先知树人"
    if "forged_spirit" in low:
        return "熔炉火人"
    if "plague_ward" in low:
        return "瘟疫蛇棒"
    if "ice_spire" in low:
        return "寒冰尖柱"
    if "creep_badguys" in low:
        return "夜魇线上小兵"
    if "creep_goodguys" in low:
        return "天辉线上小兵"
    if "neutral_" in low:
        return "中立野怪"
    if "tower" in low:
        return "敌方防御塔" if "badguys" in low or "goodguys" in low else "防御塔"
    if "roshan" in low:
        return "肉山"
    if "tormentor" in low or "miniboss" in low:
        return "痛苦魔方"
    return raw_name.replace("npc_dota_hero_", "").replace("npc_dota_", "")


class NarrativeFeatureExtractor:
    def __init__(self) -> None:
        self.hero_db = HeroTacticalDB()

    def build_draft_profile(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        enemies: List[RawPlayerRecord],
        fb: MatchFeatureBundle,
    ) -> DraftAnalysisProfile:
        ally_profs = [self.hero_db.get_hero_profile(p.hero_id) for p in teammates]
        enemy_profs = [self.hero_db.get_hero_profile(p.hero_id) for p in enemies]

        axes = ("initiation", "counter_save", "aoe_waveclear", "tower_push", "pickoff_mobility", "late_scaling")

        def _team_axis_score(profs: List[Dict[str, Any]], axis: str) -> int:
            vals = sorted([int(p[axis]) for p in profs], reverse=True)
            if not vals:
                return 50
            # Weighted top-3 + team average so standout specialists register accurately
            top_w = (vals[0] * 0.42) + (vals[min(1, len(vals) - 1)] * 0.28) + (sum(vals) / len(vals) * 0.30)
            return max(25, min(98, int(round(top_w * 10.2))))

        our_scores = {ax: _team_axis_score(ally_profs, ax) for ax in axes}
        enemy_scores = {ax: _team_axis_score(enemy_profs, ax) for ax in axes}

        enemy_tags: Set[str] = set()
        for ep in enemy_profs:
            enemy_tags.update(ep["tags"])

        late_diff = our_scores["late_scaling"] - enemy_scores["late_scaling"]
        if late_diff <= -7 or ("illusion_swarm" in enemy_tags and our_scores["aoe_waveclear"] < 82):
            urgency = "MUST_SNOWBALL_EARLY"
            our_win_window = "前中期强节奏推进窗（14–27分钟双关键装强势期，忌拖35分钟以后）"
            enemy_win_window = "32分钟后大核/幻象成型接管期（拖入慢节奏刷钱即敌方占优）"
        elif late_diff >= 8:
            urgency = "CAN_OUTSCALE_LATE"
            our_win_window = "中后期大核正面团战窗（稳住前18分钟外塔视野，25分钟后团战兜底更强）"
            enemy_win_window = "前22分钟提速冲脸抓崩期（敌方必须靠前期滚雪球破塔）"
        else:
            urgency = "BALANCED_MIDGAME"
            our_win_window = "中期信息差与一代肉山决胜窗（15–28分钟谁先开雾破外塔控盾谁掌握主动）"
            enemy_win_window = "中期抓单与反手团战博弈窗（双方后期曲线接近，比拼先手视野与失误率）"

        # 2v2 Lane Matchup evaluation
        my_prof = self.hero_db.get_hero_profile(me.hero_id)
        ln = fb.laning
        if ln and (ln.ally_heroes_cn or ln.enemy_heroes_cn):
            ally_lane_ids = [p.hero_id for p in teammates if get_hero_cn(p.hero_id) in ln.ally_heroes_cn]
            enemy_lane_ids = [p.hero_id for p in enemies if get_hero_cn(p.hero_id) in ln.enemy_heroes_cn]
        else:
            ally_lane_ids = [p.hero_id for p in teammates if p.player_slot != me.player_slot and p.lane == me.lane][:1]
            enemy_lane_ids = [p.hero_id for p in enemies if p.lane == me.lane][:2]

        ally_lane_p = [my_prof] + [self.hero_db.get_hero_profile(hid) for hid in ally_lane_ids]
        enemy_lane_p = [self.hero_db.get_hero_profile(hid) for hid in enemy_lane_ids]

        our_lane_str = sum(p["lane_strength"] for p in ally_lane_p) / max(1, len(ally_lane_p))
        en_lane_str = sum(p["lane_strength"] for p in enemy_lane_p) / max(1, len(enemy_lane_p))
        en_lane_tags: Set[str] = set().union(*(p["tags"] for p in enemy_lane_p)) if enemy_lane_p else set()

        if "melee_lane_dominator" in en_lane_tags:
            lane_arch = "防叠被动/防冲脸拉扯线（严禁贴脸硬拼，控线保3号位并4/6分钟积极游走）"
            lane_note = "敌方边路具备极强近身斩杀/叠层能力（如大圣/拍拍/小鱼），你必须卡侧翼树林极限距离消耗，用封小野+拉大野把兵线拽回己方塔前。"
        elif our_lane_str - en_lane_str >= 0.7 or (my_prof["is_ranged"] and len(enemy_lane_p) > 0 and not any(p["is_ranged"] for p in enemy_lane_p)):
            lane_arch = "远程消耗压制线（高频平A+技能压血线，抢3分钟莲花与经验压制）"
            lane_note = "我方手长与前3级换血占优，出门带足补给+真眼封死敌方5号位小野，不让敌方消兵，即可持续压低敌方1号位补刀状态。"
        elif en_lane_str - our_lane_str >= 0.8:
            lane_arch = "高压抗压混线（拉大野勾兵止损，到4/6分钟果断游中控符破局）"
            lane_note = "敌方2v2线上消耗或强留更凶，硬拼易连续送头养肥敌方大哥；优先勾兵/拉大野破坏兵线平衡，卡4/6分钟控符辐射中路。"
        else:
            lane_arch = "均势封拉野与莲花博弈线（谁赢野区封拉与3/6分钟莲花谁拿线权）"
            lane_note = "双方2v2正面对拼强度接近，胜负手在于0:45封敌方小野、1:15/2:15拉大野重置兵线，以及2:50提前推线抢莲花。"

        # Threats, Counter-Items & Target Priority
        threats: List[str] = []
        rec_items_keys: List[str] = []
        priority_targets: List[str] = []
        avoid_targets: List[str] = []

        for ep in enemy_profs:
            ecn = ep["hero_cn"]
            etags = ep["tags"]
            if "physical_burst_jumper" in etags:
                threats.append(f"【{ecn}】突脸物理爆发切后排")
                if "ghost" not in rec_items_keys:
                    rec_items_keys.append("ghost")
                if "force_staff" not in rec_items_keys:
                    rec_items_keys.append("force_staff")
            if "blink_aoe_initiator" in etags:
                threats.append(f"【{ecn}】跳刀/远距离先手团控秒后排")
                if "glimmer_cape" not in rec_items_keys:
                    rec_items_keys.append("glimmer_cape")
                priority_targets.append(f"【{ecn}】（卡视野断其跳刀/反手留住）")
            if "hard_dispel_save" in etags:
                threats.append(f"【{ecn}】强驱散/冰箱救人化解我方第一波先手")
                priority_targets.append(f"【{ecn}】（团战优先沉默/控住敌方救人位）")
                if ep["hero_id"] in (57, 102):
                    avoid_targets.append(f"【{ecn}】（勿把首轮单点控制砸在回光返照/魔免盾上）")
            if "high_healing_sustain" in etags:
                if "spirit_vessel" not in rec_items_keys and "essence_distiller" not in rec_items_keys:
                    rec_items_keys.append("essence_distiller")
            if "illusion_swarm" in etags:
                threats.append(f"【{ecn}】中期幻象海冲散阵型并耗光单点技能")
                avoid_targets.append(f"【{ecn}未辨明真身前的幻象】（保留AOE技能清幻象后再交单点控制）")
                if "glimmer_cape" not in rec_items_keys:
                    rec_items_keys.append("glimmer_cape")
            if "skillshot_hook_pickoff" in etags or "global_vision_deward" in etags:
                threats.append(f"【{ecn}】阴影抓单/高坡破雾威胁")
                if "force_staff" not in rec_items_keys:
                    rec_items_keys.append("force_staff")
            if "spell_steal_threat" in etags or "instant_hex_catch" in etags or "pickoff_elusive" in etags:
                priority_targets.append(f"【{ecn}】（高机动/关键反手核心，需留硬控限制）")
            if "frontline_reincarnation" in etags or "frontline_tank" in etags:
                avoid_targets.append(f"【{ecn}】（肉盾前排，忌全队把第一套爆发全交其身上）")

        if not rec_items_keys:
            rec_items_keys = ["force_staff", "glimmer_cape", "essence_distiller"]
        if not priority_targets:
            # Default to enemy supports / elusive mid
            priority_targets = [f"【{ep['hero_cn']}】" for ep in enemy_profs[:2]]

        rec_items_cn = [get_item_cn(k) for k in rec_items_keys[:4]]
        owned_all_keys = set(fb.final_items) | {str(e.get("key", "")) for e in me.purchase_log}
        # Match spirit_vessel / urn / essence_distiller family flexibly
        bought_rec: List[str] = []
        for rk in rec_items_keys[:4]:
            if rk in owned_all_keys:
                bought_rec.append(get_item_cn(rk))
            elif rk == "essence_distiller" and ("spirit_vessel" in owned_all_keys or "urn_of_shadows" in owned_all_keys):
                bought_rec.append(get_item_cn("spirit_vessel" if "spirit_vessel" in owned_all_keys else "urn_of_shadows"))
            elif rk == "force_staff" and "hurricane_pike" in owned_all_keys:
                bought_rec.append(get_item_cn("hurricane_pike"))
            elif rk == "ghost" and "ethereal_blade" in owned_all_keys:
                bought_rec.append(get_item_cn("ethereal_blade"))

        return DraftAnalysisProfile(
            ally_heroes_meta=[
                {
                    "hero_id": p.hero_id,
                    "hero_cn": get_hero_cn(p.hero_id),
                    "is_me": p.player_slot == me.player_slot,
                }
                for p in teammates
            ],
            enemy_heroes_meta=[
                {
                    "hero_id": p.hero_id,
                    "hero_cn": get_hero_cn(p.hero_id),
                    "is_me": False,
                }
                for p in enemies
            ],
            our_scores=our_scores,
            enemy_scores=enemy_scores,
            our_peak_window=our_win_window,
            enemy_peak_window=enemy_win_window,
            tempo_urgency=urgency,
            lane_2v2_archetype=lane_arch,
            lane_2v2_notes=lane_note,
            enemy_key_threats_cn=list(dict.fromkeys(threats))[:4],
            recommended_pos4_items_cn=rec_items_cn,
            bought_recommended_items_cn=bought_rec,
            priority_control_targets_cn=list(dict.fromkeys(priority_targets))[:3],
            avoid_first_targets_cn=list(dict.fromkeys(avoid_targets))[:3],
        )

    def build_timeline_chapters(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        fb: MatchFeatureBundle,
        get_adv_at_sec: Callable[[int], int],
        format_building_cn_fn: Callable[[str, bool], str],
    ) -> List[TimelineChapter]:
        dur = max(600, bundle.duration)
        raw_defs = [
            ("early_lane", "开局抢线与封拉野期", 0, min(dur, 180)),
            ("first_night_wisdom", "首夜游走、控符与7m经验符期", 180, min(dur, 450)),
            ("ult_and_t1", "到6大招起节奏与外一塔攻防期", 450, min(dur, 840)),
            ("midgame_spike", "中期核心首件关键装破局期", 840, min(dur, 1320)),
            ("roshan_map_control", "中后期控盾占图与暗图视野博弈期", 1320, min(dur, 1920)),
            ("high_ground_endgame", "后期高地决胜与买活终局期", 1920, dur),
        ]
        chapter_specs = [(pk, lbl, s, e) for (pk, lbl, s, e) in raw_defs if e - s >= 90]

        # Pre-index player combat events for TP / Smoke / Ability counts
        my_combat_evs = [
            ev for ev in bundle.dem_combat_events
            if ev.get("slot") == me.slot or ev.get("attacker") == me.hero_npc
        ]
        ally_slots = {p.slot for p in teammates}
        enemy_slots = {p.slot for p in bundle.players if p.slot not in ally_slots}
        slot_to_cn = {p.slot: get_hero_cn(p.hero_id) for p in bundle.players}
        npc_to_cn = {p.hero_npc: get_hero_cn(p.hero_id) for p in bundle.players if p.hero_npc}

        # Pre-index player alive tick coordinates (handles both 1s dense .dem & sparse test ticks)
        my_alive_ticks: List[Tuple[int, float, float]] = []
        enemy_ticks_by_slot: Dict[int, Dict[int, Tuple[float, float]]] = {}
        if bundle.tick_positions:
            for k_str, snaps in bundle.tick_positions.items():
                try:
                    t_val = int(k_str)
                except ValueError:
                    continue
                if not snaps:
                    continue
                for sn in snaps:
                    sl = sn.get("slot")
                    if sl == me.slot and sn.get("alive", True) and sn.get("x") is not None and sn.get("y") is not None:
                        my_alive_ticks.append((t_val, float(sn["x"]), float(sn["y"])))
                    elif sl in enemy_slots and sn.get("x") is not None and sn.get("y") is not None:
                        enemy_ticks_by_slot.setdefault(int(sl), {})[t_val] = (float(sn["x"]), float(sn["y"]))
            my_alive_ticks.sort(key=lambda item: item[0])

        def _me_pos_near(target_sec: int, max_delta: int = 8) -> Optional[Tuple[float, float]]:
            best_xy: Optional[Tuple[float, float]] = None
            best_dt = max_delta + 1
            for t_val, gx, gy in my_alive_ticks:
                dt = abs(t_val - target_sec)
                if dt < best_dt:
                    best_dt = dt
                    best_xy = (gx, gy)
                if t_val > target_sec + max_delta:
                    break
            return best_xy

        # Pre-index timestamps where player damaged or cast on an enemy slot (for assist attribution)
        my_offense_on_slot: Dict[int, List[int]] = {}
        for ev in bundle.dem_combat_events:
            if ev.get("slot") == me.slot and ev.get("target_slot") in enemy_slots:
                if ev.get("kind") in ("damage", "ability", "item"):
                    my_offense_on_slot.setdefault(int(ev["target_slot"]), []).append(int(ev.get("time_sec", -999)))

        chapters: List[TimelineChapter] = []
        for idx, (pkey, label, s_sec, e_sec) in enumerate(chapter_specs, start=1):
            w_start = -80 if idx == 1 else s_sec
            s_min = max(0, s_sec // 60)
            e_min = min(len(fb.minute_slices), max(s_min + 1, (e_sec + 59) // 60))
            sub_slices = [sl for sl in fb.minute_slices if s_min < sl.minute <= e_min]

            adv_s = get_adv_at_sec(s_sec)
            adv_e = get_adv_at_sec(min(dur, e_sec))
            avg_adv = (adv_s + adv_e) // 2
            m_state = MacroState.AHEAD if avg_adv >= 3000 else (MacroState.DEFICIT if avg_adv <= -3000 else MacroState.EVEN)

            # Zone dwell & 3x3 thermal heatmap cells from L3 `.dem` tick_positions
            zone_counts: Counter[str] = Counter()
            heat_bins: Counter[Tuple[float, float]] = Counter()
            eh_vals = [sl.enemy_half_pct for sl in sub_slices if sl.enemy_half_pct is not None]
            bs_vals = [sl.babysit_core_pct for sl in sub_slices if sl.babysit_core_pct is not None]

            if my_alive_ticks:
                for t_val, gx, gy in my_alive_ticks:
                    if w_start <= t_val < e_sec:
                        bx = round(gx / 3.0) * 3.0
                        by = round(gy / 3.0) * 3.0
                        heat_bins[(bx, by)] += 1
                        if t_val >= max(0, s_sec):
                            _, z_cn, _, _ = classify_map_zone(gx, gy, me.is_radiant)
                            zone_counts[z_cn] += 1
            elif s_sec < 600 and fb.laning and fb.laning.zone_dwell_pct:
                for zk, zv in list(fb.laning.zone_dwell_pct.items())[:3]:
                    zone_counts[zk] = int(zv * 10)

            if heat_bins:
                chapter_heatmap = [
                    {"x": round(bx, 1), "y": round(by, 1), "weight": cnt}
                    for (bx, by), cnt in heat_bins.most_common(48)
                ]
            elif idx in (1, 2) and fb.laning and fb.laning.heatmap_cells:
                chapter_heatmap = list(fb.laning.heatmap_cells[:36])
            else:
                chapter_heatmap = []

            tot_z = max(1, sum(zone_counts.values()))
            top_zones = [f"{zn} ({round(cnt / tot_z * 100)}%)" for zn, cnt in zone_counts.most_common(3)]

            # K / D / A & Teamfights in window
            kills_in = sum(1 for k in me.kills_log if w_start <= int(k.get("time", -999)) < e_sec)
            deaths_in_objs = [d for d in fb.deaths_list if w_start <= d.time_sec < e_sec]
            deaths_in = len(deaths_in_objs)
            tfs_in = [tf for tf in fb.teamfights if w_start <= tf.start_sec < e_sec]
            tfs_att = [tf for tf in tfs_in if tf.player_participated]
            assists_est = sum(max(0, tf.enemy_deaths - 1) for tf in tfs_att) if tfs_att else 0

            def _arr_delta(arr: List[int]) -> int:
                if not arr:
                    return 0
                i0 = min(len(arr) - 1, s_min)
                i1 = min(len(arr) - 1, max(i0, e_sec // 60))
                return max(0, int(arr[i1]) - int(arr[i0]))

            lh_g = _arr_delta(me.lh_t)
            gold_g = _arr_delta(me.gold_t)
            xp_g = _arr_delta(me.xp_t)

            idle_m = sum(1 for sl in sub_slices if sl.activity == "IDLE_WANDER")
            farm_m = sum(1 for sl in sub_slices if sl.activity == "FARM_WAVE")
            fight_m = sum(1 for sl in sub_slices if sl.activity == "FIGHT")

            wards_in = [w for w in fb.wards if (s_sec if idx > 1 else -80) <= w.placed_sec < e_sec]
            obs_in = [w for w in wards_in if w.ward_type == "observer"]
            sen_in = [w for w in wards_in if w.ward_type == "sentry"]

            smokes_ev = [
                ev for ev in my_combat_evs
                if s_sec <= int(ev.get("time_sec", -999)) < e_sec
                and ev.get("kind") == "item"
                and "smoke_of_deceit" in str(ev.get("item", ""))
            ]
            if not smokes_ev:
                smokes_cnt = sum(1 for st in fb.smoke_purchase_secs if s_sec <= st < e_sec)
            else:
                smokes_cnt = len(smokes_ev)

            tps_ev = [
                ev for ev in my_combat_evs
                if s_sec <= int(ev.get("time_sec", -999)) < e_sec
                and ev.get("kind") == "item"
                and ("tpscroll" in str(ev.get("item", "")) or "travel_boots" in str(ev.get("item", "")))
            ]

            # Build concise chronological action trail (`MM:SS action`)
            trail: List[Tuple[int, str]] = []
            for w in obs_in:
                smoke_tag = "借雾" if w.placed_near_smoke else ""
                deward_tag = f"(仅活{w.lifespan_sec}s被反)" if w.was_dewarded_early else f"(存活{w.lifespan_sec or 360}s)"
                trail.append((w.placed_sec, f"{_fmt_mmss(w.placed_sec)} {smoke_tag}于【{w.zone_cn}】布下假眼{deward_tag}"))
            if idx == 1 and sen_in:
                w0 = sen_in[0]
                trail.append((w0.placed_sec, f"{_fmt_mmss(w0.placed_sec)} 于【{w0.zone_cn}】落真眼封/反野"))

            for lev in bundle.dem_lane_events:
                lt = int(lev.get("time_sec", -999))
                if s_sec <= lt < e_sec:
                    et = lev.get("event_type")
                    if et == "neutral_pull":
                        trail.append((lt, f"{_fmt_mmss(lt)} 触发野怪拉兵消线重置兵线"))
                    elif et == "wave_cut_or_drag" and lev.get("slot") == me.slot:
                        trail.append((lt, f"{_fmt_mmss(lt)} 绕敌方一塔后断兵/勾兵带线"))
                    elif et == "stack_pull_hit" and lev.get("slot") == me.slot:
                        trail.append((lt, f"{_fmt_mmss(lt)} 卡秒拉野/顺路囤野"))

            if fb.rotation:
                for rn in fb.rotation.river_runes_12m:
                    rt = int(rn["time_sec"])
                    if s_sec <= rt < e_sec:
                        trail.append((rt, f"{_fmt_mmss(rt)} 控下河道【{rn['rune_cn']}】"))
                for wt in fb.rotation.wisdom_runes_claimed_sec:
                    if s_sec <= wt < e_sec:
                        trail.append((wt, f"{_fmt_mmss(wt)} 亲自夺取【智慧神符】跳经验"))

            for ev in my_combat_evs:
                et = int(ev.get("time_sec", -999))
                if not (s_sec <= et < e_sec):
                    continue
                if ev.get("kind") == "item":
                    iname = str(ev.get("item", ""))
                    if "famango" in iname:
                        trail.append((et, f"{_fmt_mmss(et)} 吃下边路【疗伤莲花】回血回蓝"))
                    elif "smoke_of_deceit" in iname:
                        trail.append((et, f"{_fmt_mmss(et)} 主动开启【诡计之雾】组织进攻"))
                    elif "tpscroll" in iname:
                        z_tp = ""
                        if ev.get("x") is not None and ev.get("y") is not None:
                            _, z_tp, _, _ = classify_map_zone(float(ev["x"]), float(ev["y"]), me.is_radiant)
                        trail.append((et, f"{_fmt_mmss(et)} 交出 TP 传送（起点：{z_tp or '泉水/边路'}）"))

            for kt in fb.key_item_timings:
                it_t = int(kt["time_sec"])
                if s_sec <= it_t < e_sec:
                    trail.append((it_t, f"{_fmt_mmss(it_t)} 做出关键装【{kt['item_cn']}】"))

            for tf in tfs_in:
                status_s = (
                    "⚠️ 己方首死" if tf.player_died_first_on_team
                    else ("阵亡" if tf.player_died else ("参战存活" if tf.player_participated else "缺席"))
                )
                trail.append(
                    (
                        tf.start_sec,
                        f"{_fmt_mmss(tf.start_sec)} 爆发 {tf.our_participants}v{tf.enemy_participants} 团战（{status_s}，交换 {tf.our_deaths}:{tf.enemy_deaths}，经济 {tf.our_gold_swing:+d}）",
                    )
                )

            for d in deaths_in_objs:
                if not d.in_teamfight:
                    w_note = "·刚插排眼≤20s" if d.warding_within_20s_before else ""
                    iso_note = "·1800码孤立" if d.isolated_no_ally_1800 else ""
                    trail.append((d.time_sec, f"{_fmt_mmss(d.time_sec)} 团战外被【{d.killer_cn}】单抓阵亡{w_note}{iso_note}"))

            trail.sort(key=lambda x: x[0])
            # Deduplicate near-identical timestamps cleanly, capping at 9 rich chronological entries
            dedup_trail: List[str] = []
            for _, desc in trail:
                if desc not in dedup_trail:
                    dedup_trail.append(desc)

            objs: List[str] = []
            for obj in bundle.objectives:
                ot = int(obj.get("time") or 0)
                if s_sec <= ot < e_sec:
                    otype = str(obj.get("type") or "")
                    okey = str(obj.get("key") or "")
                    if otype == "building_kill":
                        objs.append(f"{_fmt_mmss(ot)} 摧毁{format_building_cn_fn(okey, me.is_radiant)}")
                    elif "ROSHAN_KILL" in otype:
                        objs.append(f"{_fmt_mmss(ot)} 击杀肉山")
                    elif "MINIBOSS" in otype:
                        objs.append(f"{_fmt_mmss(ot)} 击杀魔方")

            # Build per-chapter spatial map pins (`obs`, `sen`, `kill`, `assist`, `death`, `action`)
            chapter_map_events: List[Dict[str, Any]] = []

            for w in obs_in:
                life_s = f"{w.lifespan_sec}s" if w.lifespan_sec is not None else "高存活"
                status_s = (
                    f"仅活{life_s}被{w.destroyed_by_cn or '敌方'}反掉"
                    if w.was_dewarded_early
                    else f"存活{life_s}{'·借雾落眼' if w.placed_near_smoke else ''}"
                )
                chapter_map_events.append({
                    "kind": "obs",
                    "time_sec": w.placed_sec,
                    "x": round(float(w.x), 1),
                    "y": round(float(w.y), 1),
                    "dewarded": bool(w.was_dewarded_early),
                    "smoke_ward": bool(w.placed_near_smoke),
                    "label": f"假眼 {_fmt_mmss(w.placed_sec)} · {w.zone_cn} | {status_s}",
                })

            for w in sen_in:
                chapter_map_events.append({
                    "kind": "sen",
                    "time_sec": w.placed_sec,
                    "x": round(float(w.x), 1),
                    "y": round(float(w.y), 1),
                    "label": f"真眼 {_fmt_mmss(w.placed_sec)} · {w.zone_cn}",
                })

            for d in deaths_in_objs:
                dx, dy = d.x, d.y
                if (dx is None or dy is None) and my_alive_ticks:
                    near_d = _me_pos_near(d.time_sec, max_delta=10)
                    if near_d:
                        dx, dy = near_d
                if dx is not None and dy is not None:
                    d_tags = []
                    if d.first_allied_death_in_fight:
                        d_tags.append("团战己方首死")
                    if d.warding_within_20s_before:
                        d_tags.append("做眼≤20s被抓")
                    if d.isolated_no_ally_1800:
                        d_tags.append("1800码孤立")
                    tag_str = f" ({' · '.join(d_tags)})" if d_tags else ""
                    chapter_map_events.append({
                        "kind": "death",
                        "time_sec": d.time_sec,
                        "x": round(float(dx), 1),
                        "y": round(float(dy), 1),
                        "warn": bool(d.first_allied_death_in_fight or d.warding_within_20s_before),
                        "label": f"阵亡 {_fmt_mmss(d.time_sec)} · 被【{d.killer_cn}】击杀{tag_str}",
                    })

            # Kills & Assisted kills with map coordinates
            recorded_kill_keys: Set[Tuple[int, int]] = set()
            for ev in bundle.dem_combat_events:
                if ev.get("kind") != "kill":
                    continue
                et = int(ev.get("time_sec", -999))
                tslot = ev.get("target_slot")
                if not (w_start <= et < e_sec) or tslot not in enemy_slots:
                    continue
                tslot_i = int(tslot)
                if (et // 3, tslot_i) in recorded_kill_keys:
                    continue
                kx, ky = ev.get("x"), ev.get("y")
                if kx is None or ky is None:
                    en_pos_map = enemy_ticks_by_slot.get(tslot_i, {})
                    for dt_off in (0, -1, 1, -2, 2):
                        if (et + dt_off) in en_pos_map:
                            kx, ky = en_pos_map[et + dt_off]
                            break
                if kx is None or ky is None:
                    continue
                victim_cn = slot_to_cn.get(tslot_i, "敌方英雄")
                is_lh = (ev.get("attacker_slot") == me.slot) or any(
                    abs(int(kl.get("time", -999)) - et) <= 2 and kl.get("key") == ev.get("target")
                    for kl in me.kills_log
                )
                did_damage = any(et - 18 <= ot <= et + 1 for ot in my_offense_on_slot.get(tslot_i, []))
                me_xy = _me_pos_near(et, max_delta=5)
                near_kill = bool(me_xy and grid_distance(me_xy[0], me_xy[1], float(kx), float(ky)) <= 19.0)
                in_my_tf = any(tf.start_sec - 4 <= et <= tf.end_sec + 4 for tf in tfs_att)
                if is_lh or did_damage or near_kill or in_my_tf:
                    recorded_kill_keys.add((et // 3, tslot_i))
                    chapter_map_events.append({
                        "kind": "kill" if is_lh else "assist",
                        "time_sec": et,
                        "x": round(float(kx), 1),
                        "y": round(float(ky), 1),
                        "hero_cn": victim_cn,
                        "label": f"{'击杀' if is_lh else '参战助攻'} {_fmt_mmss(et)} · 击败【{victim_cn}】",
                    })

            # Fallback for me.kills_log if dem_combat_events had no kill events
            if not recorded_kill_keys and me.kills_log:
                for kl in me.kills_log:
                    kt = int(kl.get("time", -999))
                    if w_start <= kt < e_sec:
                        me_xy = _me_pos_near(kt, max_delta=12)
                        if me_xy:
                            v_cn = npc_to_cn.get(str(kl.get("key", "")), "敌方英雄")
                            chapter_map_events.append({
                                "kind": "kill",
                                "time_sec": kt,
                                "x": round(me_xy[0], 1),
                                "y": round(me_xy[1], 1),
                                "hero_cn": v_cn,
                                "label": f"击杀 {_fmt_mmss(kt)} · 击败【{v_cn}】",
                            })

            # Key Pos 4 Tactical Nodes (Smoke, Wisdom Rune, River Rune, Lotus, Twin Gate)
            lotus_added = 0
            gate_added = 0
            for ev in my_combat_evs:
                et = int(ev.get("time_sec", -999))
                if not (w_start <= et < e_sec):
                    continue
                ex, ey = ev.get("x"), ev.get("y")
                if ex is None or ey is None:
                    near_p = _me_pos_near(et, max_delta=6)
                    if near_p:
                        ex, ey = near_p
                if ex is None or ey is None:
                    continue
                if ev.get("kind") == "item":
                    iname = str(ev.get("item", ""))
                    if "smoke_of_deceit" in iname:
                        chapter_map_events.append({
                            "kind": "action",
                            "subkind": "smoke",
                            "short": "雾",
                            "time_sec": et,
                            "x": round(float(ex), 1),
                            "y": round(float(ey), 1),
                            "label": f"开雾 {_fmt_mmss(et)} · 开启【诡计之雾】组织推进",
                        })
                    elif "famango" in iname and lotus_added < 2:
                        lotus_added += 1
                        chapter_map_events.append({
                            "kind": "action",
                            "subkind": "lotus",
                            "short": "莲",
                            "time_sec": et,
                            "x": round(float(ex), 1),
                            "y": round(float(ey), 1),
                            "label": f"莲花 {_fmt_mmss(et)} · 使用【疗伤莲花】续航",
                        })
                elif ev.get("kind") == "ability":
                    ab_name = str(ev.get("ability", ""))
                    if "twin_gate_portal_warp" in ab_name and gate_added < 2:
                        gate_added += 1
                        chapter_map_events.append({
                            "kind": "action",
                            "subkind": "gate",
                            "short": "门",
                            "time_sec": et,
                            "x": round(float(ex), 1),
                            "y": round(float(ey), 1),
                            "label": f"游走 {_fmt_mmss(et)} · 【双生门】跨路机动",
                        })

            if fb.rotation:
                for wt in fb.rotation.wisdom_runes_claimed_sec:
                    if w_start <= wt < e_sec:
                        w_xy = _me_pos_near(wt, max_delta=10)
                        if not w_xy:
                            w_xy = (78.0, 146.0) if me.is_radiant else (176.0, 108.0)
                        chapter_map_events.append({
                            "kind": "action",
                            "subkind": "wisdom",
                            "short": "智",
                            "time_sec": wt,
                            "x": round(w_xy[0], 1),
                            "y": round(w_xy[1], 1),
                            "label": f"关键节点 {_fmt_mmss(wt)} · 夺取【智慧神符】",
                        })
                for rn in fb.rotation.river_runes_12m:
                    rt = int(rn["time_sec"])
                    if w_start <= rt < e_sec:
                        r_xy = _me_pos_near(rt, max_delta=8)
                        if r_xy:
                            chapter_map_events.append({
                                "kind": "action",
                                "subkind": "rune",
                                "short": "符",
                                "time_sec": rt,
                                "x": round(r_xy[0], 1),
                                "y": round(r_xy[1], 1),
                                "label": f"控符 {_fmt_mmss(rt)} · 夺取河道【{rn['rune_cn']}】",
                            })

            chapter_map_events.sort(key=lambda item: int(item.get("time_sec", 0)))

            chapters.append(
                TimelineChapter(
                    chapter_index=idx,
                    phase_key=pkey,
                    label=label,
                    start_sec=s_sec,
                    end_sec=e_sec,
                    macro_state=m_state,
                    gold_adv_start=adv_s,
                    gold_adv_end=adv_e,
                    primary_zones_cn=top_zones,
                    enemy_half_pct=round(sum(eh_vals) / len(eh_vals), 1) if eh_vals else None,
                    babysit_core_pct=round(sum(bs_vals) / len(bs_vals), 1) if bs_vals else None,
                    kills=kills_in,
                    deaths=deaths_in,
                    assists=assists_est,
                    teamfights_in_window=len(tfs_in),
                    teamfights_attended=len(tfs_att),
                    lh_gained=lh_g,
                    gold_gained=gold_g,
                    xp_gained=xp_g,
                    idle_minutes=idle_m,
                    farm_minutes=farm_m,
                    fight_minutes=fight_m,
                    obs_placed=len(obs_in),
                    sen_placed=len(sen_in),
                    smokes_used=smokes_cnt,
                    tps_used=len(tps_ev),
                    key_actions_chronological=dedup_trail[:10],
                    objectives_summary=objs[:5],
                    heatmap_cells=chapter_heatmap,
                    map_events=chapter_map_events,
                )
            )
        return chapters

    def build_micro_windows(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        enemies: List[RawPlayerRecord],
        fb: MatchFeatureBundle,
        get_adv_at_sec: Callable[[int], int],
    ) -> List[MicroSequenceWindow]:
        npc_to_cn = {p.hero_npc: get_hero_cn(p.hero_id) for p in bundle.players if p.hero_npc}
        slot_to_cn = {p.slot: get_hero_cn(p.hero_id) for p in bundle.players}
        ally_slots = {p.slot for p in teammates}
        enemy_slots = {p.slot for p in enemies}

        windows: List[MicroSequenceWindow] = []

        # 1. Early Laning Key Skirmish Windows (00:00 .. 10:00)
        lane_anchors: List[Tuple[int, str]] = []
        for d in fb.deaths_list:
            if 0 <= d.time_sec <= 600:
                lane_anchors.append((d.time_sec, f"对线期阵亡复盘（{_fmt_mmss(d.time_sec)} 被{d.killer_cn}击杀）"))
        for kl in me.kills_log:
            kt = int(kl.get("time", -999))
            victim_cn = npc_to_cn.get(str(kl.get("key", "")), "敌方英雄")
            if 0 <= kt <= 600:
                lane_anchors.append((kt, f"对线期击杀回合（{_fmt_mmss(kt)} 击杀{victim_cn}）"))
        # Also check dem_combat_events kills in our lane where we assisted before 10m
        if len(lane_anchors) < 2 and bundle.dem_combat_events:
            for ev in bundle.dem_combat_events:
                if ev.get("kind") == "kill" and 0 <= int(ev.get("time_sec", -1)) <= 600:
                    tslot = ev.get("target_slot")
                    if tslot in enemy_slots:
                        et = int(ev["time_sec"])
                        # Check if we were within 16 cells (~2000 units)
                        snaps = bundle.tick_positions.get(str(et)) or []
                        me_s = next((s for s in snaps if s.get("slot") == me.slot), None)
                        en_s = next((s for s in snaps if s.get("slot") == tslot), None)
                        if me_s and en_s and grid_distance(float(me_s["x"]), float(me_s["y"]), float(en_s["x"]), float(en_s["y"])) <= 16.0:
                            lane_anchors.append((et, f"对线期协同击杀回合（{_fmt_mmss(et)} 参与击杀{slot_to_cn.get(tslot, '敌方')}）"))

        lane_anchors.sort(key=lambda x: x[0])
        merged_lane: List[Tuple[int, int, str]] = []
        for at, albl in lane_anchors:
            ws, we = max(0, at - 15), min(620, at + 8)
            if merged_lane and ws <= merged_lane[-1][1] + 6:
                prev_s, prev_e, prev_lbl = merged_lane[-1]
                merged_lane[-1] = (prev_s, max(prev_e, we), prev_lbl)
            else:
                merged_lane.append((ws, we, albl))

        for ws, we, albl in merged_lane[:2]:
            adv_b = get_adv_at_sec(ws)
            mw = self._reconstruct_single_window(
                bundle=bundle,
                me=me,
                teammates=teammates,
                enemies=enemies,
                fb=fb,
                npc_to_cn=npc_to_cn,
                slot_to_cn=slot_to_cn,
                ally_slots=ally_slots,
                enemy_slots=enemy_slots,
                window_type="LANING_EXCHANGE",
                title=albl,
                start_sec=ws,
                end_sec=we,
                macro_state=MacroState.EVEN,
                gold_adv_before=adv_b,
                gold_swing=0,
                outcome_label="对线换血/击杀博弈",
                tf_obj=None,
            )
            windows.append(mw)

        # 2. Top 3 Decisive Teamfights across the Match
        selected_tfs = self._select_top_teamfights(fb.teamfights, max_k=3)
        for tf in selected_tfs:
            out_lbl = (
                f"{'打赢团战' if tf.won_fight else '团战失利'} "
                f"({tf.our_participants}v{tf.enemy_participants} · 阵亡比 我{tf.our_deaths}:敌{tf.enemy_deaths} · 经济 {tf.our_gold_swing:+d})"
            )
            mw = self._reconstruct_single_window(
                bundle=bundle,
                me=me,
                teammates=teammates,
                enemies=enemies,
                fb=fb,
                npc_to_cn=npc_to_cn,
                slot_to_cn=slot_to_cn,
                ally_slots=ally_slots,
                enemy_slots=enemy_slots,
                window_type="KEY_TEAMFIGHT",
                title=f"关键大团战 #{tf.index}（{_fmt_mmss(tf.start_sec)}–{_fmt_mmss(tf.end_sec)}）",
                start_sec=max(0, tf.start_sec - 4),
                end_sec=tf.end_sec + 3,
                macro_state=tf.macro_state,
                gold_adv_before=tf.our_gold_adv_before,
                gold_swing=tf.our_gold_swing,
                outcome_label=out_lbl,
                tf_obj=tf,
            )
            windows.append(mw)

        return windows

    def _select_top_teamfights(self, tfs: List[TeamfightEpisode], max_k: int = 3) -> List[TeamfightEpisode]:
        if len(tfs) <= max_k:
            return list(tfs)
        chosen: List[TeamfightEpisode] = []
        used_idx: Set[int] = set()

        # 1) Biggest absolute gold swing fight (the match-defining turning point!)
        by_swing = sorted(tfs, key=lambda t: abs(t.our_gold_swing), reverse=True)
        if by_swing:
            chosen.append(by_swing[0])
            used_idx.add(by_swing[0].index)

        # 2) First major midgame fight (8m..23m) where player participated (or died first)
        mid_tfs = [t for t in tfs if t.index not in used_idx and 480 <= t.start_sec <= 1400 and t.player_participated]
        mid_tfs.sort(key=lambda t: (1 if t.player_died_first_on_team else 0, abs(t.our_gold_swing)), reverse=True)
        if mid_tfs:
            chosen.append(mid_tfs[0])
            used_idx.add(mid_tfs[0].index)

        # 3) Late-game decisive fight or another high-swing fight
        rem = [t for t in tfs if t.index not in used_idx]
        rem.sort(key=lambda t: (1 if t.start_sec >= 1400 else 0, abs(t.our_gold_swing)), reverse=True)
        for r in rem:
            if len(chosen) >= max_k:
                break
            chosen.append(r)
            used_idx.add(r.index)

        chosen.sort(key=lambda t: t.start_sec)
        return chosen

    def _reconstruct_single_window(
        self,
        bundle: RawMatchBundle,
        me: RawPlayerRecord,
        teammates: List[RawPlayerRecord],
        enemies: List[RawPlayerRecord],
        fb: MatchFeatureBundle,
        npc_to_cn: Dict[str, str],
        slot_to_cn: Dict[int, str],
        ally_slots: Set[int],
        enemy_slots: Set[int],
        window_type: str,
        title: str,
        start_sec: int,
        end_sec: int,
        macro_state: str,
        gold_adv_before: int,
        gold_swing: int,
        outcome_label: str,
        tf_obj: Optional[TeamfightEpisode],
    ) -> MicroSequenceWindow:
        # 1. Pre-engagement snapshot (`start_sec + 1` or `tf.start_sec - 3`)
        probe_sec = (tf_obj.start_sec - 3) if tf_obj else (start_sec + 2)
        pre_zone = ""
        pre_vitals = ""
        dist_ally: Optional[int] = None
        dist_enemy: Optional[int] = None
        ahead_of_front = False

        if bundle.tick_positions:
            snaps = None
            for offset in (0, -1, 1, -2, 2):
                snaps = bundle.tick_positions.get(str(max(0, probe_sec + offset)))
                if snaps:
                    break
            if snaps:
                me_s = next((s for s in snaps if s.get("slot") == me.slot), None)
                if me_s:
                    mx, my = float(me_s["x"]), float(me_s["y"])
                    _, pre_zone, _, _ = classify_map_zone(mx, my, me.is_radiant)
                    hp, mhp = int(me_s.get("hp", 0)), max(1, int(me_s.get("max_hp", 1)))
                    mp, mmp = int(me_s.get("mana", 0)), max(1, int(me_s.get("max_mana", 1)))
                    pre_vitals = f"HP {hp}/{mhp} ({round(hp/mhp*100)}%) · MP {mp}/{mmp}"

                    ally_snaps = [s for s in snaps if s.get("slot") in ally_slots and s.get("slot") != me.slot and s.get("alive", True)]
                    enemy_snaps = [s for s in snaps if s.get("slot") in enemy_slots and s.get("alive", True)]

                    if ally_snaps:
                        min_a = min(grid_distance(mx, my, float(a["x"]), float(a["y"])) for a in ally_snaps)
                        dist_ally = int(round(min_a * 128))
                    if enemy_snaps:
                        my_min_e = min(grid_distance(mx, my, float(e["x"]), float(e["y"])) for e in enemy_snaps)
                        dist_enemy = int(round(my_min_e * 128))
                        # Frontline check: were we closer to the enemy pack than ALL nearby allied heroes (within 2200 units)?
                        nearby_allies = [
                            a for a in ally_snaps
                            if grid_distance(mx, my, float(a["x"]), float(a["y"])) <= 17.5
                        ]
                        if nearby_allies and my_min_e <= 12.0:
                            ally_min_dists = [
                                min(grid_distance(float(a["x"]), float(a["y"]), float(e["x"]), float(e["y"])) for e in enemy_snaps)
                                for a in nearby_allies
                            ]
                            if my_min_e + 1.2 < min(ally_min_dists):
                                ahead_of_front = True

        # 2. Parse second-by-second combat events in [start_sec, end_sec] (including ALL 10 heroes' key abilities & tactical items)
        timed_steps: List[Tuple[int, MicroActionStep]] = []
        my_spells_cn: List[str] = []
        my_items_cn: List[str] = []
        my_items_keys_used: Set[str] = set()
        cast_illusion_cnt = 0
        bad_frontline_casts: List[str] = []
        dmg_dealt = tf_obj.player_damage if tf_obj else 0
        dmg_taken = 0
        player_died = tf_obj.player_died if tf_obj else False
        died_first = tf_obj.player_died_first_on_team if tf_obj else False
        first_my_cast_sec: Optional[int] = None

        ally_acts_by_hero: Dict[str, List[str]] = {}
        enemy_acts_by_hero: Dict[str, List[str]] = {}
        ally_inits_recent: List[Tuple[float, str, str]] = []  # (t_exact, ally_cn, ab_cn)
        ally_followups: List[str] = []
        enemy_saves_bkbs: List[str] = []
        dedup_other_step: Set[Tuple[int, str, int]] = set()

        enemy_immune_until: Dict[str, Tuple[int, str]] = {}

        if bundle.dem_combat_events:
            dmg_dealt_calc = 0
            window_evs = [
                ev for ev in bundle.dem_combat_events
                if start_sec <= int(ev.get("time_sec", -999)) <= end_sec
            ]
            for ev in window_evs:
                t = int(ev.get("time_sec", 0))
                t_ms = int(ev["time_ms"]) if ev.get("time_ms") is not None else (t * 1000)
                t_exact = t_ms / 1000.0
                kind = ev.get("kind")
                if kind == "attack":
                    continue
                src_slot = ev.get("slot")
                dst_slot = ev.get("target_slot")
                atk = str(ev.get("attacker", ""))
                tgt = str(ev.get("target", ""))
                atk_cn = _unit_name_cn(atk, npc_to_cn)
                tgt_cn = _unit_name_cn(tgt, npc_to_cn)
                is_me_actor = (src_slot == me.slot or atk == me.hero_npc)
                is_me_target = (dst_slot == me.slot or tgt == me.hero_npc)

                vit_s = ""
                if is_me_actor and ev.get("hp") is not None and ev.get("max_hp"):
                    vit_s = f"HP {ev['hp']}/{ev['max_hp']} · MP {ev.get('mana', 0)}"

                # Track enemy immunity / repel / cold embrace / aeon disk windows (~6s)
                if kind == "modifier_add" and src_slot in enemy_slots:
                    mod_name = str(ev.get("modifier", "")).lower()
                    for im_kw in IMMUNE_OR_BAD_TARGET_MODS:
                        if im_kw in mod_name:
                            im_cn = get_ability_cn(mod_name)
                            enemy_immune_until[tgt] = (t + 6, im_cn)
                            rec_s = f"{_fmt_mmss(t)} 敌方【{tgt_cn or slot_to_cn.get(int(src_slot), '敌方')}】开启/获得【{im_cn}】保护"
                            if rec_s not in enemy_saves_bkbs:
                                enemy_saves_bkbs.append(rec_s)
                            break

                if kind == "ability":
                    ab_key = str(ev.get("ability", ""))
                    if ab_key in NOISY_OR_TOGGLE_SPELLS:
                        continue
                    ab_cn = get_ability_cn(ab_key)
                    if is_me_actor:
                        if first_my_cast_sec is None:
                            first_my_cast_sec = t
                        my_spells_cn.append(ab_cn)
                        is_ill = bool(ev.get("target_illusion"))
                        warn = False
                        extra_note = ""
                        if is_ill and tgt_cn:
                            cast_illusion_cnt += 1
                            warn = True
                            extra_note = " ⚠️ 砸在幻象上!"
                        elif tgt in enemy_immune_until and enemy_immune_until[tgt][0] >= t:
                            warn = True
                            im_lbl = enemy_immune_until[tgt][1]
                            bad_frontline_casts.append(f"{_fmt_mmss(t)} 将【{ab_cn}】交给处于({im_lbl})保护下的【{tgt_cn}】")
                            extra_note = f" ⚠️ 目标正处于{im_lbl}状态!"

                        # Check if we followed up an ally's initiation within 2.5s!
                        for init_t, init_ally, init_ab in reversed(ally_inits_recent):
                            if 0.0 <= (t_exact - init_t) <= 2.5 and not warn:
                                fu_txt = f"{_fmt_mmss(t)} 队友【{init_ally}】先手【{init_ab}】后，你在 {t_exact - init_t:.1f}s 内迅速衔接【{ab_cn}】"
                                if len(ally_followups) < 2 and not any(init_ally in x for x in ally_followups):
                                    ally_followups.append(fu_txt)
                                break

                        desc = f"释放【{ab_cn}】" + (f" → 目标【{tgt_cn}】{extra_note}" if tgt_cn else "")
                        timed_steps.append((t_ms, MicroActionStep(t, True, fb.hero_cn, "施法", desc, vit_s, is_warning=warn, is_highlight=not warn, actor_team="self", involves_me=True)))

                    elif src_slot in ally_slots and atk_cn:
                        ally_acts_by_hero.setdefault(atk_cn, []).append(ab_cn)
                        if any(kw in ab_key for kw in ALLY_INITIATION_KEYWORDS):
                            ally_inits_recent.append((t_exact, atk_cn, ab_cn))
                        is_high = (ab_key in MAJOR_ALLY_ULTS) or any(kw in ab_key for kw in HIGH_IMPACT_ABILITY_KEYWORDS) or (window_type == "LANING_EXCHANGE") or is_me_target
                        dkey = (int(src_slot), ab_key, t // 3)
                        if is_high and dkey not in dedup_other_step:
                            dedup_other_step.add(dkey)
                            tgt_s = f" → 目标【{'你' if is_me_target else tgt_cn}】" if (tgt_cn and tgt != atk) else ""
                            badge = "友军大招" if ab_key in MAJOR_ALLY_ULTS else "友军技能"
                            timed_steps.append((
                                t_ms,
                                MicroActionStep(
                                    t, False, atk_cn, badge, f"释放【{ab_cn}】{tgt_s}", "",
                                    is_warning=False, is_highlight=(ab_key in MAJOR_ALLY_ULTS or is_me_target),
                                    actor_team="ally", involves_me=bool(is_me_target or ab_key in MAJOR_ALLY_ULTS),
                                ),
                            ))

                    elif src_slot in enemy_slots and atk_cn:
                        enemy_acts_by_hero.setdefault(atk_cn, []).append(ab_cn)
                        if any(kw in ab_key for kw in ("guardian_angel", "martyr", "false_promise", "cold_embrace", "borrowed_time", "aphotic_shield")):
                            rec_s = f"{_fmt_mmss(t)} 敌方【{atk_cn}】交出救人/减伤技能【{ab_cn}】" + (f"保住【{tgt_cn}】" if tgt_cn else "")
                            if rec_s not in enemy_saves_bkbs:
                                enemy_saves_bkbs.append(rec_s)
                        is_high = is_me_target or (ab_key in MAJOR_ALLY_ULTS) or any(kw in ab_key for kw in HIGH_IMPACT_ABILITY_KEYWORDS) or (window_type == "LANING_EXCHANGE")
                        dkey = (int(src_slot), ab_key, t // 3)
                        if is_high and dkey not in dedup_other_step:
                            dedup_other_step.add(dkey)
                            if is_me_target:
                                timed_steps.append((
                                    t_ms,
                                    MicroActionStep(
                                        t, False, atk_cn, "敌方指向", f"对你施放【{ab_cn}】", "",
                                        is_warning=True, is_highlight=False, actor_team="enemy", involves_me=True,
                                    ),
                                ))
                            else:
                                tgt_s = f" → 目标【{tgt_cn}】" if (tgt_cn and tgt != atk) else ""
                                timed_steps.append((
                                    t_ms,
                                    MicroActionStep(
                                        t, False, atk_cn, "敌方技能", f"释放【{ab_cn}】{tgt_s}", "",
                                        is_warning=(ab_key in MAJOR_ALLY_ULTS), is_highlight=False,
                                        actor_team="enemy", involves_me=bool(ab_key in MAJOR_ALLY_ULTS),
                                    ),
                                ))

                elif kind == "item":
                    it_raw = str(ev.get("item", "")).replace("item_", "")
                    if is_me_actor:
                        if it_raw in ("ward_observer", "ward_sentry", "ward_dispenser"):
                            it_cn = "侦查/岗哨守卫"
                        else:
                            it_cn = get_item_cn(it_raw)
                        my_items_cn.append(it_cn)
                        my_items_keys_used.add(it_raw)
                        tgt_part = f" → 作用于【{tgt_cn}】" if (tgt_cn and tgt != me.hero_npc) else ("（自救/自身）" if tgt == me.hero_npc else "")
                        timed_steps.append((
                            t_ms,
                            MicroActionStep(
                                t, True, fb.hero_cn, "物品", f"按下物品【{it_cn}】{tgt_part}", vit_s,
                                is_warning=False,
                                is_highlight=(it_raw in SAVE_AND_WAND_ITEMS or "blood_grenade" in it_raw or "famango" in it_raw),
                                actor_team="self", involves_me=True,
                            ),
                        ))
                    elif src_slot in ally_slots and atk_cn and it_raw in KEY_TACTICAL_ITEMS:
                        it_cn = get_item_cn(it_raw)
                        ally_acts_by_hero.setdefault(atk_cn, []).append(it_cn.split("(")[0])
                        dkey = (int(src_slot), it_raw, t // 3)
                        if dkey not in dedup_other_step:
                            dedup_other_step.add(dkey)
                            tgt_s = f" → 作用于【{'你' if is_me_target else tgt_cn}】" if (tgt_cn and tgt != atk) else ""
                            timed_steps.append((
                                t_ms,
                                MicroActionStep(
                                    t, False, atk_cn, "友军道具", f"开启关键道具【{it_cn}】{tgt_s}", "",
                                    is_warning=False, is_highlight=is_me_target,
                                    actor_team="ally", involves_me=bool(is_me_target or it_raw in ("black_king_bar", "smoke_of_deceit")),
                                ),
                            ))
                    elif src_slot in enemy_slots and atk_cn and it_raw in KEY_TACTICAL_ITEMS:
                        it_cn = get_item_cn(it_raw)
                        enemy_acts_by_hero.setdefault(atk_cn, []).append(it_cn.split("(")[0])
                        if it_raw in ("black_king_bar", "glimmer_cape", "force_staff", "hurricane_pike", "ghost", "cyclone", "wind_waker", "lotus_orb", "aeon_disk", "satanic"):
                            rec_s = f"{_fmt_mmss(t)} 敌方【{atk_cn}】按出关键道具【{it_cn}】"
                            if rec_s not in enemy_saves_bkbs:
                                enemy_saves_bkbs.append(rec_s)
                        dkey = (int(src_slot), it_raw, t // 3)
                        if dkey not in dedup_other_step:
                            dedup_other_step.add(dkey)
                            tgt_s = f" → 目标【{'你' if is_me_target else tgt_cn}】" if (tgt_cn and tgt != atk) else ""
                            timed_steps.append((
                                t_ms,
                                MicroActionStep(
                                    t, False, atk_cn, "敌方道具", f"使用关键道具【{it_cn}】{tgt_s}", "",
                                    is_warning=(is_me_target or it_raw == "black_king_bar"), is_highlight=False,
                                    actor_team="enemy", involves_me=bool(is_me_target or it_raw in ("black_king_bar", "blink")),
                                ),
                            ))

                elif kind == "modifier_add" and is_me_target and ev.get("attacker_slot") in enemy_slots:
                    mod_raw = str(ev.get("modifier", ""))
                    if any(k in mod_raw.lower() for k in ("stun", "root", "silence", "hex", "burrowstrike", "telekinesis", "winters_curse", "shackle", "dismember")):
                        timed_steps.append((
                            t_ms,
                            MicroActionStep(
                                t, False, atk_cn or "敌方", "受控",
                                f"控制/沉默命中了你（{get_ability_cn(mod_raw)}）",
                                vit_s, is_warning=True, actor_team="enemy", involves_me=True,
                            ),
                        ))

                elif kind == "smoke_break" and is_me_target:
                    timed_steps.append((t_ms, MicroActionStep(t, True, fb.hero_cn, "破雾", "你身上的诡计之雾在此刻破雾显形！", vit_s, is_warning=True, actor_team="self", involves_me=True)))

                elif kind == "damage":
                    val = int(ev.get("value", 0))
                    inf_cn = get_ability_cn(str(ev.get("inflictor", "attack")))
                    if is_me_actor and dst_slot in enemy_slots:
                        dmg_dealt_calc += val
                        if val >= 140 or window_type == "LANING_EXCHANGE":
                            timed_steps.append((
                                t_ms,
                                MicroActionStep(
                                    t, True, fb.hero_cn, "输出", f"对【{tgt_cn}】打出 {val} 点伤害（{inf_cn}）", "",
                                    actor_team="self", involves_me=True,
                                ),
                            ))
                    elif is_me_target and src_slot in enemy_slots:
                        dmg_taken += val
                        if val >= 150 or (window_type == "LANING_EXCHANGE" and val >= 75):
                            timed_steps.append((
                                t_ms,
                                MicroActionStep(
                                    t, False, atk_cn, "承伤", f"对你造成 {val} 点爆发伤害（{inf_cn}）", "",
                                    is_warning=(val >= 240), actor_team="enemy", involves_me=True,
                                ),
                            ))

                elif kind == "kill":
                    if is_me_target:
                        player_died = True
                        timed_steps.append((
                            t_ms,
                            MicroActionStep(
                                t, False, atk_cn or "敌方", "阵亡", "将你击杀阵亡！", "",
                                is_warning=True, actor_team="enemy", involves_me=True,
                            ),
                        ))
                    elif dst_slot in enemy_slots:
                        timed_steps.append((
                            t_ms,
                            MicroActionStep(
                                t, is_me_actor, atk_cn or "己方", "击杀", f"集火击杀敌方【{tgt_cn}】！", "",
                                is_highlight=True, actor_team=("self" if is_me_actor else "ally"), involves_me=True,
                            ),
                        ))
                    elif dst_slot in ally_slots:
                        timed_steps.append((
                            t_ms,
                            MicroActionStep(
                                t, False, atk_cn or "敌方", "友军阵亡", f"击杀了队友【{tgt_cn}】", "",
                                actor_team="enemy", involves_me=True,
                            ),
                        ))

            if dmg_dealt_calc > 0 and dmg_dealt == 0:
                dmg_dealt = dmg_dealt_calc
        else:
            # L2 fallback summary steps when `.dem` combat log is unavailable
            if tf_obj:
                for sk, sv in tf_obj.player_spells_cast.items():
                    ab_cn = get_ability_cn(sk)
                    my_spells_cn.extend([ab_cn] * int(sv))
                for ik, iv in tf_obj.player_items_used.items():
                    my_items_cn.extend([get_item_cn(ik)] * int(iv))
                    my_items_keys_used.add(ik)
                timed_steps.append((
                    tf_obj.start_sec * 1000,
                    MicroActionStep(
                        tf_obj.start_sec,
                        True,
                        fb.hero_cn,
                        "L2汇总",
                        f"本波团战共释放技能 {len(my_spells_cn)} 次（{'、'.join(dict.fromkeys(my_spells_cn)) or '无'}），"
                        f"使用物品（{'、'.join(dict.fromkeys(my_items_cn)) or '无'}），打出 {tf_obj.player_damage} 伤害。",
                        "",
                    ),
                ))

        # 3. Post-first-rotation kiting check (`first_my_cast_sec` -> `+4s`)
        kited: Optional[bool] = None
        kite_delta: Optional[int] = None
        if first_my_cast_sec is not None and bundle.tick_positions:
            s0 = bundle.tick_positions.get(str(first_my_cast_sec))
            s1 = bundle.tick_positions.get(str(first_my_cast_sec + 4))
            if s0 and s1:
                m0 = next((x for x in s0 if x.get("slot") == me.slot), None)
                m1 = next((x for x in s1 if x.get("slot") == me.slot and x.get("alive", True)), None)
                e0 = [x for x in s0 if x.get("slot") in enemy_slots and x.get("alive", True)]
                e1 = [x for x in s1 if x.get("slot") in enemy_slots and x.get("alive", True)]
                if m0 and m1 and e0 and e1:
                    # Ignore kiting delta if player TP-teleported across map (>18 cells in 4s)
                    moved_cells = grid_distance(float(m0["x"]), float(m0["y"]), float(m1["x"]), float(m1["y"]))
                    if moved_cells <= 18.0:
                        d0 = min(grid_distance(float(m0["x"]), float(m0["y"]), float(e["x"]), float(e["y"])) for e in e0) * 128.0
                        d1 = min(grid_distance(float(m1["x"]), float(m1["y"]), float(e["x"]), float(e["y"])) for e in e1) * 128.0
                        kite_delta = int(round(d1 - d0))
                        if kite_delta >= 130 or d1 >= 780:
                            kited = True
                        elif kite_delta <= -80 or d1 < 460:
                            kited = False

        # 4. Check owned save items & Magic Wand unused when dying!
        unused_saves: List[str] = []
        if player_died:
            owned_up_to_now = {
                str(pl.get("key", ""))
                for pl in me.purchase_log
                if int(pl.get("time", 99999)) <= end_sec - 12
            }
            # Exclude upgraded components if upgraded item is also owned
            if "magic_wand" in owned_up_to_now:
                owned_up_to_now.discard("magic_stick")
            if "essence_distiller" in owned_up_to_now or "spirit_vessel" in owned_up_to_now:
                owned_up_to_now.discard("urn_of_shadows")
            if "hurricane_pike" in owned_up_to_now:
                owned_up_to_now.discard("force_staff")

            for skey in sorted(owned_up_to_now & SAVE_AND_WAND_ITEMS):
                if skey not in my_items_keys_used:
                    unused_saves.append(get_item_cn(skey))

        # Sort chronologically by millisecond timestamp and bound to 42 rich entries
        timed_steps.sort(key=lambda pair: pair[0])
        steps = [pair[1] for pair in timed_steps]
        if len(steps) > 42:
            prioritized = [
                s for s in steps
                if s.actor_is_self or s.involves_me or s.is_warning or s.is_highlight or "道具" in s.badge or "大招" in s.badge or s.badge in ("击杀", "阵亡", "友军阵亡")
            ]
            steps = prioritized[:42]

        ally_summary_list = [
            f"{hcn}[{'·'.join(list(dict.fromkeys(acts))[:4])}]"
            for hcn, acts in ally_acts_by_hero.items() if acts
        ]
        enemy_summary_list = [
            f"{hcn}[{'·'.join(list(dict.fromkeys(acts))[:4])}]"
            for hcn, acts in enemy_acts_by_hero.items() if acts
        ]

        replay_payload = self._build_window_replay_payload(
            bundle=bundle,
            fb=fb,
            me=me,
            ally_slots=ally_slots,
            enemy_slots=enemy_slots,
            slot_to_cn=slot_to_cn,
            npc_to_cn=npc_to_cn,
            window_type=window_type,
            start_sec=start_sec,
            end_sec=end_sec,
        )

        return MicroSequenceWindow(
            window_type=window_type,
            title=title,
            start_sec=start_sec,
            end_sec=end_sec,
            macro_state=macro_state,
            gold_adv_before=gold_adv_before,
            gold_swing=gold_swing,
            outcome_label=outcome_label,
            pre_zone_cn=pre_zone,
            pre_vitals=pre_vitals,
            dist_to_ally_core_units=dist_ally,
            dist_to_nearest_enemy_units=dist_enemy,
            stood_ahead_of_frontline=ahead_of_front,
            kited_after_first_rotation=kited,
            kite_delta_units=kite_delta,
            my_spells_cast_cn=my_spells_cn,
            my_items_used_cn=my_items_cn,
            unused_available_saves_cn=unused_saves[:4],
            cast_on_illusion_count=cast_illusion_cnt,
            cast_on_immune_or_bad_frontline=bad_frontline_casts[:3],
            player_died=player_died,
            died_first=died_first,
            damage_dealt=dmg_dealt,
            damage_taken=dmg_taken,
            ally_key_actions_summary=ally_summary_list[:4],
            enemy_key_actions_summary=enemy_summary_list[:5],
            ally_initiations_followed_up=ally_followups[:2],
            enemy_saves_or_bkbs_triggered=enemy_saves_bkbs[:4],
            steps=steps,
            replay_payload=replay_payload,
        )

    def _build_window_replay_payload(
        self,
        bundle: RawMatchBundle,
        fb: MatchFeatureBundle,
        me: RawPlayerRecord,
        ally_slots: Set[int],
        enemy_slots: Set[int],
        slot_to_cn: Dict[int, str],
        npc_to_cn: Dict[str, str],
        window_type: str,
        start_sec: int,
        end_sec: int,
    ) -> Optional[Dict[str, Any]]:
        """Build 4Hz monotonic 2D tactical replay payload (frames, towers, green/red attacks, 10-hero spells/items, overscan bbox)."""
        if not bundle.tick_positions:
            return None

        frame_by_q: Dict[int, List[List[Any]]] = {}
        for t_sec in range(start_sec, end_sec + 1):
            snaps = bundle.tick_positions.get(str(t_sec))
            if not snaps:
                continue
            units: List[List[Any]] = []
            for sn in snaps:
                sl = sn.get("slot")
                if sl is None or sn.get("x") is None or sn.get("y") is None:
                    continue
                alive_b = 1 if sn.get("alive", True) else 0
                hp_v = int(sn.get("hp", 0))
                mhp_v = max(1, int(sn.get("max_hp", 1)))
                hp_pct = max(1, min(100, int(round(hp_v * 100.0 / mhp_v)))) if alive_b else 0
                units.append([int(sl), round(float(sn["x"]), 2), round(float(sn["y"]), 2), hp_pct, alive_b])
            if units:
                frame_by_q[t_sec * 4] = units

        if bundle.combat_sub_ticks:
            sub_scale = float(bundle.combat_sub_tick_scale or 100.0)
            q_min, q_max = start_sec * 4, end_sec * 4
            for q_idx in range(q_min, q_max + 1):
                if q_idx in frame_by_q:
                    continue
                sub = bundle.combat_sub_ticks.get(str(q_idx))
                if not sub:
                    continue
                units_sub = [
                    [int(row[0]), round(float(row[1]) / sub_scale, 2), round(float(row[2]) / sub_scale, 2), int(row[3]), int(row[4])]
                    for row in sub if len(row) >= 5
                ]
                if units_sub:
                    frame_by_q[q_idx] = units_sub

        if len(frame_by_q) < 2:
            return None

        sorted_qs = sorted(frame_by_q.keys())
        frames = [{"t": round(q / 4.0, 2), "u": frame_by_q[q]} for q in sorted_qs]

        heroes_meta = [
            {
                "slot": p.slot,
                "hero_id": p.hero_id,
                "hero_cn": get_hero_cn(p.hero_id),
                "slug": p.hero_npc.replace("npc_dota_hero_", "") if p.hero_npc else "",
                "is_ally": (p.slot in ally_slots),
                "is_me": (p.slot == me.slot),
            }
            for p in sorted(bundle.players, key=lambda item: item.slot)
        ]

        towers_meta = [
            {
                "key": tw.key,
                "is_ally": tw.is_ally,
                "tier": tw.tier,
                "name_cn": tw.name_cn,
                "x": tw.x,
                "y": tw.y,
                "destroyed_sec": tw.destroyed_sec,
            }
            for tw in fb.towers
        ]

        # Extract visual combat beams (10 heroes), green/red basic attacks, status auras, kills, and scrubber bookmarks
        beams: List[Dict[str, Any]] = []
        attacks: List[List[Any]] = []
        auras: List[Dict[str, Any]] = []
        kills: List[Dict[str, Any]] = []
        bookmarks: List[Dict[str, Any]] = []
        focal_pts: List[Tuple[float, float]] = []

        all_alive_pts: List[Tuple[float, float]] = []
        for fr in frames:
            for u in fr["u"]:
                if u[4] == 1:
                    all_alive_pts.append((float(u[1]), float(u[2])))
                    if u[0] == me.slot:
                        focal_pts.append((float(u[1]), float(u[2])))

        enemy_immune_until: Dict[int, Tuple[float, str]] = {}
        first_cast_marked = False
        beam_dedup: Set[Tuple[int, str, int]] = set()

        window_evs = [
            ev for ev in bundle.dem_combat_events
            if start_sec <= int(ev.get("time_sec", -999)) <= end_sec
        ]
        for ev in window_evs:
            t_sec_i = int(ev.get("time_sec", 0))
            t_exact = round(int(ev["time_ms"]) / 1000.0, 2) if ev.get("time_ms") is not None else float(t_sec_i)
            t_exact = max(float(start_sec), min(float(end_sec), t_exact))
            kind = str(ev.get("kind", ""))
            src_slot = ev.get("slot")
            dst_slot = ev.get("target_slot")
            atk = str(ev.get("attacker", ""))
            tgt = str(ev.get("target", ""))
            atk_cn = _unit_name_cn(atk, npc_to_cn)
            tgt_cn = _unit_name_cn(tgt, npc_to_cn)
            is_me_actor = (src_slot == me.slot or atk == me.hero_npc)
            is_me_target = (dst_slot == me.slot or tgt == me.hero_npc)

            # Basic Hero-vs-Hero Auto-Attack Projectiles (1 = Allied Green, 0 = Enemy Red)
            if kind == "attack" and src_slot is not None and dst_slot is not None:
                is_ally_atk = 1 if int(src_slot) in ally_slots else 0
                attacks.append([t_exact, int(src_slot), int(dst_slot), is_ally_atk])
                continue

            if kind == "modifier_add" and src_slot is not None:
                mod_low = str(ev.get("modifier", "")).lower()
                holder_slot = int(src_slot)
                if any(k in mod_low for k in ("black_king_bar", "bkb", "repel", "martyr", "blade_fury", "rage")):
                    auras.append({"slot": holder_slot, "t0": t_exact, "t1": round(t_exact + 5.6, 2), "tag": "魔免", "kind": "bkb"})
                    if holder_slot in enemy_slots:
                        enemy_immune_until[holder_slot] = (t_exact + 5.8, get_ability_cn(mod_low))
                elif any(k in mod_low for k in ("ghost", "ethereal")):
                    auras.append({"slot": holder_slot, "t0": t_exact, "t1": round(t_exact + 4.0, 2), "tag": "绿杖", "kind": "ghost"})
                elif "glimmer" in mod_low:
                    auras.append({"slot": holder_slot, "t0": t_exact, "t1": round(t_exact + 5.0, 2), "tag": "微光", "kind": "glimmer"})
                elif any(k in mod_low for k in ("cyclone", "eul", "wind_waker", "cold_embrace")):
                    auras.append({"slot": holder_slot, "t0": t_exact, "t1": round(t_exact + 2.6, 2), "tag": "无敌/吹", "kind": "eul"})
                elif any(k in mod_low for k in ("stun", "root", "silence", "hex", "sheep", "burrowstrike", "telekinesis", "terrorize", "soulbind", "winters_curse", "shackle")):
                    auras.append({"slot": holder_slot, "t0": t_exact, "t1": round(t_exact + 2.2, 2), "tag": "受控", "kind": "stun"})

            elif kind == "smoke_break" and is_me_target:
                bookmarks.append({"t": t_exact, "color": "amber", "label": f"{_fmt_mmss(t_sec_i)} 破雾显形"})
                if src_slot is not None:
                    beams.append({"t": t_exact, "src": int(src_slot), "dst": None, "label": "破雾显形!", "color": "amber", "dur": 1.4, "prio": 3})

            elif kind == "ability" and src_slot is not None:
                ab_key = str(ev.get("ability", ""))
                if ab_key in NOISY_OR_TOGGLE_SPELLS:
                    continue
                s_slot = int(src_slot)
                ab_cn = get_ability_cn(ab_key)
                if is_me_actor:
                    is_ill = bool(ev.get("target_illusion"))
                    im_hit = (dst_slot is not None and int(dst_slot) in enemy_immune_until and enemy_immune_until[int(dst_slot)][0] >= t_exact)
                    warn = is_ill or im_hit
                    suffix = " ⚠️魔免!" if im_hit else (" ⚠️幻象!" if is_ill else "")
                    beams.append({
                        "t": t_exact,
                        "src": me.slot,
                        "dst": int(dst_slot) if dst_slot is not None else None,
                        "label": f"你·{ab_cn}{suffix}",
                        "color": "rose" if warn else "indigo",
                        "dur": 1.35,
                        "prio": 3,
                    })
                    if warn:
                        bookmarks.append({"t": t_exact, "color": "rose", "label": f"{_fmt_mmss(t_sec_i)} {ab_cn}{suffix}"})
                    elif not first_cast_marked:
                        first_cast_marked = True
                        bookmarks.append({"t": t_exact, "color": "indigo", "label": f"{_fmt_mmss(t_sec_i)} 首轮技能 {ab_cn}"})
                elif s_slot in ally_slots:
                    bkey = (s_slot, ab_key, int(t_exact))
                    if bkey not in beam_dedup:
                        beam_dedup.add(bkey)
                        is_ult = ab_key in MAJOR_ALLY_ULTS
                        short_h = (atk_cn or slot_to_cn.get(s_slot, "友"))[:2]
                        beams.append({
                            "t": t_exact,
                            "src": s_slot,
                            "dst": int(dst_slot) if (dst_slot is not None and int(dst_slot) != s_slot) else None,
                            "label": f"{short_h}·{ab_cn.split('(')[0]}",
                            "color": "amber" if is_ult else "teal",
                            "dur": 1.45 if is_ult else 1.1,
                            "prio": 2 if is_ult else 1,
                        })
                elif s_slot in enemy_slots:
                    bkey = (s_slot, ab_key, int(t_exact))
                    if bkey not in beam_dedup:
                        beam_dedup.add(bkey)
                        is_ult_or_me = is_me_target or (ab_key in MAJOR_ALLY_ULTS)
                        short_h = (atk_cn or slot_to_cn.get(s_slot, "敌"))[:2]
                        beams.append({
                            "t": t_exact,
                            "src": s_slot,
                            "dst": int(dst_slot) if (dst_slot is not None and int(dst_slot) != s_slot) else None,
                            "label": f"{short_h}→{ab_cn.split('(')[0]}" if is_me_target else f"{short_h}·{ab_cn.split('(')[0]}",
                            "color": "rose" if is_ult_or_me else "orange",
                            "dur": 1.35 if is_ult_or_me else 1.05,
                            "prio": 2 if is_ult_or_me else 1,
                        })

            elif kind == "item" and src_slot is not None:
                s_slot = int(src_slot)
                it_raw = str(ev.get("item", "")).replace("item_", "")
                if it_raw in ("tango", "tango_single", "clarity", "enchanted_mango", "branches", "ward_observer", "ward_sentry", "ward_dispenser", "flask", "faerie_fire"):
                    continue
                if not is_me_actor and it_raw not in KEY_TACTICAL_ITEMS:
                    continue
                it_cn = get_item_cn(it_raw).split("(")[0]
                t_holder = int(dst_slot) if dst_slot is not None else s_slot
                if it_raw == "black_king_bar":
                    auras.append({"slot": s_slot, "t0": t_exact, "t1": round(t_exact + 6.0, 2), "tag": "BKB", "kind": "bkb"})
                    if s_slot in enemy_slots:
                        enemy_immune_until[s_slot] = (t_exact + 6.0, "黑皇杖魔免(BKB)")
                elif it_raw in ("ghost", "ethereal_blade"):
                    auras.append({"slot": t_holder, "t0": t_exact, "t1": round(t_exact + 4.0, 2), "tag": "绿杖", "kind": "ghost"})
                elif it_raw == "glimmer_cape":
                    auras.append({"slot": t_holder, "t0": t_exact, "t1": round(t_exact + 5.0, 2), "tag": "微光", "kind": "glimmer"})
                elif it_raw in ("cyclone", "wind_waker"):
                    auras.append({"slot": t_holder, "t0": t_exact, "t1": round(t_exact + 2.5, 2), "tag": "吹风", "kind": "eul"})
                elif it_raw == "lotus_orb":
                    auras.append({"slot": t_holder, "t0": t_exact, "t1": round(t_exact + 6.0, 2), "tag": "莲花", "kind": "eul"})

                if is_me_actor:
                    beams.append({
                        "t": t_exact,
                        "src": me.slot,
                        "dst": int(dst_slot) if (dst_slot is not None and int(dst_slot) != me.slot) else None,
                        "label": f"你·{it_cn}",
                        "color": "emerald",
                        "dur": 1.3,
                        "prio": 3,
                    })
                    if it_raw in SAVE_AND_WAND_ITEMS and it_raw not in ("magic_stick",):
                        bookmarks.append({"t": t_exact, "color": "emerald", "label": f"{_fmt_mmss(t_sec_i)} 按出{it_cn}"})
                else:
                    bkey = (s_slot, it_raw, int(t_exact))
                    if bkey not in beam_dedup:
                        beam_dedup.add(bkey)
                        short_h = (atk_cn or slot_to_cn.get(s_slot, ""))[:2]
                        is_ally_it = (s_slot in ally_slots)
                        beams.append({
                            "t": t_exact,
                            "src": s_slot,
                            "dst": int(dst_slot) if (dst_slot is not None and int(dst_slot) != s_slot) else None,
                            "label": f"{short_h}·{it_cn}",
                            "color": "emerald" if is_ally_it else ("rose" if (is_me_target or it_raw == "black_king_bar") else "orange"),
                            "dur": 1.25,
                            "prio": 2,
                        })

            elif kind == "kill" and dst_slot is not None:
                v_slot = int(dst_slot)
                k_slot = int(src_slot) if src_slot is not None else None
                kx = float(ev["x"]) if ev.get("x") is not None else None
                ky = float(ev["y"]) if ev.get("y") is not None else None
                if kx is not None and ky is not None:
                    focal_pts.append((kx, ky))
                v_cn = slot_to_cn.get(v_slot, tgt_cn or "英雄")
                is_ally_d = (v_slot in ally_slots)
                kills.append({
                    "t": t_exact,
                    "victim": v_slot,
                    "killer": k_slot,
                    "x": round(kx, 2) if kx is not None else None,
                    "y": round(ky, 2) if ky is not None else None,
                    "label": f"{v_cn} 阵亡",
                    "is_ally_dead": is_ally_d,
                    "is_me_dead": (v_slot == me.slot),
                })
                if v_slot == me.slot:
                    bookmarks.append({"t": t_exact, "color": "rose", "label": f"{_fmt_mmss(t_sec_i)} 你阵亡"})
                elif not is_ally_d:
                    bookmarks.append({"t": t_exact, "color": "emerald", "label": f"{_fmt_mmss(t_sec_i)} 击杀{v_cn}"})

        # Compute Auto-Zoom Battleground Bounding Box with Edge-Safe Overscan Padding!
        # Allows viewport to extend 9.5 grid cells beyond [MAP_GRID_MIN..MAP_GRID_MAX] so Lotus Pool / outer-edge fights center cleanly without clipping avatars or HP bars!
        OVERSCAN = 9.5
        world_min = MAP_GRID_MIN - OVERSCAN
        world_max = MAP_GRID_MAX + OVERSCAN

        anchor_pts = focal_pts if focal_pts else all_alive_pts
        if anchor_pts:
            xs_sorted = sorted(p[0] for p in anchor_pts)
            ys_sorted = sorted(p[1] for p in anchor_pts)
            med_x = xs_sorted[len(xs_sorted) // 2]
            med_y = ys_sorted[len(ys_sorted) // 2]
            combat_cluster = [
                p for p in all_alive_pts
                if grid_distance(p[0], p[1], med_x, med_y) <= 27.0
            ] or anchor_pts
            min_x = min(p[0] for p in combat_cluster) - 8.5
            max_x = max(p[0] for p in combat_cluster) + 8.5
            min_y = min(p[1] for p in combat_cluster) - 8.5
            max_y = max(p[1] for p in combat_cluster) + 8.5
        else:
            min_x, max_x, min_y, max_y = MAP_GRID_MIN, MAP_GRID_MAX, MAP_GRID_MIN, MAP_GRID_MAX

        cx_box = (min_x + max_x) / 2.0
        cy_box = (min_y + max_y) / 2.0
        min_span = 28.0 if window_type == "LANING_EXCHANGE" else 34.0
        span = max(min_span, min(80.0, max(max_x - min_x, max_y - min_y)))
        half = span / 2.0
        bx0_r = round(max(world_min, min(world_max - span, cx_box - half)), 1)
        by0_r = round(max(world_min, min(world_max - span, cy_box - half)), 1)
        span_r = round(span, 1)
        bbox = {
            "min_x": bx0_r,
            "max_x": round(bx0_r + span_r, 1),
            "min_y": by0_r,
            "max_y": round(by0_r + span_r, 1),
        }

        goto_tick = max(0, int((max(30, bundle.game_start_time) + max(0, start_sec - 2)) * 30))
        console_cmd = f"playdemo replays/{bundle.match_id}.dem; demo_gototick {goto_tick}"

        dedup_bm: List[Dict[str, Any]] = []
        seen_bm: Set[Tuple[int, str]] = set()
        for bm in bookmarks:
            bkey = (int(round(float(bm["t"]) * 2)), str(bm["color"]))
            if bkey not in seen_bm:
                seen_bm.add(bkey)
                dedup_bm.append(bm)

        # Keep highest-priority beams if fight is extraordinarily dense
        if len(beams) > 160:
            beams.sort(key=lambda b: (int(b.get("prio", 1)), -float(b["t"])), reverse=True)
            beams = sorted(beams[:160], key=lambda b: float(b["t"]))

        return {
            "match_id": bundle.match_id,
            "start_sec": start_sec,
            "end_sec": end_sec,
            "fps_mode": "4Hz (0.25s)" if bundle.combat_sub_ticks else "1Hz (1.0s)",
            "console_cmd": console_cmd,
            "map_bounds": [MAP_GRID_MIN, MAP_GRID_MAX],
            "bbox": bbox,
            "heroes": heroes_meta,
            "towers": towers_meta,
            "frames": frames,
            "attacks": attacks[:350],
            "beams": beams,
            "auras": auras[:90],
            "kills": kills,
            "bookmarks": dedup_bm[:14],
        }
