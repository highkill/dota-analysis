"""Main CLI Entrypoint for Dota 2 Personal Analysis & Long-Term Coaching System.

Commands:
  python main.py sync [--limit 60]
  python main.py report [--tag baseline_60g] [--limit 60]
  python main.py guide [--hero 119]
  python main.py compare [--from tagA --to tagB]
  python main.py export
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict

from src.analyzer import DotaAnalyzer
from src.benchmark_manager import BenchmarkManager
from src.match_reviewer import MatchReviewer
from src.opendota_client import OpenDotaClient
from src.report_generator import ReportGenerator
from src.storage import DotaStorage
from src.sync_service import request_and_refresh_recent_parses, sync_player_data
from src.trend_tracker import (
    compare_halves,
    compute_rolling_series,
    evaluate_training_goal,
    segment_by_patch,
)

CST = timezone(timedelta(hours=8))


def load_profile(path: str = "config/profile.json") -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_cached_player_meta(account_id: int) -> Dict[str, Any]:
    prof_path = Path("data/raw/players") / f"{account_id}_profile.json"
    patch_path = Path("data/raw/constants/patch.json")
    persona = str(account_id)
    rank_tier = None
    if prof_path.exists():
        raw = json.loads(prof_path.read_text(encoding="utf-8"))
        persona = (raw.get("profile") or {}).get("personaname", persona)
        rank_tier = raw.get("rank_tier")
    latest_patch = "7.x"
    if patch_path.exists():
        praw = json.loads(patch_path.read_text(encoding="utf-8"))
        if isinstance(praw, list) and praw:
            latest_patch = praw[-1].get("name", latest_patch)
        elif isinstance(praw, dict) and praw:
            latest_patch = list(praw.values())[-1].get("name", latest_patch)
    return {
        "persona_name": persona,
        "rank_tier": rank_tier,
        "latest_patch": latest_patch,
    }


def cmd_sync(args: argparse.Namespace) -> None:
    cfg = load_profile()
    client = OpenDotaClient()
    storage = DotaStorage()
    if args.parse_recent:
        res = request_and_refresh_recent_parses(cfg, client=client, storage=storage)
        print("\n[录像解析刷新完成]", json.dumps(res, ensure_ascii=False, indent=2))
        return
    res = sync_player_data(
        cfg,
        client=client,
        storage=storage,
        target_count=args.limit,
        force_refresh_details=args.force,
    )
    print("\n[同步完成]", json.dumps(res, ensure_ascii=False, indent=2))


def cmd_report(args: argparse.Namespace) -> None:
    cfg = load_profile()
    storage = DotaStorage()
    bm = BenchmarkManager()
    analyzer = DotaAnalyzer(bm, cfg)
    reviewer = MatchReviewer(bm, cfg)
    reporter = ReportGenerator()

    limit = args.limit or int(cfg.get("initial_lookback_matches", 60))
    matches = storage.get_matches(limit=limit)
    if not matches:
        print("本地数据库中尚无对局记录，请先运行 `python main.py sync`。")
        sys.exit(1)

    analysis = analyzer.analyze(matches)
    pos4_matches = [m for m in matches if m.get("detected_role") == int(cfg.get("primary_role", 4))]
    trend_pool = pos4_matches if len(pos4_matches) >= 10 else matches

    rolling = compute_rolling_series(trend_pool, window=10)
    halves = compare_halves(trend_pool)
    patches = segment_by_patch(matches)
    reviews = reviewer.select_and_review(matches, max_reviews=5)

    date_tag = datetime.now(tz=CST).strftime("%Y-%m-%d")
    snapshot_tag = args.tag or f"{date_tag}_{len(matches)}g"

    # Evaluate existing goals if any, or initialize baseline goals
    existing_goals = storage.get_all_goals()
    metrics = analysis["metrics"]
    if existing_goals and not args.reset_goals:
        for g in existing_goals:
            mkey = g["metric_key"]
            cur_val = metrics.get(mkey)
            if cur_val is not None:
                st = evaluate_training_goal(
                    g["operator"],
                    float(g["baseline_value"]),
                    float(g["target_value"]),
                    float(cur_val),
                )
                storage.update_goal_progress(int(g["goal_id"]), float(cur_val), st)
        active_goals = storage.get_all_goals()
    else:
        storage.replace_or_upsert_goals(snapshot_tag, analysis["recommended_goals"])
        active_goals = storage.get_all_goals()

    # Save periodic snapshot to SQLite
    primary_patch = patches[0]["patch"] if patches else ""
    snap_record = {
        "snapshot_tag": snapshot_tag,
        "created_at": datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"),
        "from_match_id": matches[-1]["match_id"],
        "to_match_id": matches[0]["match_id"],
        "from_date": matches[-1]["match_date"],
        "to_date": matches[0]["match_date"],
        "match_count": analysis["match_count"],
        "primary_patch": primary_patch,
        "estimated_mmr": cfg.get("estimated_mmr"),
        "win_rate": analysis["win_rate"],
        "pos4_match_count": analysis["pos4_count"],
        "pos4_win_rate": analysis["pos4_win_rate"],
        "avg_kda": metrics.get("avg_kda"),
        "avg_deaths": metrics.get("avg_deaths"),
        "avg_kp": metrics.get("avg_kp_pct"),
        "avg_gpm": metrics.get("avg_gpm"),
        "avg_xpm": metrics.get("avg_xpm"),
        "avg_lh10": metrics.get("avg_lh10"),
        "avg_deaths_before_10": metrics.get("avg_deaths_before_10"),
        "avg_obs_placed": metrics.get("avg_obs_placed"),
        "avg_sen_placed": metrics.get("avg_sen_placed"),
        "avg_obs_killed": metrics.get("avg_obs_killed"),
        "avg_stuns": metrics.get("avg_stuns_sec"),
        "avg_hero_damage": None,
        "avg_camps_stacked": metrics.get("avg_camps_stacked"),
        "avg_first_core_sec": metrics.get("avg_first_core_sec"),
        "dimension_scores_json": json.dumps(analysis["dimension_scores"], ensure_ascii=False),
        "summary_notes": "; ".join(b["title"] for b in analysis.get("bottlenecks", [])[:3]),
    }
    storage.save_snapshot(snap_record)
    snapshots_history = storage.get_snapshots()
    player_meta = load_cached_player_meta(int(cfg["account_id"]))

    paths = reporter.generate_all(
        snapshot_tag=snapshot_tag,
        profile_cfg=cfg,
        player_meta=player_meta,
        analysis=analysis,
        rolling_series=rolling,
        halves_cmp=halves,
        patch_segments=patches,
        reviews=reviews,
        snapshots_history=snapshots_history,
        active_goals=active_goals,
    )
    print("[报告与长期账本已更新]")
    print(json.dumps(paths, ensure_ascii=False, indent=2))


def cmd_guide(args: argparse.Namespace) -> None:
    bm = BenchmarkManager()
    guides = bm.get_all_guides()
    if args.hero:
        q = str(args.hero).lower()
        guides = [
            g for g in guides
            if q in str(g.get("hero_id"))
            or q in g.get("cn_name", "").lower()
            or q in g.get("en_name", "").lower()
        ]
    for g in guides:
        print(f"=== {g.get('cn_name')} ({g.get('en_name')}) — {g.get('role_label')} [版本 {g.get('patch')}] ===")
        print(f"  推荐命石: {g.get('recommended_facet')} ({g.get('facet_reason')})")
        print(f"  主流加点: {g.get('skill_build')}")
        print(f"  出装路线: {g.get('item_progression_summary')}")
        print(f"  高分习惯: {g.get('high_mmr_habits')}\n")


def cmd_compare(args: argparse.Namespace) -> None:
    storage = DotaStorage()
    snaps = storage.get_snapshots()
    if len(snaps) < 2:
        print("当前历史快照不足 2 个，后续增量打完新比赛运行 `python main.py report --tag <新标签>` 后即可跨周期对比。")
        if snaps:
            print("已有快照:", snaps[0]["snapshot_tag"])
        return

    s_from = next((s for s in snaps if s["snapshot_tag"] == args.from_tag), snaps[0])
    s_to = next((s for s in snaps if s["snapshot_tag"] == args.to_tag), snaps[-1])
    print(f"=== 阶段对比: [{s_from['snapshot_tag']}] vs [{s_to['snapshot_tag']}] ===")
    fields = [
        ("总胜率(%)", "win_rate"),
        ("4号位胜率(%)", "pos4_win_rate"),
        ("场均死亡", "avg_deaths"),
        ("参战率(%)", "avg_kp"),
        ("首件核心装(秒)", "avg_first_core_sec"),
        ("前10分钟死亡", "avg_deaths_before_10"),
        ("场均反眼", "avg_obs_killed"),
    ]
    for label, k in fields:
        v1, v2 = s_from.get(k), s_to.get(k)
        diff = f"({v2 - v1:+.2f})" if (v1 is not None and v2 is not None) else ""
        print(f"  {label}: {v1} -> {v2} {diff}")


def cmd_export(_: argparse.Namespace) -> None:
    storage = DotaStorage()
    paths = storage.export_all()
    print("[长期备份导出完成]", json.dumps(paths, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Dota 2 个人长期数据分析与4号位冲分教练工具")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="增量拉取最新有效对局并写入本地 SQLite 长期库")
    p_sync.add_argument("--limit", type=int, default=None, help="回溯有效场次上限 (默认读取 config/profile.json)")
    p_sync.add_argument("--force", action="store_true", help="强制重新拉取已缓存的单局详情")
    p_sync.add_argument("--parse-recent", action="store_true", help="向 OpenDota 提交近期未解析对局的录像解析请求并刷新")
    p_sync.set_defaults(func=cmd_sync)

    p_rep = sub.add_parser("report", help="生成交互式 HTML 仪表盘、深度复盘报告并更新长期成长账本")
    p_rep.add_argument("--tag", type=str, default=None, help="自定义周期快照标签")
    p_rep.add_argument("--limit", type=int, default=None, help="纳入本次分析的最近场次数")
    p_rep.add_argument("--reset-goals", action="store_true", help="基于本期短板重新生成训练目标")
    p_rep.set_defaults(func=cmd_report)

    p_guide = sub.add_parser("guide", help="查看本地沉淀的高分段 4 号位版本标杆档案")
    p_guide.add_argument("--hero", type=str, default=None, help="按英雄名称或ID过滤")
    p_guide.set_defaults(func=cmd_guide)

    p_cmp = sub.add_parser("compare", help="对比两个历史周期快照的指标进步情况")
    p_cmp.add_argument("--from", dest="from_tag", type=str, default=None)
    p_cmp.add_argument("--to", dest="to_tag", type=str, default=None)
    p_cmp.set_defaults(func=cmd_compare)

    p_exp = sub.add_parser("export", help="导出全量历史对局 CSV 与个人成长账本 JSON 备份")
    p_exp.set_defaults(func=cmd_export)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
