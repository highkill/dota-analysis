"""Unified Repository Facade (Module 5 `src/database/repository.py`).
Coordinates PermanentSQLiteStore (global long-term tracking) and DetailStore (hot/cold retention).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from src.database.detail_store import DetailStore, RetentionPolicy
from src.database.sqlite_store import PermanentSQLiteStore
from src.features.entities import MatchFeatureBundle
from src.ingestion.models import RawMatchBundle


class MatchRepository:
    def __init__(
        self,
        db_path: Path | str = "data/dota_history.db",
        detail_dir: Path | str = "data/detail_store",
        replays_dir: Path | str = "data/replays",
        traces_dir: Path | str = "data/traces",
        retention_policy: Optional[RetentionPolicy] = None,
    ) -> None:
        self.sqlite = PermanentSQLiteStore(db_path=db_path)
        self.details = DetailStore(
            detail_dir=detail_dir,
            replays_dir=replays_dir,
            traces_dir=traces_dir,
        )
        self.policy = retention_policy or RetentionPolicy(keep_recent_full=10, sample_every_n=5)

    def save_match_artifacts(
        self,
        raw_bundle: Optional[RawMatchBundle],
        feature_bundle: MatchFeatureBundle,
        pin: bool = False,
        pin_note: str = "",
        save_detail: bool = True,
    ) -> None:
        self.sqlite.upsert_from_feature_bundle(feature_bundle)
        if pin:
            self.sqlite.set_pinned(feature_bundle.match_id, True, note=pin_note)
        if save_detail:
            if raw_bundle is not None:
                self.details.save_raw_bundle(raw_bundle)
            self.details.save_feature_bundle(feature_bundle)

    def save_tactical_metrics(self, metrics_row: Dict[str, Any]) -> None:
        self.sqlite.upsert_tactical_metrics(metrics_row)

    def get_tactical_metrics(self, match_ids: Optional[List[int]] = None) -> Dict[int, Dict[str, Any]]:
        return self.sqlite.get_tactical_metrics(match_ids)

    def load_feature_bundle(self, match_id: int) -> Optional[MatchFeatureBundle]:
        return self.details.load_feature_bundle(match_id)

    def load_raw_bundle(self, match_id: int) -> Optional[RawMatchBundle]:
        return self.details.load_raw_bundle(match_id)

    def set_pinned(self, match_id: int, pinned: bool = True, note: str = "") -> None:
        self.sqlite.set_pinned(match_id, pinned=pinned, note=note)

    def get_pinned_ids(self) -> Set[int]:
        return self.sqlite.get_pinned_match_ids()

    def enforce_retention(self, policy: Optional[RetentionPolicy] = None) -> Dict[str, List[int]]:
        active_policy = policy or self.policy
        all_rows = self.sqlite.get_matches()
        ordered_desc = [int(r["match_id"]) for r in all_rows]
        pinned = self.sqlite.get_pinned_match_ids()
        return self.details.apply_retention(ordered_desc, pinned, active_policy)

    # Pass-through long-term tracking queries
    def get_matches(
        self,
        limit: Optional[int] = None,
        role: Optional[int] = None,
        hero_id: Optional[int] = None,
        patch_name: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        return self.sqlite.get_matches(limit=limit, role=role, hero_id=hero_id, patch_name=patch_name)

    def save_snapshot(self, snap: Dict[str, Any]) -> None:
        self.sqlite.save_snapshot(snap)

    def get_snapshots(self) -> List[Dict[str, Any]]:
        return self.sqlite.get_snapshots()

    def replace_or_upsert_goals(self, snapshot_tag: str, goals: List[Dict[str, Any]]) -> None:
        self.sqlite.replace_or_upsert_goals(snapshot_tag, goals)

    def get_all_goals(self) -> List[Dict[str, Any]]:
        return self.sqlite.get_all_goals()

    def update_goal_progress(self, goal_id: int, current_value: float, status: str) -> None:
        self.sqlite.update_goal_progress(goal_id, current_value, status)

    def export_all(self, export_dir: Path | str = "data/exports") -> Dict[str, str]:
        return self.sqlite.export_all(export_dir=export_dir)
