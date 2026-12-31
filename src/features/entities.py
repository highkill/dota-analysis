"""Intermediate Tactical Domain Entities produced exclusively by Module 2 (`src/features/`).
Consumed read-only by Module 3 (`strategies/`), Module 4 (`assemblers/`), and Module 5 (`database/`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


class MacroState:
    AHEAD = "AHEAD"        # Team gold lead >= +3,000
    EVEN = "EVEN"          # Team gold diff within (-3,000 .. +3,000)
    DEFICIT = "DEFICIT"    # Team gold deficit <= -3,000


@dataclass
class LaningProcess:
    my_lane: Optional[int]
    is_offlane: bool
    ally_heroes_cn: List[str] = field(default_factory=list)
    enemy_heroes_cn: List[str] = field(default_factory=list)
    starting_items_cn: List[str] = field(default_factory=list)
    has_starting_sentry: bool = False
    has_blood_grenade: bool = False
    regen_items_bought_8m: int = 0
    boots_time_sec: Optional[int] = None
    upgraded_boots_cn: str = ""
    upgraded_boots_sec: Optional[int] = None
    wand_time_sec: Optional[int] = None

    # Mechanics & lane wave control
    camp_block_or_unblock_sentry_3m: bool = False
    pull_events_count: int = 0          # L3 .dem confirmed neutral pulls (or L2 pull-camp dwell proxy)
    wave_drag_events_count: int = 0     # L3 .dem confirmed wave cuts/drags behind T1
    lotus_used_count: int = 0           # `item_uses['famango']`

    # Trading & 2v2 economy trajectory
    lh_at_5: Optional[int] = None
    lh_at_10: Optional[int] = None
    dn_at_10: Optional[int] = None
    xp_at_10: Optional[int] = None
    gold_at_10: Optional[int] = None
    level_at_6m: int = 1
    level_at_10m: int = 1
    deaths_before_6m: int = 0
    deaths_before_10m: int = 0
    first_two_deaths_sec: List[int] = field(default_factory=list)
    kills_or_assists_before_10m: int = 0

    # Our lane core (Pos 3) vs Enemy lane core (Pos 1) comparison
    ally_core_cn: str = ""
    enemy_core_cn: str = ""
    core_gold_diff_6m: Optional[int] = None
    core_gold_diff_10m: Optional[int] = None
    core_xp_diff_6m: Optional[int] = None
    core_xp_diff_10m: Optional[int] = None

    damage_dealt_to_lane_enemies: Dict[str, int] = field(default_factory=dict)
    damage_taken_from_lane_enemies: Dict[str, int] = field(default_factory=dict)
    zone_dwell_pct: Dict[str, float] = field(default_factory=dict)
    heatmap_cells: List[Dict[str, Any]] = field(default_factory=list)  # [{x, y, weight}] for SVG minimap


@dataclass
class RotationTimeline:
    river_runes_12m: List[Dict[str, Any]] = field(default_factory=list)
    wisdom_runes_claimed_sec: List[int] = field(default_factory=list)
    team_secured_7m_wisdom: bool = False
    team_secured_14m_wisdom: bool = False
    ready_at_7m_wisdom_30s_early: Optional[bool] = None   # L3 .dem check at 6:30
    ready_at_20m_tormentor_30s_early: Optional[bool] = None
    twin_gate_uses: int = 0
    watcher_captures: int = 0
    tp_uses_total: int = 0
    stack_minutes: List[int] = field(default_factory=list)
    total_stacks: int = 0
    early_other_lane_kills_assists: int = 0
    our_offlane_t1_lost_sec: Optional[int] = None


@dataclass
class MinuteMacroSlice:
    minute: int
    our_gold_adv: int
    macro_state: str                    # AHEAD / EVEN / DEFICIT
    our_t1_fallen_count: int
    all_our_t1_fallen: bool
    lh_delta: int
    gold_delta: int
    xp_delta: int
    hero_dmg_delta: int
    stacks_delta: int
    wards_placed: int
    activity: str                       # FIGHT / FARM_WAVE / VISION_STACK / IDLE_WANDER
    enemy_half_pct: Optional[float] = None      # L3 .dem
    babysit_core_pct: Optional[float] = None    # L3 .dem (within 4..11 cells of top ally core)


@dataclass
class TeamfightEpisode:
    """Complete representation of a recorded teamfight (Module 2 domain class)."""
    index: int
    start_sec: int
    end_sec: int
    macro_state: str
    our_gold_adv_before: int
    our_participants: int
    enemy_participants: int
    numbers_advantage: int              # our_participants - enemy_participants
    player_participated: bool
    player_died: bool
    player_died_first_on_team: bool
    our_deaths: int
    enemy_deaths: int
    our_gold_swing: int
    won_fight: bool
    player_damage: int
    player_healing: int
    player_spells_cast: Dict[str, int] = field(default_factory=dict)
    player_items_used: Dict[str, int] = field(default_factory=dict)
    high_ground_siege_without_aegis: bool = False
    objectives_converted_65s: List[str] = field(default_factory=list)


@dataclass
class DeathContext:
    time_sec: int
    killer_cn: str
    macro_state: str
    all_t1_fallen: bool
    in_teamfight: bool
    first_allied_death_in_fight: bool
    gold_lost: Optional[int] = None
    respawn_sec: Optional[int] = None
    warding_within_20s_before: bool = False
    unused_owned_save_items_cn: List[str] = field(default_factory=list)
    traded_within_12s: bool = False
    isolated_no_ally_1800: Optional[bool] = None    # L3 .dem
    nearby_enemies_count: Optional[int] = None      # L3 .dem
    in_enemy_half: Optional[bool] = None            # L3 .dem
    x: Optional[float] = None
    y: Optional[float] = None


@dataclass
class WardLifecycle:
    ward_type: str                      # observer / sentry
    placed_sec: int
    removed_sec: Optional[int]
    lifespan_sec: Optional[int]
    was_dewarded_early: bool
    destroyed_by_cn: str
    x: float
    y: float
    zone_key: str
    zone_cn: str
    is_enemy_territory: bool
    is_cliff_pillar: bool
    macro_state: str
    all_t1_fallen: bool
    placed_near_smoke: bool


@dataclass
class PowerSpikeWindow:
    owner_cn: str
    is_self: bool
    item_key: str
    item_cn: str
    acquired_sec: int
    macro_state: str
    next_smoke_or_fight_sec: Optional[int]
    response_latency_sec: Optional[int]
    converted_objective_or_kill: bool


@dataclass
class TurningPointEpisode:
    start_min: int
    end_min: int
    gold_swing: int                     # positive = our comeback/surge, negative = our throw/collapse
    adv_before: int
    adv_after: int
    key_events: List[str] = field(default_factory=list)
    player_deaths_in_window: int = 0
    buybacks_in_window: int = 0


@dataclass
class DraftAnalysisProfile:
    """Chapter 1 feature entity: 5v5 draft capabilities, timing curves, 2v2 lane matchup & Pos 4 item/target rules."""
    ally_heroes_meta: List[Dict[str, Any]] = field(default_factory=list)
    enemy_heroes_meta: List[Dict[str, Any]] = field(default_factory=list)
    our_scores: Dict[str, int] = field(default_factory=dict)     # 0..100 across 6 axes
    enemy_scores: Dict[str, int] = field(default_factory=dict)
    our_peak_window: str = ""
    enemy_peak_window: str = ""
    tempo_urgency: str = "BALANCED_MIDGAME"                      # MUST_SNOWBALL_EARLY / BALANCED_MIDGAME / CAN_OUTSCALE_LATE
    lane_2v2_archetype: str = ""
    lane_2v2_notes: str = ""
    enemy_key_threats_cn: List[str] = field(default_factory=list)
    recommended_pos4_items_cn: List[str] = field(default_factory=list)
    bought_recommended_items_cn: List[str] = field(default_factory=list)
    priority_control_targets_cn: List[str] = field(default_factory=list)
    avoid_first_targets_cn: List[str] = field(default_factory=list)


@dataclass
class TimelineChapter:
    """Chapter 2 feature entity: Macro chronological segment ('What player actually did' across 5~6 match phases)."""
    chapter_index: int
    phase_key: str
    label: str
    start_sec: int
    end_sec: int
    macro_state: str
    gold_adv_start: int
    gold_adv_end: int
    primary_zones_cn: List[str] = field(default_factory=list)
    enemy_half_pct: Optional[float] = None
    babysit_core_pct: Optional[float] = None
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    teamfights_in_window: int = 0
    teamfights_attended: int = 0
    lh_gained: int = 0
    gold_gained: int = 0
    xp_gained: int = 0
    idle_minutes: int = 0
    farm_minutes: int = 0
    fight_minutes: int = 0
    obs_placed: int = 0
    sen_placed: int = 0
    smokes_used: int = 0
    tps_used: int = 0
    key_actions_chronological: List[str] = field(default_factory=list)
    objectives_summary: List[str] = field(default_factory=list)
    heatmap_cells: List[Dict[str, Any]] = field(default_factory=list)
    map_events: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class TowerStatus:
    """Building lifecycle status for all 22 towers (alive vs destroyed timestamp & killer)."""
    key: str
    is_radiant_tower: bool
    is_ally: bool
    tier: int
    name_cn: str
    x: float
    y: float
    destroyed_sec: Optional[int] = None
    destroyed_by_cn: str = ""


@dataclass
class MicroActionStep:
    """Single second-stamped event inside a Laning Skirmish or Key Teamfight microscope."""
    time_sec: int
    actor_is_self: bool
    actor_cn: str
    badge: str                          # 施法 / 物品 / 友军技能 / 友军道具 / 敌方技能 / 敌方道具 / 受控 / 承伤 / 击杀 / 破雾 / 阵亡
    description_cn: str
    vitals_note: str = ""               # e.g. "HP 480/670 · MP 210"
    is_warning: bool = False
    is_highlight: bool = False
    actor_team: str = "self"            # self / ally / enemy
    involves_me: bool = True


@dataclass
class MicroSequenceWindow:
    """Chapter 3 feature entity: Second-by-second play-by-play reconstruction for laning skirmishes & top 3 teamfights."""
    window_type: str                    # LANING_EXCHANGE / KEY_TEAMFIGHT
    title: str
    start_sec: int
    end_sec: int
    macro_state: str
    gold_adv_before: int
    gold_swing: int
    outcome_label: str
    pre_zone_cn: str = ""
    pre_vitals: str = ""
    dist_to_ally_core_units: Optional[int] = None
    dist_to_nearest_enemy_units: Optional[int] = None
    stood_ahead_of_frontline: bool = False
    kited_after_first_rotation: Optional[bool] = None
    kite_delta_units: Optional[int] = None
    my_spells_cast_cn: List[str] = field(default_factory=list)
    my_items_used_cn: List[str] = field(default_factory=list)
    unused_available_saves_cn: List[str] = field(default_factory=list)
    cast_on_illusion_count: int = 0
    cast_on_immune_or_bad_frontline: List[str] = field(default_factory=list)
    player_died: bool = False
    died_first: bool = False
    damage_dealt: int = 0
    damage_taken: int = 0
    ally_key_actions_summary: List[str] = field(default_factory=list)
    enemy_key_actions_summary: List[str] = field(default_factory=list)
    ally_initiations_followed_up: List[str] = field(default_factory=list)
    enemy_saves_or_bkbs_triggered: List[str] = field(default_factory=list)
    steps: List[MicroActionStep] = field(default_factory=list)
    replay_payload: Optional[Dict[str, Any]] = None


@dataclass
class MatchFeatureBundle:
    match_id: int
    account_id: int
    start_time: int
    match_date: str
    patch_name: str
    duration_sec: int
    data_tier: str                      # L3_DEM / L2_PARSED / L1_BASIC
    queue_category: str
    queue_label: str
    league_name: str
    is_radiant: bool
    win: bool
    hero_id: int
    hero_npc: str
    hero_cn: str
    facet_name: str
    detected_role: int

    # Core scoreboard scalars
    kills: int
    deaths: int
    assists: int
    kda_ratio: float
    team_kills: int
    kill_participation: float
    gold_per_min: int
    xp_per_min: int
    net_worth: int
    last_hits: int
    denies: int
    hero_damage: int
    damage_share: float
    tower_damage: int
    hero_healing: int
    stuns_sec: float
    obs_placed: Optional[int]
    sen_placed: Optional[int]
    obs_killed: Optional[int]
    sen_killed: Optional[int]
    camps_stacked: Optional[int]
    teamfight_participation: Optional[float]

    # Item progression & enemy lineup context
    first_core_item: Optional[str]
    first_core_item_cn: str
    first_core_time_sec: Optional[int]
    shard_time_sec: Optional[int]
    key_item_timings: List[Dict[str, Any]] = field(default_factory=list)
    final_items: List[str] = field(default_factory=list)
    final_items_cn: List[str] = field(default_factory=list)
    ally_lineup_cn: List[str] = field(default_factory=list)
    enemy_lineup_cn: List[str] = field(default_factory=list)
    enemy_hero_ids: List[int] = field(default_factory=list)
    benchmarks: Dict[str, Any] = field(default_factory=dict)

    # Rich Phase & Episode Entities (populated on L2_PARSED & L3_DEM)
    smoke_uses: int = 0
    dust_uses: int = 0
    smoke_purchase_secs: List[int] = field(default_factory=list)
    laning: Optional[LaningProcess] = None
    rotation: Optional[RotationTimeline] = None
    minute_slices: List[MinuteMacroSlice] = field(default_factory=list)
    teamfights: List[TeamfightEpisode] = field(default_factory=list)
    deaths_list: List[DeathContext] = field(default_factory=list)
    wards: List[WardLifecycle] = field(default_factory=list)
    towers: List[TowerStatus] = field(default_factory=list)
    power_spikes: List[PowerSpikeWindow] = field(default_factory=list)
    turning_points: List[TurningPointEpisode] = field(default_factory=list)

    # V3 Narrative Deep-Review Feature Entities
    draft_profile: Optional[DraftAnalysisProfile] = None
    timeline_chapters: List[TimelineChapter] = field(default_factory=list)
    micro_windows: List[MicroSequenceWindow] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "MatchFeatureBundle":
        copy_d = dict(d)
        if copy_d.get("laning") and isinstance(copy_d["laning"], dict):
            copy_d["laning"] = LaningProcess(**copy_d["laning"])
        if copy_d.get("rotation") and isinstance(copy_d["rotation"], dict):
            copy_d["rotation"] = RotationTimeline(**copy_d["rotation"])
        if copy_d.get("draft_profile") and isinstance(copy_d["draft_profile"], dict):
            copy_d["draft_profile"] = DraftAnalysisProfile(**copy_d["draft_profile"])
        copy_d["minute_slices"] = [
            x if isinstance(x, MinuteMacroSlice) else MinuteMacroSlice(**x)
            for x in (copy_d.get("minute_slices") or [])
        ]
        copy_d["teamfights"] = [
            x if isinstance(x, TeamfightEpisode) else TeamfightEpisode(**x)
            for x in (copy_d.get("teamfights") or [])
        ]
        copy_d["deaths_list"] = [
            x if isinstance(x, DeathContext) else DeathContext(**x)
            for x in (copy_d.get("deaths_list") or [])
        ]
        copy_d["wards"] = [
            x if isinstance(x, WardLifecycle) else WardLifecycle(**x)
            for x in (copy_d.get("wards") or [])
        ]
        copy_d["towers"] = [
            x if isinstance(x, TowerStatus) else TowerStatus(**x)
            for x in (copy_d.get("towers") or [])
        ]
        copy_d["power_spikes"] = [
            x if isinstance(x, PowerSpikeWindow) else PowerSpikeWindow(**x)
            for x in (copy_d.get("power_spikes") or [])
        ]
        copy_d["turning_points"] = [
            x if isinstance(x, TurningPointEpisode) else TurningPointEpisode(**x)
            for x in (copy_d.get("turning_points") or [])
        ]
        copy_d["timeline_chapters"] = [
            x if isinstance(x, TimelineChapter) else TimelineChapter(**x)
            for x in (copy_d.get("timeline_chapters") or [])
        ]
        raw_mws = copy_d.get("micro_windows") or []
        parsed_mws: List[MicroSequenceWindow] = []
        for mw in raw_mws:
            if isinstance(mw, MicroSequenceWindow):
                parsed_mws.append(mw)
            elif isinstance(mw, dict):
                mw_copy = dict(mw)
                mw_copy["steps"] = [
                    s if isinstance(s, MicroActionStep) else MicroActionStep(**s)
                    for s in (mw_copy.get("steps") or [])
                ]
                parsed_mws.append(MicroSequenceWindow(**mw_copy))
        copy_d["micro_windows"] = parsed_mws
        return cls(**copy_d)
