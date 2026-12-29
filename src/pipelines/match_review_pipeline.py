"""Single-Match Deep Coaching Pipeline (Module 6 `src/pipelines/match_review_pipeline.py`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from src.assemblers import DeepMatchReviewAssembler
from src.database import MatchRepository, RetentionPolicy
from src.features import FeatureBuilder, MatchFeatureBundle
from src.ingestion import DataTier, DemIngestor, OpenDotaIngestor
from src.opendota_client import OpenDotaClient
from src.strategies import MatchStrategyReport, StrategyRegistry


class SingleMatchReviewPipeline:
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
        self.assembler = DeepMatchReviewAssembler()

    def process_match(
        self,
        match_id: int,
        with_dem: bool = False,
        pin: bool = False,
        archetype_tag: str = "单局深度战术复盘",
        write_standalone_files: bool = True,
        out_dir: Path | str = "reports/matches",
    ) -> Tuple[MatchFeatureBundle, MatchStrategyReport, Dict[str, str]]:
        cached_fb = self.repo.load_feature_bundle(match_id)

        need_rebuild = (
            cached_fb is None
            or cached_fb.draft_profile is None
            or (with_dem and cached_fb.data_tier != DataTier.L3_DEM)
        )

        if need_rebuild:
            raw_bundle = self.od_ingestor.ingest_match(match_id, account_id=self.account_id)
            raw_bundle = self.dem_ingestor.enrich_bundle(
                raw_bundle,
                auto_download=with_dem,
                auto_setup_clarity=with_dem,
            )
            fb = self.feat_builder.build_features(raw_bundle, account_id=self.account_id)
            if fb is None:
                raise RuntimeError(f"在比赛 {match_id} 中未找到账号 {self.account_id} 的记录")
            self.repo.save_match_artifacts(raw_bundle, fb, pin=pin, pin_note=archetype_tag)
        else:
            fb = cached_fb
            if pin:
                self.repo.set_pinned(match_id, True, note=archetype_tag)

        strat_rep = self.strategies.evaluate_match(fb)
        self.repo.save_tactical_metrics(strat_rep.to_tactical_db_row(fb))

        paths: Dict[str, str] = {}
        if write_standalone_files:
            paths = self.assembler.save_standalone_match_files(
                fb, strat_rep, out_dir=out_dir, archetype_tag=archetype_tag
            )
        return fb, strat_rep, paths
