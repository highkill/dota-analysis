"""Source-agnostic raw match models produced exclusively by Module 1 (`src/ingestion/`).
Zero tactical judgement lives here — only normalized facts from OpenDota JSON and/or native `.dem` replays.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


class DataTier:
    L3_DEM = "L3_DEM"          # Native .dem tick stream + parsed event stream
    L2_PARSED = "L2_PARSED"    # OpenDota parsed replay JSON (minute arrays, teamfights, wards, lane_pos)
    L1_BASIC = "L1_BASIC"      # Scoreboard summary only (unparsed old match)


@dataclass
class RawPlayerRecord:
    slot: int                           # 0..9 index
    player_slot: int                    # 0..4 Radiant, 128..132 Dire
    account_id: Optional[int]
    personaname: str
    is_radiant: bool
    hero_id: int
    hero_npc: str
    hero_variant: int
    party_size: Optional[int]

    # Scoreboard totals
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    gold_per_min: int = 0
    xp_per_min: int = 0
    net_worth: int = 0
    last_hits: int = 0
    denies: int = 0
    hero_damage: int = 0
    tower_damage: int = 0
    hero_healing: int = 0
    stuns: float = 0.0
    level: int = 1

    # Role / lane hints
    lane: Optional[int] = None
    lane_role: Optional[int] = None
    is_roaming: bool = False
    obs_placed: Optional[int] = None
    sen_placed: Optional[int] = None
    obs_killed: Optional[int] = None
    sen_killed: Optional[int] = None
    camps_stacked: Optional[int] = None
    rune_pickups: Optional[int] = None
    teamfight_participation: Optional[float] = None
    lane_efficiency: Optional[float] = None

    # Items & abilities
    final_items: List[str] = field(default_factory=list)
    ability_upgrades_arr: List[int] = field(default_factory=list)
    item_uses: Dict[str, int] = field(default_factory=dict)
    ability_uses: Dict[str, int] = field(default_factory=dict)
    damage_targets: Dict[str, Dict[str, int]] = field(default_factory=dict)
    damage_taken: Dict[str, int] = field(default_factory=dict)

    # Minute-by-minute arrays (L2 / L3)
    times: List[int] = field(default_factory=list)
    lh_t: List[int] = field(default_factory=list)
    dn_t: List[int] = field(default_factory=list)
    gold_t: List[int] = field(default_factory=list)
    xp_t: List[int] = field(default_factory=list)
    hero_damage_t: List[int] = field(default_factory=list)
    camps_stacked_t: List[int] = field(default_factory=list)

    # Event logs (L2 / L3)
    purchase_log: List[Dict[str, Any]] = field(default_factory=list)
    kills_log: List[Dict[str, Any]] = field(default_factory=list)
    deaths_log: List[Dict[str, Any]] = field(default_factory=list)
    buyback_log: List[Dict[str, Any]] = field(default_factory=list)
    runes_log: List[Dict[str, Any]] = field(default_factory=list)
    obs_log: List[Dict[str, Any]] = field(default_factory=list)
    obs_left_log: List[Dict[str, Any]] = field(default_factory=list)
    sen_log: List[Dict[str, Any]] = field(default_factory=list)
    sen_left_log: List[Dict[str, Any]] = field(default_factory=list)
    lane_pos: Dict[str, Dict[str, int]] = field(default_factory=dict)
    benchmarks: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RawMatchBundle:
    match_id: int
    start_time: int
    duration: int
    radiant_win: bool
    patch_id: Optional[int]
    patch_name: str
    lobby_type: Optional[int]
    game_mode: Optional[int]
    league_id: int
    league_name: str
    average_rank: Optional[int]
    replay_url: Optional[str]
    data_tier: str

    radiant_gold_adv: List[int] = field(default_factory=list)
    radiant_xp_adv: List[int] = field(default_factory=list)
    objectives: List[Dict[str, Any]] = field(default_factory=list)
    raw_teamfights: List[Dict[str, Any]] = field(default_factory=list)
    picks_bans: List[Dict[str, Any]] = field(default_factory=list)
    players: List[RawPlayerRecord] = field(default_factory=list)

    # L3 Native .dem additions:
    game_start_time: int = 90
    # tick_positions: str(second) -> list of {slot, hero_id, x, y, hp, max_hp, mana, max_mana, alive, level}
    tick_positions: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    # combat_sub_ticks: str(quarter_sec_index) -> list of [slot, x_scaled, y_scaled, hp_pct, alive10] at 0.25s intervals during combat
    combat_sub_ticks: Dict[str, List[List[int]]] = field(default_factory=dict)
    combat_sub_tick_scale: float = 100.0
    # dem_towers: list of {team: 2|3, key: str, x: float, y: float} for all 22 initial towers
    dem_towers: List[Dict[str, Any]] = field(default_factory=list)
    # dem_lane_events: list of {time_sec, slot, event_type, zone, x, y, detail} (pulls, wave drags, camp blocks)
    dem_lane_events: List[Dict[str, Any]] = field(default_factory=list)
    # dem_combat_events: full-match second-by-second {time_sec, kind: ability|item|modifier_add|smoke_break|damage|kill, ...}
    dem_combat_events: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RawMatchBundle":
        players_raw = data.get("players") or []
        players = [
            p if isinstance(p, RawPlayerRecord) else RawPlayerRecord(**p)
            for p in players_raw
        ]
        copy_data = dict(data)
        copy_data["players"] = players
        return cls(**copy_data)

    def find_player(self, account_id: int, fallback_slot: Optional[int] = None) -> Optional[RawPlayerRecord]:
        for p in self.players:
            if p.account_id == account_id:
                return p
        if fallback_slot is not None:
            for p in self.players:
                if p.player_slot == fallback_slot:
                    return p
        return None
