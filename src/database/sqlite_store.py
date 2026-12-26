"""Permanent lightweight SQLite store (`data/dota_history.db`, Git-tracked) in Module 5.
Extends existing schema backward-compatibly with `match_tactical_metrics` and `pinned_matches`.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from src.features.entities import MatchFeatureBundle
from src.storage import DotaStorage

CST = timezone(timedelta(hours=8))


class PermanentSQLiteStore(DotaStorage):
    def __init__(self, db_path: Path | str = "data/dota_history.db") -> None:
        super().__init__(db_path)
        self._init_v2_tables()

    def _init_v2_tables(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS pinned_matches (
                    match_id INTEGER PRIMARY KEY,
                    note TEXT,
                    pinned_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS match_tactical_metrics (
                    match_id INTEGER PRIMARY KEY,
                    data_tier TEXT NOT NULL,
                    laning_score INTEGER,
                    rotation_score INTEGER,
                    ahead_score INTEGER,
                    even_score INTEGER,
                    deficit_score INTEGER,
                    dark_vision_score INTEGER,
                    teamfight_score INTEGER,
                    avg_obs_lifespan_sec REAL,
                    early_dewarded_obs_count INTEGER,
                    first_death_in_fight_count INTEGER,
                    isolated_pickoff_deaths INTEGER,
                    idle_wander_minutes INTEGER,
                    farm_wave_minutes INTEGER,
                    lotus_count INTEGER,
                    wisdom_7m_secured INTEGER,
                    watcher_captures INTEGER,
                    smoke_uses INTEGER,
                    strengths_summary_json TEXT,
                    weaknesses_summary_json TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def upsert_from_feature_bundle(self, fb: MatchFeatureBundle) -> None:
        """Upsert scalar scoreboard & summary columns into `matches` directly from `MatchFeatureBundle`."""
        lh10 = fb.laning.lh_at_10 if fb.laning else None
        dn10 = fb.laning.dn_at_10 if fb.laning else None
        g10 = fb.laning.gold_at_10 if fb.laning else None
        x10 = fb.laning.xp_at_10 if fb.laning else None
        d_b10 = len([d for d in fb.deaths_list if d.time_sec < 600]) if fb.data_tier != "L1_BASIC" else None
        d_10_25 = len([d for d in fb.deaths_list if 600 <= d.time_sec < 1500]) if fb.data_tier != "L1_BASIC" else None
        d_a25 = len([d for d in fb.deaths_list if d.time_sec >= 1500]) if fb.data_tier != "L1_BASIC" else None

        boots_item = None
        boots_sec = fb.laning.upgraded_boots_sec if fb.laning else None
        for kt in fb.key_item_timings:
            if "boots" in kt["item"]:
                boots_item = kt["item"]
                break

        record = {
            "match_id": fb.match_id,
            "account_id": fb.account_id,
            "start_time": fb.start_time,
            "match_date": fb.match_date,
            "patch_id": None,
            "patch_name": fb.patch_name,
            "duration": fb.duration_sec,
            "lobby_type": None,
            "lobby_name": fb.queue_label,
            "game_mode": None,
            "game_mode_name": "",
            "league_id": 1 if fb.league_name else 0,
            "league_name": fb.league_name,
            "party_size": None,
            "queue_category": fb.queue_category,
            "queue_label": fb.queue_label,
            "is_radiant": 1 if fb.is_radiant else 0,
            "win": 1 if fb.win else 0,
            "hero_id": fb.hero_id,
            "hero_name": fb.hero_npc,
            "hero_cn_name": fb.hero_cn,
            "hero_variant": 0,
            "facet_name": fb.facet_name,
            "player_slot": 0 if fb.is_radiant else 128,
            "detected_role": fb.detected_role,
            "lane": fb.laning.my_lane if fb.laning else None,
            "lane_role": 3 if (fb.laning and fb.laning.is_offlane) else None,
            "kills": fb.kills,
            "deaths": fb.deaths,
            "assists": fb.assists,
            "kda_ratio": fb.kda_ratio,
            "team_kills": fb.team_kills,
            "team_deaths": 0,
            "kill_participation": fb.kill_participation,
            "gold_per_min": fb.gold_per_min,
            "xp_per_min": fb.xp_per_min,
            "net_worth": fb.net_worth,
            "last_hits": fb.last_hits,
            "denies": fb.denies,
            "hero_damage": fb.hero_damage,
            "damage_share": fb.damage_share,
            "tower_damage": fb.tower_damage,
            "hero_healing": fb.hero_healing,
            "stuns": fb.stuns_sec,
            "obs_placed": fb.obs_placed,
            "sen_placed": fb.sen_placed,
            "obs_killed": fb.obs_killed,
            "sen_killed": fb.sen_killed,
            "camps_stacked": fb.camps_stacked,
            "rune_pickups": len(fb.rotation.river_runes_12m) if fb.rotation else None,
            "teamfight_participation": fb.teamfight_participation,
            "lh_at_10": lh10,
            "dn_at_10": dn10,
            "gold_at_10": g10,
            "xp_at_10": x10,
            "lane_efficiency": None,
            "deaths_before_10": d_b10,
            "deaths_10_to_25": d_10_25,
            "deaths_after_25": d_a25,
            "boots_item": boots_item,
            "boots_time_sec": boots_sec,
            "first_core_item": fb.first_core_item,
            "first_core_time_sec": fb.first_core_time_sec,
            "shard_time_sec": fb.shard_time_sec,
            "final_items_json": json.dumps(fb.final_items, ensure_ascii=False),
            "purchase_timings_json": json.dumps(fb.key_item_timings, ensure_ascii=False),
            "benchmarks_json": json.dumps(fb.benchmarks, ensure_ascii=False),
            "lane_allies_json": json.dumps(
                [{"hero_cn": cn} for cn in (fb.laning.ally_heroes_cn if fb.laning else [])],
                ensure_ascii=False,
            ),
            "lane_enemies_json": json.dumps(
                [{"hero_cn": cn} for cn in (fb.laning.enemy_heroes_cn if fb.laning else [])],
                ensure_ascii=False,
            ),
            "deaths_detail_json": json.dumps(
                [{"time": d.time_sec, "killer_cn": d.killer_cn} for d in fb.deaths_list],
                ensure_ascii=False,
            ),
            "average_rank": None,
            "is_parsed": 1 if fb.data_tier in ("L2_PARSED", "L3_DEM") else 0,
            "synced_at": datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"),
        }

        cols = list(record.keys())
        placeholders = ", ".join(f":{c}" for c in cols)
        # Do not overwrite existing lobby_type / game_mode / patch_id if None
        preserve_if_null = {"patch_id", "lobby_type", "game_mode", "party_size", "average_rank"}
        updates = ", ".join(
            (f"{c}=COALESCE(excluded.{c}, matches.{c})" if c in preserve_if_null else f"{c}=excluded.{c}")
            for c in cols
            if c != "match_id"
        )
        sql = f"""
            INSERT INTO matches ({', '.join(cols)})
            VALUES ({placeholders})
            ON CONFLICT(match_id) DO UPDATE SET {updates}
        """
        with self._connect() as conn:
            conn.execute(sql, record)

    def upsert_tactical_metrics(self, row: Dict[str, Any]) -> None:
        payload = dict(row)
        payload["updated_at"] = datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S")
        cols = list(payload.keys())
        placeholders = ", ".join(f":{c}" for c in cols)
        updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != "match_id")
        sql = f"""
            INSERT INTO match_tactical_metrics ({', '.join(cols)})
            VALUES ({placeholders})
            ON CONFLICT(match_id) DO UPDATE SET {updates}
        """
        with self._connect() as conn:
            conn.execute(sql, payload)

    def get_tactical_metrics(self, match_ids: Optional[List[int]] = None) -> Dict[int, Dict[str, Any]]:
        with self._connect() as conn:
            if match_ids:
                q_marks = ", ".join("?" for _ in match_ids)
                rows = conn.execute(
                    f"SELECT * FROM match_tactical_metrics WHERE match_id IN ({q_marks})",
                    match_ids,
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM match_tactical_metrics").fetchall()
        return {int(r["match_id"]): dict(r) for r in rows}

    def set_pinned(self, match_id: int, pinned: bool = True, note: str = "") -> None:
        with self._connect() as conn:
            if pinned:
                conn.execute(
                    """
                    INSERT INTO pinned_matches (match_id, note, pinned_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(match_id) DO UPDATE SET note=excluded.note, pinned_at=excluded.pinned_at
                    """,
                    (match_id, note, datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S")),
                )
            else:
                conn.execute("DELETE FROM pinned_matches WHERE match_id = ?", (match_id,))

    def get_pinned_match_ids(self) -> Set[int]:
        with self._connect() as conn:
            rows = conn.execute("SELECT match_id FROM pinned_matches").fetchall()
        return {int(r["match_id"]) for r in rows}
