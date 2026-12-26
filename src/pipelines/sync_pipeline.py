"""Sync & Feature Materialization Pipeline (Module 6 `src/pipelines/sync_pipeline.py`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

from src.database import MatchRepository, RetentionPolicy
from src.features import FeatureBuilder
from src.ingestion import DataTier, DemIngestor, OpenDotaIngestor
from src.opendota_client import OpenDotaClient
from src.strategies import StrategyRegistry
from src.sync_service import request_and_refresh_recent_parses, sync_player_data


class SyncPipeline:
    def __init__(
        self,
        profile_cfg: Dict[str, Any],
        repo: Optional[MatchRepository] = None,
        client: Optional[OpenDotaClient] = None,
    ) -> None:
        self.cfg = profile_cfg
        self.account_id = int(profile_cfg["account_id"])
        ret_cfg = profile_cfg.get("retention_policy", {})
        macro_cfg = profile_cfg.get("macro_thresholds", {})

        self.client = client or OpenDotaClient()
        self.repo = repo or MatchRepository(
            retention_policy=RetentionPolicy(
                keep_recent_full=int(ret_cfg.get("keep_recent_full", 10)),
                sample_every_n=int(ret_cfg.get("sample_every_n", 5)),
            )
        )
        self.od_ingestor = OpenDotaIngestor(client=self.client)
        self.dem_ingestor = DemIngestor(
            steam_replays_dirs=profile_cfg.get("steam_replays_dirs", [])
        )
        self.feat_builder = FeatureBuilder(
            ahead_threshold=int(macro_cfg.get("ahead_gold_lead", 3000)),
            deficit_threshold=int(macro_cfg.get("deficit_gold_behind", -3000)),
        )
        self.strategies = StrategyRegistry()

    def materialize_local_features_and_tactics(
        self,
        with_dem_for_top_n: int = 0,
    ) -> Dict[str, Any]:
        """Convert cached raw OpenDota match JSONs (and optional top-N `.dem` replays)
        into permanent tactical SQLite metrics + retention-managed detail bundles.
        """
        raw_matches_list_fp = self.client.raw_dir / "players" / f"{self.account_id}_matches_raw.json"
        fallback_by_id: Dict[int, Dict[str, Any]] = {}
        if raw_matches_list_fp.exists():
            for rm in json.loads(raw_matches_list_fp.read_text(encoding="utf-8")):
                fallback_by_id[int(rm["match_id"])] = rm

        all_rows = self.repo.get_matches()
        ordered_ids = [int(r["match_id"]) for r in all_rows]
        kept_target_ids = self.repo.policy.decide_kept_ids(ordered_ids, self.repo.get_pinned_ids())

        evaluated_tactical = 0
        l3_count = 0
        dem_candidates_tried = 0

        for idx, mid in enumerate(ordered_ids):
            raw_fp = self.client.raw_dir / "matches" / f"{mid}.json"
            if not raw_fp.exists():
                continue
            detail = json.loads(raw_fp.read_text(encoding="utf-8"))
            raw_bundle = self.od_ingestor.normalize_match_json(
                detail,
                summary_fallback=fallback_by_id.get(mid),
                account_id_for_fallback=self.account_id,
            )

            try_dem = False
            if with_dem_for_top_n > 0 and dem_candidates_tried < with_dem_for_top_n and raw_bundle.replay_url:
                try_dem = True
                dem_candidates_tried += 1

            raw_bundle = self.dem_ingestor.enrich_bundle(
                raw_bundle,
                auto_download=try_dem,
                auto_setup_clarity=try_dem,
            )
            if raw_bundle.data_tier == DataTier.L3_DEM:
                l3_count += 1

            fb = self.feat_builder.build_features(raw_bundle, account_id=self.account_id)
            if fb is None:
                continue

            should_keep_detail = (mid in kept_target_ids) or (raw_bundle.data_tier == DataTier.L3_DEM)
            self.repo.save_match_artifacts(
                raw_bundle, fb, save_detail=should_keep_detail
            )
            if fb.data_tier in (DataTier.L2_PARSED, DataTier.L3_DEM):
                rep = self.strategies.evaluate_match(fb)
                self.repo.save_tactical_metrics(rep.to_tactical_db_row(fb))
                evaluated_tactical += 1

        ret_res = self.repo.enforce_retention()
        return {
            "total_matches_in_db": len(ordered_ids),
            "deep_tactical_evaluated": evaluated_tactical,
            "l3_dem_count": l3_count,
            "detail_kept_count": len(ret_res["kept"]),
            "detail_evicted_count": len(ret_res["evicted"]),
        }

    def run_online_sync(
        self,
        limit: Optional[int] = None,
        force: bool = False,
        parse_recent: bool = False,
        with_dem_top_n: int = 0,
    ) -> Dict[str, Any]:
        if parse_recent:
            res = request_and_refresh_recent_parses(
                self.cfg, client=self.client, storage=self.repo.sqlite
            )
        else:
            res = sync_player_data(
                self.cfg,
                client=self.client,
                storage=self.repo.sqlite,
                target_count=limit,
                force_refresh_details=force,
            )
        mat = self.materialize_local_features_and_tactics(with_dem_for_top_n=with_dem_top_n)
        return {"sync": res, "materialization": mat}
