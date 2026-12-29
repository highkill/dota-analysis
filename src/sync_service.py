"""Incremental sync service connecting OpenDota API to local raw cache & SQLite warehouse."""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.opendota_client import OpenDotaClient
from src.storage import DotaStorage


EXCLUDED_GAME_MODES = {
    7,   # Diretide
    9,   # Greeviling
    11,  # Mid Only
    13,  # New Player Pool
    15,  # Custom / RPG
    18,  # Ability Draft
    19,  # Official Event (Crownfall / Frostivus / etc.)
    20,  # All Random Deathmatch
    21,  # 1v1 Solo Mid
    23,  # Turbo
}

EXCLUDED_LOBBY_TYPES = {
    4,   # Co-op with bots
    8,   # 1v1 Mid
}


def build_constants_context(client: OpenDotaClient) -> Dict[str, Any]:
    """Load and index OpenDota constants (patches, heroes, items, facets)."""
    patches_raw = client.get_constant("patch")
    heroes_raw = client.get_constant("heroes")
    items_raw = client.get_constant("items")
    hero_abilities_raw = client.get_constant("hero_abilities")

    patches_map: Dict[int, str] = {}
    if isinstance(patches_raw, list):
        for p in patches_raw:
            if "id" in p and "name" in p:
                patches_map[int(p["id"])] = str(p["name"])
    elif isinstance(patches_raw, dict):
        for k, p in patches_raw.items():
            pid = int(p.get("id", k))
            patches_map[pid] = str(p.get("name", pid))

    heroes_map: Dict[int, Dict[str, Any]] = {}
    npc_to_hero_id: Dict[str, int] = {}
    if isinstance(heroes_raw, dict):
        for _, h in heroes_raw.items():
            hid = int(h["id"])
            heroes_map[hid] = h
            if h.get("name"):
                npc_to_hero_id[h["name"]] = hid

    item_ids_map: Dict[int, str] = {}
    if isinstance(items_raw, dict):
        for ikey, iobj in items_raw.items():
            if isinstance(iobj, dict) and "id" in iobj:
                item_ids_map[int(iobj["id"])] = ikey

    # Build facets map: (hero_id, hero_variant_1_based) -> title
    # Note: In Dota 2 / OpenDota, hero_variant is 1-based index into hero_abilities[npc_name]['facets'] (or facet['id']+1)
    facets_map: Dict[tuple[int, int], str] = {}
    if isinstance(hero_abilities_raw, dict):
        for npc_name, hab in hero_abilities_raw.items():
            hid = npc_to_hero_id.get(npc_name)
            if not hid or not isinstance(hab, dict):
                continue
            facets = hab.get("facets") or []
            for idx, fobj in enumerate(facets):
                if not isinstance(fobj, dict):
                    continue
                title = fobj.get("title") or fobj.get("name") or f"Facet {idx + 1}"
                # OpenDota hero_variant is 1-indexed position in facets array (unless deprecated facets shift it)
                facets_map[(hid, idx + 1)] = title
                if "id" in fobj and (hid, int(fobj["id"]) + 1) not in facets_map:
                    facets_map[(hid, int(fobj["id"]) + 1)] = title

    return {
        "patches_map": patches_map,
        "heroes_map": heroes_map,
        "items_raw": items_raw,
        "item_ids_map": item_ids_map,
        "hero_abilities_raw": hero_abilities_raw,
        "facets_map": facets_map,
    }


def is_valid_competitive_match(
    m: Dict[str, Any],
    min_duration: int = 600,
    excluded_match_ids: Optional[set[int]] = None,
) -> tuple[bool, str]:
    """Filter out manually excluded matches, RPG, events, turbo, bots, and early remake games (<10 min)."""
    mid = m.get("match_id")
    if excluded_match_ids and mid is not None and int(mid) in excluded_match_ids:
        return False, f"excluded_match_id:{mid}"

    gm = m.get("game_mode")
    lt = m.get("lobby_type")
    dur = m.get("duration") or 0

    if gm in EXCLUDED_GAME_MODES:
        return False, f"excluded_game_mode:{gm}"
    if lt in EXCLUDED_LOBBY_TYPES:
        return False, f"excluded_lobby_type:{lt}"
    if dur < min_duration:
        return False, f"short_duration:{dur}s"
    return True, "valid"


def sync_player_data(
    profile_cfg: Dict[str, Any],
    client: Optional[OpenDotaClient] = None,
    storage: Optional[DotaStorage] = None,
    target_count: Optional[int] = None,
    force_refresh_details: bool = False,
) -> Dict[str, Any]:
    """Run incremental or initial sync for the configured player."""
    client = client or OpenDotaClient()
    storage = storage or DotaStorage()

    account_id = int(profile_cfg["account_id"])
    lookback = target_count or int(profile_cfg.get("initial_lookback_matches", 60))
    m_filter = profile_cfg.get("match_filter", {})
    min_dur = int(m_filter.get("min_duration_seconds", 600))
    excl_ids = {int(x) for x in m_filter.get("excluded_match_ids", []) if x}
    if excl_ids:
        purged = storage.delete_matches(excl_ids)
        if purged:
            print(f"      已从本地数据库清理用户指定忽略对局 {purged} 场: {sorted(excl_ids)}")

    print(f"[1/5] 正在加载 Dota 2 最新版本常量表 (Patches / Heroes / Items / Facets)...")
    constants_ctx = build_constants_context(client)
    latest_patch = max(constants_ctx["patches_map"].items(), key=lambda kv: kv[0])[1] if constants_ctx["patches_map"] else "unknown"
    print(f"      当前最新客户端版本号: {latest_patch}")

    print(f"[2/5] 正在获取玩家档案 (Account ID: {account_id})...")
    player_profile = client.get_player_profile(account_id, force_refresh=True)
    persona_name = (player_profile.get("profile") or {}).get("personaname", str(account_id))
    rank_tier = player_profile.get("rank_tier")
    print(f"      玩家昵称: {persona_name} | OpenDota rank_tier: {rank_tier}")

    # Pull enough raw matches (e.g. 220) with significant=0 so even if user played RPG/Turbo/Events, we get 60 valid matches
    fetch_limit = max(220, lookback * 3)
    print(f"[3/5] 正在拉取原始历史列表 (significant=0, limit={fetch_limit})...")
    raw_matches = client.get_player_matches(account_id, limit=fetch_limit, significant=0)
    print(f"      共返回原始记录 {len(raw_matches)} 场，开始过滤 RPG / 活动 / 加速模式...")

    valid_summaries: List[Dict[str, Any]] = []
    skipped_reasons: Counter[str] = Counter()
    for m in raw_matches:
        ok, reason = is_valid_competitive_match(m, min_duration=min_dur, excluded_match_ids=excl_ids)
        if ok:
            valid_summaries.append(m)
            if len(valid_summaries) >= lookback:
                break
        else:
            skipped_reasons[reason] += 1

    print(f"      筛选出最近 {len(valid_summaries)} 场有效对局 | 过滤统计: {dict(skipped_reasons)}")

    print(f"[4/5] 正在逐场同步详细对局数据并写入 SQLite 长期库...")
    synced_records: List[Dict[str, Any]] = []
    parsed_count = 0
    for idx, m_sum in enumerate(valid_summaries, start=1):
        mid = int(m_sum["match_id"])
        detail = client.get_match_detail(mid, force_refresh=force_refresh_details)
        rec = storage.upsert_match_from_detail(
            account_id=account_id,
            match_detail=detail,
            summary_fallback=m_sum,
            constants_ctx=constants_ctx,
        )
        if rec:
            synced_records.append(rec)
            if rec.get("is_parsed"):
                parsed_count += 1
        if idx % 10 == 0 or idx == len(valid_summaries):
            print(f"      进度: {idx}/{len(valid_summaries)} (已含详细解析 Parse 场次: {parsed_count})")

    # Fetch benchmarks & item popularity for benchmark heroes + user's top played heroes
    hero_counts = Counter(r["hero_id"] for r in synced_records if r.get("hero_id"))
    benchmark_hero_ids = {int(h["hero_id"]) for h in profile_cfg.get("benchmark_heroes", [])}
    top_played_ids = {hid for hid, _ in hero_counts.most_common(8)}
    target_hero_ids = sorted(benchmark_hero_ids | top_played_ids)

    print(f"[5/5] 正在同步核心英雄百分位基准与出装热度 (共 {len(target_hero_ids)} 个英雄)...")
    for hid in target_hero_ids:
        client.get_hero_benchmarks(hid)
        client.get_hero_item_popularity(hid)

    return {
        "persona_name": persona_name,
        "rank_tier": rank_tier,
        "latest_patch": latest_patch,
        "total_synced": len(synced_records),
        "parsed_count": parsed_count,
        "skipped_reasons": dict(skipped_reasons),
    }


def request_and_refresh_recent_parses(
    profile_cfg: Dict[str, Any],
    client: Optional[OpenDotaClient] = None,
    storage: Optional[DotaStorage] = None,
    days_window: int = 12,
    wait_seconds: int = 40,
) -> Dict[str, Any]:
    """Request OpenDota replay parsing for recent unparsed matches, wait for workers, and re-upsert all cached matches."""
    client = client or OpenDotaClient()
    storage = storage or DotaStorage()
    account_id = int(profile_cfg["account_id"])
    excl_ids = {int(x) for x in profile_cfg.get("match_filter", {}).get("excluded_match_ids", []) if x}
    if excl_ids:
        storage.delete_matches(excl_ids)
    constants_ctx = build_constants_context(client)

    matches = storage.get_matches()
    cutoff = int(time.time()) - days_window * 86400
    targets = [m["match_id"] for m in matches if not m.get("is_parsed") and (m.get("start_time") or 0) >= cutoff]

    print(f"发现近 {days_window} 天内未深度解析对局 {len(targets)} 场，正在向 OpenDota 提交录像解析请求...")
    for mid in targets:
        res = client.request_parse(int(mid))
        job_id = (res.get("job") or {}).get("jobId") if isinstance(res, dict) else None
        print(f"  已请求解析 Match {mid} (jobId={job_id})")

    if targets and wait_seconds > 0:
        print(f"等待 {wait_seconds} 秒以便 OpenDota 解析器完成录像处理...")
        time.sleep(wait_seconds)

    newly_parsed = 0
    for mid in targets:
        detail = client.get_match_detail(int(mid), force_refresh=True)
        rec = storage.upsert_match_from_detail(account_id, detail, constants_ctx=constants_ctx)
        if rec and rec.get("is_parsed"):
            newly_parsed += 1

    # Also re-upsert all cached raw matches so updated item/role mappings apply uniformly
    raw_matches_file = client.raw_dir / "players" / f"{account_id}_matches_raw.json"
    fallback_by_id: Dict[int, Dict[str, Any]] = {}
    if raw_matches_file.exists():
        for rm in json.loads(raw_matches_file.read_text(encoding="utf-8")):
            fallback_by_id[int(rm["match_id"])] = rm

    total_parsed = 0
    for m in storage.get_matches():
        mid = int(m["match_id"])
        cpath = client.raw_dir / "matches" / f"{mid}.json"
        if cpath.exists():
            detail = json.loads(cpath.read_text(encoding="utf-8"))
            rec = storage.upsert_match_from_detail(
                account_id, detail, summary_fallback=fallback_by_id.get(mid), constants_ctx=constants_ctx
            )
            if rec and rec.get("is_parsed"):
                total_parsed += 1

    return {
        "requested_count": len(targets),
        "newly_parsed": newly_parsed,
        "total_parsed_in_db": total_parsed,
    }


if __name__ == "__main__":
    import sys
    cfg = json.loads(Path("config/profile.json").read_text(encoding="utf-8"))
    if "--parse-recent" in sys.argv:
        out = request_and_refresh_recent_parses(cfg)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        summary = sync_player_data(cfg)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
