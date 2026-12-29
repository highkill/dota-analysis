"""SQLite long-term personal Dota 2 match & coaching warehouse."""

from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from src.constants_zh import (
    CORE_TIMING_ITEMS,
    GAME_MODE_CN_NAMES,
    LOBBY_CN_NAMES,
    UPGRADED_BOOTS,
    get_hero_cn,
    get_item_cn,
)

CST = timezone(timedelta(hours=8))


def _ts_to_cst_str(ts: int) -> str:
    if not ts:
        return ""
    return datetime.fromtimestamp(ts, tz=CST).strftime("%Y-%m-%d %H:%M")


CLASSIC_POS4_HEROES = {
    21, 62, 71, 86, 88, 100, 101, 107, 110, 119, 120, 123, 128, 136, 138
}
CLASSIC_POS5_HEROES = {
    3, 5, 20, 30, 31, 37, 50, 57, 64, 66, 68, 75, 83, 84, 85, 87, 90, 91, 102, 111, 112
}


def infer_player_role(player: Dict[str, Any], teammates: List[Dict[str, Any]]) -> int:
    """Infer Dota 2 position (1..5) combining lane_role, farm rank, hero archetype, and ward metrics."""
    gpm = player.get("gold_per_min") or 0
    nw = player.get("net_worth") or player.get("total_gold") or (gpm * (player.get("duration", 1800) / 60.0))
    obs = player.get("obs_placed") or 0
    sen = player.get("sen_placed") or 0
    lane_role = player.get("lane_role")  # 1=Safe, 2=Mid, 3=Off, 4=Jungle
    is_roaming = bool(player.get("is_roaming"))

    # Sort teammates by farm score descending -> top 3 are cores, bottom 2 supports
    def farm_score(p: Dict[str, Any]) -> float:
        p_lh = p.get("last_hits") or 0
        p_gpm = p.get("gold_per_min") or 0
        p_nw = p.get("net_worth") or p.get("total_gold") or (p_gpm * 30)
        p_wards = (p.get("obs_placed") or 0) + (p.get("sen_placed") or 0)
        return p_lh * 45.0 + p_nw * 0.5 - p_wards * 180.0

    all_team = sorted(teammates, key=farm_score, reverse=True)
    p_slot = player.get("player_slot")
    rank_idx = next(
        (idx for idx, tp in enumerate(all_team) if tp.get("player_slot") == p_slot),
        3,
    )

    if rank_idx >= 3:
        # Support (4 or 5): distinguish by lane_role, ward count, hero archetype, and farm
        other_sup = all_team[4] if rank_idx == 3 else all_team[3]
        my_wards = obs + sen
        other_wards = (other_sup.get("obs_placed") or 0) + (other_sup.get("sen_placed") or 0)

        if lane_role == 3 or is_roaming:
            return 4
        if lane_role == 1 and other_sup.get("lane_role") == 3:
            return 5
        if lane_role == 1 and other_sup.get("lane_role") != 1:
            return 5

        # Unparsed fallback: check ward differential if parsed, then hero Pos4/Pos5 archetype prior
        if (my_wards + other_wards) > 0:
            if my_wards > other_wards + 4 and nw < (other_sup.get("net_worth") or other_sup.get("gold_per_min", 0) * 30):
                return 5
            if other_wards > my_wards + 4:
                return 4

        my_hid = player.get("hero_id") or 0
        other_hid = other_sup.get("hero_id") or 0
        if my_hid in CLASSIC_POS4_HEROES and other_hid not in CLASSIC_POS4_HEROES:
            return 4
        if other_hid in CLASSIC_POS5_HEROES and my_hid not in CLASSIC_POS5_HEROES:
            return 4
        if my_hid in CLASSIC_POS5_HEROES and other_hid in CLASSIC_POS4_HEROES:
            return 5

        return 4 if rank_idx == 3 else 5

    # Core (1, 2, or 3)
    if lane_role == 2:
        return 2
    if lane_role == 1:
        return 1
    if lane_role == 3:
        return 3
    return rank_idx + 1  # 1, 2, or 3 by farm order


def classify_queue_category(lobby_type: Optional[int], game_mode: Optional[int], party_size: Optional[int], league_id: Optional[int]) -> tuple[str, str]:
    """Return (queue_category, human_readable_label)."""
    if (league_id and league_id > 0) or lobby_type in (1, 2, 9) or game_mode == 2:
        if lobby_type == 9:
            return "inhouse_league", "周末勇士联赛"
        if league_id and league_id > 0:
            return "inhouse_league", "对黑/职业联赛"
        if lobby_type == 1:
            return "inhouse_league", "房间对黑/内战"
        return "inhouse_league", "队长模式/锦标赛"
    if lobby_type == 7:
        if (party_size or 1) >= 2:
            return "party_ranked", f"组排天梯({party_size}黑)"
        return "solo_ranked", "单排天梯"
    if (party_size or 1) >= 2:
        return "party_normal", f"普通开黑({party_size}黑)"
    return "solo_normal", "普通单排"


class DotaStorage:
    def __init__(self, db_path: Path | str = "data/dota_history.db") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS matches (
                    match_id INTEGER PRIMARY KEY,
                    account_id INTEGER NOT NULL,
                    start_time INTEGER NOT NULL,
                    match_date TEXT NOT NULL,
                    patch_id INTEGER,
                    patch_name TEXT,
                    duration INTEGER NOT NULL,
                    lobby_type INTEGER,
                    lobby_name TEXT,
                    game_mode INTEGER,
                    game_mode_name TEXT,
                    league_id INTEGER,
                    league_name TEXT,
                    party_size INTEGER,
                    queue_category TEXT,
                    queue_label TEXT,
                    is_radiant INTEGER,
                    win INTEGER NOT NULL,
                    hero_id INTEGER NOT NULL,
                    hero_name TEXT,
                    hero_cn_name TEXT,
                    hero_variant INTEGER,
                    facet_name TEXT,
                    player_slot INTEGER,
                    detected_role INTEGER,
                    lane INTEGER,
                    lane_role INTEGER,
                    kills INTEGER,
                    deaths INTEGER,
                    assists INTEGER,
                    kda_ratio REAL,
                    team_kills INTEGER,
                    team_deaths INTEGER,
                    kill_participation REAL,
                    gold_per_min INTEGER,
                    xp_per_min INTEGER,
                    net_worth INTEGER,
                    last_hits INTEGER,
                    denies INTEGER,
                    hero_damage INTEGER,
                    damage_share REAL,
                    tower_damage INTEGER,
                    hero_healing INTEGER,
                    stuns REAL,
                    obs_placed INTEGER,
                    sen_placed INTEGER,
                    obs_killed INTEGER,
                    sen_killed INTEGER,
                    camps_stacked INTEGER,
                    rune_pickups INTEGER,
                    teamfight_participation REAL,
                    lh_at_10 INTEGER,
                    dn_at_10 INTEGER,
                    gold_at_10 INTEGER,
                    xp_at_10 INTEGER,
                    lane_efficiency REAL,
                    deaths_before_10 INTEGER,
                    deaths_10_to_25 INTEGER,
                    deaths_after_25 INTEGER,
                    boots_item TEXT,
                    boots_time_sec INTEGER,
                    first_core_item TEXT,
                    first_core_time_sec INTEGER,
                    shard_time_sec INTEGER,
                    final_items_json TEXT,
                    purchase_timings_json TEXT,
                    benchmarks_json TEXT,
                    lane_allies_json TEXT,
                    lane_enemies_json TEXT,
                    deaths_detail_json TEXT,
                    average_rank INTEGER,
                    is_parsed INTEGER DEFAULT 0,
                    synced_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_matches_start_time ON matches(start_time DESC);
                CREATE INDEX IF NOT EXISTS idx_matches_hero ON matches(hero_id);
                CREATE INDEX IF NOT EXISTS idx_matches_role ON matches(detected_role);

                CREATE TABLE IF NOT EXISTS snapshots (
                    snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    snapshot_tag TEXT UNIQUE NOT NULL,
                    created_at TEXT NOT NULL,
                    from_match_id INTEGER,
                    to_match_id INTEGER,
                    from_date TEXT,
                    to_date TEXT,
                    match_count INTEGER,
                    primary_patch TEXT,
                    estimated_mmr INTEGER,
                    win_rate REAL,
                    pos4_match_count INTEGER,
                    pos4_win_rate REAL,
                    avg_kda REAL,
                    avg_deaths REAL,
                    avg_kp REAL,
                    avg_gpm REAL,
                    avg_xpm REAL,
                    avg_lh10 REAL,
                    avg_deaths_before_10 REAL,
                    avg_obs_placed REAL,
                    avg_sen_placed REAL,
                    avg_obs_killed REAL,
                    avg_stuns REAL,
                    avg_hero_damage REAL,
                    avg_camps_stacked REAL,
                    avg_first_core_sec REAL,
                    dimension_scores_json TEXT,
                    summary_notes TEXT
                );

                CREATE TABLE IF NOT EXISTS training_goals (
                    goal_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_snapshot_tag TEXT NOT NULL,
                    category TEXT NOT NULL,
                    metric_key TEXT NOT NULL,
                    operator TEXT NOT NULL,
                    baseline_value REAL,
                    target_value REAL,
                    current_value REAL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    description TEXT NOT NULL,
                    action_plan TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def upsert_match_from_detail(
        self,
        account_id: int,
        match_detail: Dict[str, Any],
        summary_fallback: Optional[Dict[str, Any]] = None,
        constants_ctx: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Extract normalized player & match context from OpenDota match detail and upsert into SQLite."""
        constants_ctx = constants_ctx or {}
        patches_map: Dict[int, str] = constants_ctx.get("patches_map", {})
        heroes_map: Dict[int, Dict[str, Any]] = constants_ctx.get("heroes_map", {})
        item_ids_map: Dict[int, str] = constants_ctx.get("item_ids_map", {})
        facets_map: Dict[tuple[int, int], str] = constants_ctx.get("facets_map", {})

        players = match_detail.get("players") or []
        me = next((p for p in players if p.get("account_id") == account_id), None)
        if me is None and summary_fallback is not None:
            pslot = summary_fallback.get("player_slot")
            me = next((p for p in players if p.get("player_slot") == pslot), None)
        if me is None:
            return None

        player_slot = me.get("player_slot", 0)
        is_radiant = 1 if player_slot < 128 else 0
        radiant_win = bool(match_detail.get("radiant_win"))
        win = 1 if (bool(is_radiant) == radiant_win) else 0

        teammates = [p for p in players if (p.get("player_slot", 0) < 128) == bool(is_radiant)]
        enemies = [p for p in players if (p.get("player_slot", 0) < 128) != bool(is_radiant)]

        team_kills = sum((p.get("kills") or 0) for p in teammates)
        team_deaths = sum((p.get("deaths") or 0) for p in teammates)
        team_damage = sum((p.get("hero_damage") or 0) for p in teammates)

        kills = me.get("kills") or 0
        deaths = me.get("deaths") or 0
        assists = me.get("assists") or 0
        kda_ratio = round((kills + assists) / max(1, deaths), 2)
        kp = round((kills + assists) / max(1, team_kills), 4) if team_kills > 0 else 0.0
        hero_damage = me.get("hero_damage") or 0
        damage_share = round(hero_damage / max(1, team_damage), 4) if team_damage > 0 else 0.0

        detected_role = infer_player_role(me, teammates)

        # Parse flag & time-series fields
        lh_t = me.get("lh_t")
        dn_t = me.get("dn_t")
        gold_t = me.get("gold_t")
        xp_t = me.get("xp_t")
        purchase_log = me.get("purchase_log")
        is_parsed = 1 if (match_detail.get("version") is not None or isinstance(lh_t, list) or isinstance(purchase_log, list)) else 0

        lh_at_10 = lh_t[10] if isinstance(lh_t, list) and len(lh_t) > 10 else None
        dn_at_10 = dn_t[10] if isinstance(dn_t, list) and len(dn_t) > 10 else None
        gold_at_10 = gold_t[10] if isinstance(gold_t, list) and len(gold_t) > 10 else None
        xp_at_10 = xp_t[10] if isinstance(xp_t, list) and len(xp_t) > 10 else None
        lane_eff = me.get("lane_efficiency")

        # Extract death timestamps of OUR hero by checking enemy kills_log!
        hero_id = me.get("hero_id") or 0
        hero_obj = heroes_map.get(hero_id, {})
        hero_npc_name = hero_obj.get("name", "")
        hero_cn = get_hero_cn(hero_id, hero_obj.get("localized_name", ""))

        my_deaths_detail: List[Dict[str, Any]] = []
        if is_parsed and hero_npc_name:
            for ep in enemies:
                e_hero_id = ep.get("hero_id") or 0
                e_cn = get_hero_cn(e_hero_id)
                for k_ev in (ep.get("kills_log") or []):
                    if k_ev.get("key") == hero_npc_name:
                        my_deaths_detail.append(
                            {
                                "time": k_ev.get("time", 0),
                                "killer_hero_id": e_hero_id,
                                "killer_cn": e_cn,
                            }
                        )
            my_deaths_detail.sort(key=lambda x: x["time"])

        deaths_before_10 = None
        deaths_10_to_25 = None
        deaths_after_25 = None
        if is_parsed and hero_npc_name:
            deaths_before_10 = sum(1 for d in my_deaths_detail if d["time"] < 600)
            deaths_10_to_25 = sum(1 for d in my_deaths_detail if 600 <= d["time"] < 1500)
            deaths_after_25 = sum(1 for d in my_deaths_detail if d["time"] >= 1500)

        # Extract item purchase timings
        boots_item = None
        boots_time_sec = None
        first_core_item = None
        first_core_time_sec = None
        shard_time_sec = None
        key_timings: List[Dict[str, Any]] = []

        if isinstance(purchase_log, list):
            seen_items = set()
            for entry in purchase_log:
                ikey = entry.get("key", "")
                itime = entry.get("time", 0)
                if not ikey:
                    continue
                if ikey in UPGRADED_BOOTS and boots_item is None:
                    boots_item = ikey
                    boots_time_sec = itime
                if ikey in CORE_TIMING_ITEMS and first_core_item is None:
                    first_core_item = ikey
                    first_core_time_sec = itime
                if ikey == "aghanims_shard" and shard_time_sec is None:
                    shard_time_sec = itime
                if (ikey in CORE_TIMING_ITEMS or ikey in UPGRADED_BOOTS or ikey == "aghanims_shard") and ikey not in seen_items:
                    seen_items.add(ikey)
                    key_timings.append(
                        {
                            "item": ikey,
                            "item_cn": get_item_cn(ikey),
                            "time_sec": itime,
                        }
                    )

        # Final items
        final_items: List[str] = []
        for slot_key in ("item_0", "item_1", "item_2", "item_3", "item_4", "item_5", "item_neutral"):
            iid = me.get(slot_key)
            if iid and iid in item_ids_map:
                final_items.append(item_ids_map[iid])

        # Lane allies & enemies (Matchup context)
        my_lane = me.get("lane")
        lane_allies: List[Dict[str, Any]] = []
        lane_enemies: List[Dict[str, Any]] = []
        if my_lane is not None:
            for tp in teammates:
                if tp.get("player_slot") != player_slot and tp.get("lane") == my_lane:
                    hid = tp.get("hero_id") or 0
                    lane_allies.append({"hero_id": hid, "hero_cn": get_hero_cn(hid)})
            # Radiant lane 1 (bot) faces Dire lane 1 (bot); Radiant lane 3 (top) faces Dire lane 3 (top)
            # In OpenDota, `lane` is geographical: 1=Bottom, 2=Mid, 3=Top for BOTH teams!
            for ep in enemies:
                if ep.get("lane") == my_lane:
                    hid = ep.get("hero_id") or 0
                    lane_enemies.append({"hero_id": hid, "hero_cn": get_hero_cn(hid)})

        patch_id = match_detail.get("patch")
        patch_name = patches_map.get(patch_id, str(patch_id) if patch_id is not None else "")

        lobby_type = match_detail.get("lobby_type")
        if lobby_type is None and summary_fallback:
            lobby_type = summary_fallback.get("lobby_type")
        game_mode = match_detail.get("game_mode")
        if game_mode is None and summary_fallback:
            game_mode = summary_fallback.get("game_mode")

        party_size = me.get("party_size")
        if party_size is None and summary_fallback:
            party_size = summary_fallback.get("party_size")

        league_id = match_detail.get("leagueid") or 0
        league_obj = match_detail.get("league") or {}
        league_name = league_obj.get("name") or ""

        queue_cat, queue_label = classify_queue_category(lobby_type, game_mode, party_size, league_id)
        hero_variant = me.get("hero_variant")
        if hero_variant is None and summary_fallback:
            hero_variant = summary_fallback.get("hero_variant")
        facet_name = facets_map.get((hero_id, hero_variant), f"命石#{hero_variant}" if hero_variant else "7.42内置先天机制")

        avg_rank = match_detail.get("average_rank")
        if avg_rank is None and summary_fallback:
            avg_rank = summary_fallback.get("average_rank")

        start_time = match_detail.get("start_time") or 0
        record = {
            "match_id": match_detail["match_id"],
            "account_id": account_id,
            "start_time": start_time,
            "match_date": _ts_to_cst_str(start_time),
            "patch_id": patch_id,
            "patch_name": patch_name,
            "duration": match_detail.get("duration") or 0,
            "lobby_type": lobby_type,
            "lobby_name": LOBBY_CN_NAMES.get(lobby_type, f"房间#{lobby_type}"),
            "game_mode": game_mode,
            "game_mode_name": GAME_MODE_CN_NAMES.get(game_mode, f"模式#{game_mode}"),
            "league_id": league_id,
            "league_name": league_name,
            "party_size": party_size,
            "queue_category": queue_cat,
            "queue_label": queue_label,
            "is_radiant": is_radiant,
            "win": win,
            "hero_id": hero_id,
            "hero_name": hero_npc_name,
            "hero_cn_name": hero_cn,
            "hero_variant": hero_variant,
            "facet_name": facet_name,
            "player_slot": player_slot,
            "detected_role": detected_role,
            "lane": my_lane,
            "lane_role": me.get("lane_role"),
            "kills": kills,
            "deaths": deaths,
            "assists": assists,
            "kda_ratio": kda_ratio,
            "team_kills": team_kills,
            "team_deaths": team_deaths,
            "kill_participation": kp,
            "gold_per_min": me.get("gold_per_min") or 0,
            "xp_per_min": me.get("xp_per_min") or 0,
            "net_worth": me.get("net_worth") or me.get("total_gold") or 0,
            "last_hits": me.get("last_hits") or 0,
            "denies": me.get("denies") or 0,
            "hero_damage": hero_damage,
            "damage_share": damage_share,
            "tower_damage": me.get("tower_damage") or 0,
            "hero_healing": me.get("hero_healing") or 0,
            "stuns": round(float(me.get("stuns") or 0.0), 2),
            "obs_placed": me.get("obs_placed"),
            "sen_placed": me.get("sen_placed"),
            "obs_killed": me.get("observer_kills") if me.get("observer_kills") is not None else me.get("obs_killed"),
            "sen_killed": me.get("sentry_kills") if me.get("sentry_kills") is not None else me.get("sen_killed"),
            "camps_stacked": me.get("camps_stacked"),
            "rune_pickups": me.get("rune_pickups"),
            "teamfight_participation": me.get("teamfight_participation"),
            "lh_at_10": lh_at_10,
            "dn_at_10": dn_at_10,
            "gold_at_10": gold_at_10,
            "xp_at_10": xp_at_10,
            "lane_efficiency": lane_eff,
            "deaths_before_10": deaths_before_10,
            "deaths_10_to_25": deaths_10_to_25,
            "deaths_after_25": deaths_after_25,
            "boots_item": boots_item,
            "boots_time_sec": boots_time_sec,
            "first_core_item": first_core_item,
            "first_core_time_sec": first_core_time_sec,
            "shard_time_sec": shard_time_sec,
            "final_items_json": json.dumps(final_items, ensure_ascii=False),
            "purchase_timings_json": json.dumps(key_timings, ensure_ascii=False),
            "benchmarks_json": json.dumps(me.get("benchmarks") or {}, ensure_ascii=False),
            "lane_allies_json": json.dumps(lane_allies, ensure_ascii=False),
            "lane_enemies_json": json.dumps(lane_enemies, ensure_ascii=False),
            "deaths_detail_json": json.dumps(my_deaths_detail, ensure_ascii=False),
            "average_rank": avg_rank,
            "is_parsed": is_parsed,
            "synced_at": datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"),
        }

        cols = list(record.keys())
        placeholders = ", ".join(f":{c}" for c in cols)
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "match_id")
        sql = f"""
            INSERT INTO matches ({', '.join(cols)})
            VALUES ({placeholders})
            ON CONFLICT(match_id) DO UPDATE SET {updates}
        """
        with self._connect() as conn:
            conn.execute(sql, record)
        return record

    def get_matches(
        self,
        limit: Optional[int] = None,
        role: Optional[int] = None,
        hero_id: Optional[int] = None,
        patch_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = ["1=1"]
        params: List[Any] = []
        if role is not None:
            clauses.append("detected_role = ?")
            params.append(role)
        if hero_id is not None:
            clauses.append("hero_id = ?")
            params.append(hero_id)
        if patch_name is not None:
            clauses.append("patch_name = ?")
            params.append(patch_name)

        sql = f"SELECT * FROM matches WHERE {' AND '.join(clauses)} ORDER BY start_time DESC"
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def get_existing_match_ids(self) -> set[int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT match_id, is_parsed FROM matches").fetchall()
        return {int(r["match_id"]) for r in rows}

    def delete_matches(self, match_ids: List[int] | set[int]) -> int:
        ids = [int(x) for x in match_ids if x]
        if not ids:
            return 0
        q_marks = ", ".join("?" for _ in ids)
        deleted = 0
        with self._connect() as conn:
            cur = conn.execute(f"DELETE FROM matches WHERE match_id IN ({q_marks})", ids)
            deleted = cur.rowcount
            for extra_tbl in ("match_tactical_metrics", "pinned_matches"):
                tbl_exists = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (extra_tbl,)
                ).fetchone()
                if tbl_exists:
                    conn.execute(f"DELETE FROM {extra_tbl} WHERE match_id IN ({q_marks})", ids)
        return deleted

    def save_snapshot(self, snap: Dict[str, Any]) -> None:
        cols = list(snap.keys())
        placeholders = ", ".join(f":{c}" for c in cols)
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "snapshot_tag")
        sql = f"""
            INSERT INTO snapshots ({', '.join(cols)})
            VALUES ({placeholders})
            ON CONFLICT(snapshot_tag) DO UPDATE SET {updates}
        """
        with self._connect() as conn:
            conn.execute(sql, snap)

    def get_snapshots(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM snapshots ORDER BY snapshot_id ASC").fetchall()
        return [dict(r) for r in rows]

    def replace_or_upsert_goals(self, snapshot_tag: str, goals: List[Dict[str, Any]]) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM training_goals WHERE created_snapshot_tag = ?", (snapshot_tag,))
            for g in goals:
                row = {
                    "created_snapshot_tag": snapshot_tag,
                    "category": g["category"],
                    "metric_key": g["metric_key"],
                    "operator": g["operator"],
                    "baseline_value": g.get("baseline_value"),
                    "target_value": g.get("target_value"),
                    "current_value": g.get("current_value"),
                    "status": g.get("status", "pending"),
                    "description": g["description"],
                    "action_plan": g["action_plan"],
                    "updated_at": datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"),
                }
                cols = list(row.keys())
                conn.execute(
                    f"INSERT INTO training_goals ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})",
                    row,
                )

    def get_all_goals(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM training_goals ORDER BY goal_id ASC").fetchall()
        return [dict(r) for r in rows]

    def update_goal_progress(self, goal_id: int, current_value: float, status: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE training_goals SET current_value = ?, status = ?, updated_at = ? WHERE goal_id = ?",
                (current_value, status, datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"), goal_id),
            )

    def export_all(self, export_dir: Path | str = "data/exports") -> Dict[str, str]:
        out_dir = Path(export_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        matches = self.get_matches()
        snapshots = self.get_snapshots()
        goals = self.get_all_goals()

        csv_path = out_dir / "matches_history.csv"
        if matches:
            with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=list(matches[0].keys()))
                writer.writeheader()
                writer.writerows(matches)

        json_path = out_dir / "personal_ledger_backup.json"
        json_path.write_text(
            json.dumps(
                {
                    "exported_at": datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"),
                    "total_matches": len(matches),
                    "snapshots": snapshots,
                    "training_goals": goals,
                    "matches": matches,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return {"csv": str(csv_path), "json": str(json_path)}
