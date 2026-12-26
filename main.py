"""Thin CLI Dispatcher (Module 6 `main.py`).
Routes commands cleanly to `src/pipelines/` orchestrators across Modules 1..5.

Commands:
  python main.py sync [--limit 60] [--parse-recent] [--with-dem-top 4]
  python main.py report [--tag V2_baseline] [--with-dem] [--reset-goals]
  python main.py review --match <MATCH_ID> [--with-dem] [--pin]
  python main.py cleanup
  python main.py guide [--hero 119]
  python main.py compare [--from tagA --to tagB]
  python main.py export
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

from src.benchmark_manager import BenchmarkManager
from src.database import MatchRepository, RetentionPolicy
from src.pipelines import PeriodicReportPipeline, SingleMatchReviewPipeline, SyncPipeline


def load_profile(path: str = "config/profile.json") -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def build_repo(cfg: Dict[str, Any]) -> MatchRepository:
    ret = cfg.get("retention_policy", {})
    return MatchRepository(
        retention_policy=RetentionPolicy(
            keep_recent_full=int(ret.get("keep_recent_full", 10)),
            sample_every_n=int(ret.get("sample_every_n", 5)),
        )
    )


def cmd_sync(args: argparse.Namespace) -> None:
    cfg = load_profile()
    pipe = SyncPipeline(cfg, repo=build_repo(cfg))
    if args.offline_rebuild:
        out = pipe.materialize_local_features_and_tactics(with_dem_for_top_n=args.with_dem_top)
    else:
        out = pipe.run_online_sync(
            limit=args.limit,
            force=args.force,
            parse_recent=args.parse_recent,
            with_dem_top_n=args.with_dem_top,
        )
    print("[SyncPipeline 完成]", json.dumps(out, ensure_ascii=False, indent=2))


def cmd_report(args: argparse.Namespace) -> None:
    cfg = load_profile()
    pipe = PeriodicReportPipeline(cfg, repo=build_repo(cfg))
    paths = pipe.run(
        snapshot_tag=args.tag,
        limit=args.limit,
        reset_goals=args.reset_goals,
        with_dem_on_featured=args.with_dem,
    )
    print("[PeriodicReportPipeline 完成]", json.dumps(paths, ensure_ascii=False, indent=2))


def cmd_review(args: argparse.Namespace) -> None:
    cfg = load_profile()
    pipe = SingleMatchReviewPipeline(cfg, repo=build_repo(cfg))
    fb, rep, paths = pipe.process_match(
        match_id=int(args.match),
        with_dem=args.with_dem,
        pin=args.pin,
        write_standalone_files=True,
    )
    print(
        f"[SingleMatchReviewPipeline 完成] Match {fb.match_id} ({fb.hero_cn} | 数据等级: {fb.data_tier} | "
        f"高光 {len(rep.strengths)} 项 / 短板 {len(rep.weaknesses)} 项)"
    )
    print(json.dumps(paths, ensure_ascii=False, indent=2))


def cmd_cleanup(_: argparse.Namespace) -> None:
    cfg = load_profile()
    repo = build_repo(cfg)
    res = repo.enforce_retention()
    print(
        f"[RetentionPolicy 冷热清理完成] 保留明细场次: {len(res['kept'])} | 清理淘汰明细场次: {len(res['evicted'])}"
    )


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
        print(f"  先天机制: {g.get('recommended_facet')}")
        print(f"  主流加点: {g.get('skill_build')}")
        print(f"  出装路线: {g.get('item_progression_summary')}")
        print(f"  高分习惯: {g.get('high_mmr_habits')}\n")


def cmd_compare(args: argparse.Namespace) -> None:
    repo = build_repo(load_profile())
    snaps = repo.get_snapshots()
    if len(snaps) < 2:
        print("当前历史快照不足 2 个，已有快照:", [s["snapshot_tag"] for s in snaps])
        return
    s_from = next((s for s in snaps if s["snapshot_tag"] == args.from_tag), snaps[0])
    s_to = next((s for s in snaps if s["snapshot_tag"] == args.to_tag), snaps[-1])
    print(f"=== 阶段对比: [{s_from['snapshot_tag']}] -> [{s_to['snapshot_tag']}] ===")
    for label, k in (
        ("总胜率(%)", "win_rate"),
        ("4号位胜率(%)", "pos4_win_rate"),
        ("场均死亡", "avg_deaths"),
        ("参战率(%)", "avg_kp"),
        ("首件核心装(秒)", "avg_first_core_sec"),
        ("前10分钟死亡", "avg_deaths_before_10"),
        ("场均反眼", "avg_obs_killed"),
    ):
        v1, v2 = s_from.get(k), s_to.get(k)
        diff = f"({v2 - v1:+.2f})" if (v1 is not None and v2 is not None) else ""
        print(f"  {label}: {v1} -> {v2} {diff}")


def cmd_export(_: argparse.Namespace) -> None:
    repo = build_repo(load_profile())
    paths = repo.export_all()
    print("[长期备份导出完成]", json.dumps(paths, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="Dota 2 个人长期数据分析与 4 号位战术深度复盘系统 (V2 六模块版)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="增量同步对局、构建中间特征并执行冷热分层存储")
    p_sync.add_argument("--limit", type=int, default=None)
    p_sync.add_argument("--force", action="store_true")
    p_sync.add_argument("--parse-recent", action="store_true", help="请求 OpenDota 解析近期录像")
    p_sync.add_argument("--offline-rebuild", action="store_true", help="基于本地已缓存 JSON 重建 V2 特征与战术指标")
    p_sync.add_argument("--with-dem-top", type=int, default=0, help="自动下载并 Clarity 解析最近 N 场 .dem 原始录像")
    p_sync.set_defaults(func=cmd_sync)

    p_rep = sub.add_parser("report", help="生成 V2 交互式仪表盘、六阶段深度复盘报告与双向成长账本")
    p_rep.add_argument("--tag", type=str, default=None)
    p_rep.add_argument("--limit", type=int, default=None)
    p_rep.add_argument("--reset-goals", action="store_true")
    p_rep.add_argument("--with-dem", action="store_true", help="对精选代表局自动拉取并解析原生 .dem 录像")
    p_rep.set_defaults(func=cmd_report)

    p_rev = sub.add_parser("review", help="针对指定单场比赛输出独立万字级六阶段精讲报告")
    p_rev.add_argument("--match", type=int, required=True, help="目标比赛 Match ID")
    p_rev.add_argument("--with-dem", action="store_true", help="自动从本地 Steam 或官方 CDN 获取 .dem 执行帧级解析")
    p_rev.add_argument("--pin", action="store_true", help="将该局加入收藏保护，永久豁免冷热淘汰")
    p_rev.set_defaults(func=cmd_review)

    p_clean = sub.add_parser("cleanup", help="手动执行滑动窗口明细冷热淘汰策略")
    p_clean.set_defaults(func=cmd_cleanup)

    p_guide = sub.add_parser("guide", help="查看本地 7.42 版本高分 4 号位标杆模板")
    p_guide.add_argument("--hero", type=str, default=None)
    p_guide.set_defaults(func=cmd_guide)

    p_cmp = sub.add_parser("compare", help="对比两个历史周期快照的指标进步幅度")
    p_cmp.add_argument("--from", dest="from_tag", type=str, default=None)
    p_cmp.add_argument("--to", dest="to_tag", type=str, default=None)
    p_cmp.set_defaults(func=cmd_compare)

    p_exp = sub.add_parser("export", help="导出全量历史 CSV 与个人账本 JSON 长期备份")
    p_exp.set_defaults(func=cmd_export)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
