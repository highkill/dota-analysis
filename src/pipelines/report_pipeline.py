"""Periodic Batch Report & Representative Deep-Review Selection Pipeline (Module 6 `src/pipelines/report_pipeline.py`)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.analyzer import DotaAnalyzer
from src.assemblers import V2ReportAssembler
from src.benchmark_manager import BenchmarkManager
from src.database import MatchRepository, RetentionPolicy
from src.features import MatchFeatureBundle
from src.opendota_client import OpenDotaClient
from src.pipelines.match_review_pipeline import SingleMatchReviewPipeline
from src.pipelines.sync_pipeline import SyncPipeline
from src.strategies import MatchStrategyReport, aggregate_global_strengths_and_tactical_summary
from src.trend_tracker import compare_halves, compute_rolling_series, evaluate_training_goal, segment_by_patch

CST = timezone(timedelta(hours=8))


def _load_player_meta(account_id: int) -> Dict[str, Any]:
    prof_path = Path("data/raw/players") / f"{account_id}_profile.json"
    patch_path = Path("data/raw/constants/patch.json")
    persona = str(account_id)
    rank_tier = None
    if prof_path.exists():
        raw = json.loads(prof_path.read_text(encoding="utf-8"))
        persona = (raw.get("profile") or {}).get("personaname", persona)
        rank_tier = raw.get("rank_tier")
    latest_patch = "7.42"
    if patch_path.exists():
        praw = json.loads(patch_path.read_text(encoding="utf-8"))
        if isinstance(praw, list) and praw:
            latest_patch = praw[-1].get("name", latest_patch)
        elif isinstance(praw, dict) and praw:
            latest_patch = list(praw.values())[-1].get("name", latest_patch)
    return {"persona_name": persona, "rank_tier": rank_tier, "latest_patch": latest_patch}


class PeriodicReportPipeline:
    def __init__(
        self,
        profile_cfg: Dict[str, Any],
        repo: Optional[MatchRepository] = None,
        client: Optional[OpenDotaClient] = None,
        reports_dir: Path | str = "reports",
        journal_dir: Path | str = "journal",
    ) -> None:
        self.cfg = profile_cfg
        self.account_id = int(profile_cfg["account_id"])
        ret_cfg = profile_cfg.get("retention_policy", {})
        self.client = client or OpenDotaClient()
        self.repo = repo or MatchRepository(
            retention_policy=RetentionPolicy(
                keep_recent_full=int(ret_cfg.get("keep_recent_full", 10)),
                sample_every_n=int(ret_cfg.get("sample_every_n", 5)),
            )
        )
        self.bm = BenchmarkManager()
        self.base_analyzer = DotaAnalyzer(self.bm, profile_cfg)
        self.single_reviewer = SingleMatchReviewPipeline(profile_cfg, repo=self.repo, client=self.client)
        self.sync_pipe = SyncPipeline(profile_cfg, repo=self.repo, client=self.client)
        self.assembler = V2ReportAssembler(reports_dir=reports_dir, journal_dir=journal_dir)

    def select_representative_matches(
        self,
        matches: List[Dict[str, Any]],
        max_count: int = 4,
    ) -> List[Tuple[str, int]]:
        """Select 3~4 highest-value parsed/L3 matches covering:
        1) High-participation painful loss / comeback throw
        2) Early/mid high-pressure loss (lane deficit / dark-map survival study)
        3) In-house Pro League showcase win
        4) Benchmark Pos-4 hero win/even battle
        """
        bench_ids = {int(h["hero_id"]) for h in self.cfg.get("benchmark_heroes", [])}
        recent_ids = {int(m["match_id"]) for m in matches[:12]}
        parsed_pool = [m for m in matches if m.get("is_parsed")]
        pool = parsed_pool if len(parsed_pool) >= 3 else matches

        chosen: List[Tuple[str, int]] = []
        used: set[int] = set()

        # 0. Honor user-requested / pinned featured matches first (even if unparsed on OpenDota, .dem L3 will parse them!)
        all_by_id = {int(m["match_id"]): m for m in matches}
        for pin_spec in self.cfg.get("match_filter", {}).get("pinned_featured_matches", []):
            pmid = int(pin_spec["match_id"])
            ptag = str(pin_spec.get("tag") or "指定重点对局深度复盘")
            if pmid in all_by_id and pmid not in used and len(chosen) < max_count:
                chosen.append((ptag, pmid))
                used.add(pmid)

        # 1. Painful loss (prioritize recent 12 games first, then benchmark hero, then duration)
        losses_good_kp = [
            m for m in pool
            if not m.get("win") and m.get("detected_role") in (4, 5) and (m.get("kill_participation") or 0) >= 0.48
        ]
        losses_good_kp.sort(
            key=lambda m: (
                (1 if int(m["match_id"]) in recent_ids else 0),
                (1 if m["hero_id"] in bench_ids else 0),
                m.get("duration", 0),
            ),
            reverse=True,
        )
        if losses_good_kp:
            m0 = losses_good_kp[0]
            chosen.append(("均势/长局惜败深度复盘", int(m0["match_id"])))
            used.add(int(m0["match_id"]))

        # 2. High-pressure laning / deficit loss (prioritize recent 12 games & distinct hero if possible)
        first_loss_hero = next((x["hero_id"] for x in matches if int(x["match_id"]) in used), -1)
        def_losses = [
            m for m in pool
            if not m.get("win") and int(m["match_id"]) not in used and (m.get("deaths") or 0) >= 8
        ]
        def_losses.sort(
            key=lambda m: (
                (1 if int(m["match_id"]) in recent_ids else 0),
                (1 if m["hero_id"] != first_loss_hero else 0),
                (2 if m["hero_id"] in bench_ids else 0),
                (m.get("deaths_before_10") or 0) * 3 + (m.get("deaths") or 0),
            ),
            reverse=True,
        )
        if def_losses:
            m1 = def_losses[0]
            chosen.append(("对线高压与逆风止损专场", int(m1["match_id"])))
            used.add(int(m1["match_id"]))

        # 3. In-house / Pro League high-discipline win (newest first)
        league_wins = [
            m for m in pool
            if m.get("win") and int(m["match_id"]) not in used and m.get("queue_category") == "inhouse_league"
        ]
        if league_wins:
            m2 = league_wins[0]
            chosen.append(("对黑联赛高光压制范本", int(m2["match_id"])))
            used.add(int(m2["match_id"]))

        # 4. Recent Benchmark Pos-4 hero win showcase
        seen_heroes = {
            next((x["hero_id"] for x in matches if int(x["match_id"]) == mid), -1)
            for _, mid in chosen
        }
        bench_wins = [
            m for m in pool
            if int(m["match_id"]) not in used and m["hero_id"] in bench_ids and m.get("win")
        ]
        bench_wins.sort(
            key=lambda m: (
                (1 if int(m["match_id"]) in recent_ids else 0),
                (1 if m["hero_id"] not in seen_heroes else 0),
                m.get("start_time", 0),
            ),
            reverse=True,
        )
        if bench_wins and len(chosen) < max_count:
            bw = bench_wins[0]
            chosen.append((f"标杆英雄【{bw.get('hero_cn_name')}】获胜实战对标", int(bw["match_id"])))
            used.add(int(bw["match_id"]))
            seen_heroes.add(bw["hero_id"])

        for m in pool:
            if len(chosen) >= max_count:
                break
            mid = int(m["match_id"])
            if mid not in used:
                chosen.append(("近期典型实战精讲", mid))
                used.add(mid)

        return chosen

    def run(
        self,
        snapshot_tag: Optional[str] = None,
        limit: Optional[int] = None,
        reset_goals: bool = False,
        with_dem_on_featured: bool = False,
    ) -> Dict[str, str]:
        excl_ids = {int(x) for x in self.cfg.get("match_filter", {}).get("excluded_match_ids", []) if x}
        if excl_ids:
            self.repo.sqlite.delete_matches(excl_ids)

        # Ensure local tactical metrics are materialized for existing raw matches
        tactical_existing = self.repo.get_tactical_metrics()
        if not tactical_existing:
            self.sync_pipe.materialize_local_features_and_tactics(with_dem_for_top_n=0)

        lim = limit or int(self.cfg.get("initial_lookback_matches", 60))
        matches = self.repo.get_matches(limit=lim)
        if not matches:
            raise RuntimeError("数据库中无有效对局，请先运行 `python main.py sync`。")

        # Process featured 4~5 deep review matches (optionally downloading & parsing native .dem!)
        selected_specs = self.select_representative_matches(matches, max_count=5)
        deep_reviews: List[Tuple[str, MatchFeatureBundle, MatchStrategyReport]] = []
        for tag_label, mid in selected_specs:
            fb, s_rep, _ = self.single_reviewer.process_match(
                mid,
                with_dem=with_dem_on_featured,
                pin=True,
                archetype_tag=tag_label,
                write_standalone_files=True,
                out_dir=self.assembler.matches_report_dir,
            )
            deep_reviews.append((tag_label, fb, s_rep))

        # Refresh matches from SQLite so any newly L3-backfilled match (e.g. CN cluster unparsed match) carries full parsed stats
        matches = self.repo.get_matches(limit=lim)

        base_analysis = self.base_analyzer.analyze(matches)
        tactical_rows = self.repo.get_tactical_metrics([int(m["match_id"]) for m in matches])
        enriched_analysis = aggregate_global_strengths_and_tactical_summary(
            matches, tactical_rows, base_analysis
        )

        pos4_matches = [m for m in matches if m.get("detected_role") == int(self.cfg.get("primary_role", 4))]
        trend_pool = pos4_matches if len(pos4_matches) >= 10 else matches
        rolling = compute_rolling_series(trend_pool, window=10)
        halves = compare_halves(trend_pool)
        patches = segment_by_patch(matches)

        date_tag = datetime.now(tz=CST).strftime("%Y-%m-%d")
        snap_tag = snapshot_tag or f"{date_tag}_v2_{len(matches)}g"

        # Goals management
        existing_goals = self.repo.get_all_goals()
        metrics = enriched_analysis["metrics"]
        if existing_goals and not reset_goals:
            for g in existing_goals:
                cur_v = metrics.get(g["metric_key"])
                if cur_v is not None:
                    st = evaluate_training_goal(
                        g["operator"], float(g["baseline_value"]), float(g["target_value"]), float(cur_v)
                    )
                    self.repo.update_goal_progress(int(g["goal_id"]), float(cur_v), st)
            active_goals = self.repo.get_all_goals()
        else:
            self.repo.replace_or_upsert_goals(snap_tag, enriched_analysis["recommended_goals"])
            active_goals = self.repo.get_all_goals()

        snap_record = {
            "snapshot_tag": snap_tag,
            "created_at": datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"),
            "from_match_id": matches[-1]["match_id"],
            "to_match_id": matches[0]["match_id"],
            "from_date": matches[-1]["match_date"],
            "to_date": matches[0]["match_date"],
            "match_count": enriched_analysis["match_count"],
            "primary_patch": patches[0]["patch"] if patches else "7.42",
            "estimated_mmr": self.cfg.get("estimated_mmr"),
            "win_rate": enriched_analysis["win_rate"],
            "pos4_match_count": enriched_analysis["pos4_count"],
            "pos4_win_rate": enriched_analysis["pos4_win_rate"],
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
            "dimension_scores_json": json.dumps(enriched_analysis["dimension_scores"], ensure_ascii=False),
            "summary_notes": "; ".join(b["title"] for b in enriched_analysis.get("bottlenecks", [])[:3]),
        }
        self.repo.save_snapshot(snap_record)

        self.repo.enforce_retention()
        player_meta = _load_player_meta(self.account_id)
        return self.assembler.render_all(
            snapshot_tag=snap_tag,
            profile_cfg=self.cfg,
            player_meta=player_meta,
            analysis=enriched_analysis,
            rolling_series=rolling,
            halves_cmp=halves,
            deep_reviews=deep_reviews,
            snapshots_history=self.repo.get_snapshots(),
            active_goals=active_goals,
        )
