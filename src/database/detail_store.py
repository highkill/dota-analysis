"""Sliding-window local detail store (`data/detail_store/`, Git-ignored) in Module 5.
Stores rich `RawMatchBundle` & `MatchFeatureBundle` JSONs and enforces RetentionPolicy:
  - Keep full raw & intermediate details for the `keep_recent_full` (default 10) newest matches;
  - Beyond the newest 10, sample and keep 1 match every `sample_every_n` (default 5) matches;
  - Permanently exempt any match marked `pinned`.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from src.features.entities import MatchFeatureBundle
from src.ingestion.models import RawMatchBundle


@dataclass
class RetentionPolicy:
    keep_recent_full: int = 10
    sample_every_n: int = 5
    clean_dem_and_traces: bool = True

    def decide_kept_ids(
        self,
        ordered_match_ids_desc: List[int],
        pinned_ids: Set[int],
    ) -> Set[int]:
        """Return set of match_ids whose detailed bundles should be retained."""
        kept: Set[int] = set()
        for idx, mid in enumerate(ordered_match_ids_desc):
            if mid in pinned_ids:
                kept.add(mid)
            elif idx < self.keep_recent_full:
                kept.add(mid)
            elif self.sample_every_n > 0:
                older_offset = idx - self.keep_recent_full  # 0-based after recent window
                if (older_offset + 1) % self.sample_every_n == 0:
                    kept.add(mid)
        return kept


class DetailStore:
    def __init__(
        self,
        detail_dir: Path | str = "data/detail_store",
        replays_dir: Path | str = "data/replays",
        traces_dir: Path | str = "data/traces",
    ) -> None:
        self.detail_dir = Path(detail_dir)
        self.raw_bundle_dir = self.detail_dir / "raw_bundles"
        self.feat_bundle_dir = self.detail_dir / "feature_bundles"
        self.replays_dir = Path(replays_dir)
        self.traces_dir = Path(traces_dir)

        self.raw_bundle_dir.mkdir(parents=True, exist_ok=True)
        self.feat_bundle_dir.mkdir(parents=True, exist_ok=True)

    def _raw_path(self, match_id: int) -> Path:
        return self.raw_bundle_dir / f"{match_id}.raw.json"

    def _feat_path(self, match_id: int) -> Path:
        return self.feat_bundle_dir / f"{match_id}.feat.json"

    def save_raw_bundle(self, bundle: RawMatchBundle) -> Path:
        p = self._raw_path(bundle.match_id)
        p.write_text(json.dumps(bundle.to_dict(), ensure_ascii=False), encoding="utf-8")
        return p

    def load_raw_bundle(self, match_id: int) -> Optional[RawMatchBundle]:
        p = self._raw_path(match_id)
        if not p.exists():
            return None
        return RawMatchBundle.from_dict(json.loads(p.read_text(encoding="utf-8")))

    def save_feature_bundle(self, fb: MatchFeatureBundle) -> Path:
        p = self._feat_path(fb.match_id)
        p.write_text(json.dumps(fb.to_dict(), ensure_ascii=False), encoding="utf-8")
        return p

    def load_feature_bundle(self, match_id: int) -> Optional[MatchFeatureBundle]:
        p = self._feat_path(match_id)
        if not p.exists():
            return None
        return MatchFeatureBundle.from_dict(json.loads(p.read_text(encoding="utf-8")))

    def list_stored_feature_ids(self) -> Set[int]:
        out: Set[int] = set()
        for fp in self.feat_bundle_dir.glob("*.feat.json"):
            stem = fp.name.split(".")[0]
            if stem.isdigit():
                out.add(int(stem))
        return out

    def apply_retention(
        self,
        ordered_match_ids_desc: List[int],
        pinned_ids: Set[int],
        policy: RetentionPolicy,
    ) -> Dict[str, List[int]]:
        kept_set = policy.decide_kept_ids(ordered_match_ids_desc, pinned_ids)
        evicted: List[int] = []
        retained: List[int] = []

        # Collect all candidate IDs present on disk across detail_store / replays / traces
        disk_ids: Set[int] = set(ordered_match_ids_desc)
        for folder, suffix in (
            (self.raw_bundle_dir, ".raw.json"),
            (self.feat_bundle_dir, ".feat.json"),
            (self.replays_dir, ".dem"),
            (self.traces_dir, ".trace.json"),
        ):
            if folder.exists():
                for fp in folder.glob(f"*{suffix}"):
                    prefix = fp.name.split(".")[0]
                    if prefix.isdigit():
                        disk_ids.add(int(prefix))

        for mid in sorted(disk_ids, reverse=True):
            if mid in kept_set or mid in pinned_ids:
                retained.append(mid)
                continue
            removed_any = False
            for target_fp in (self._raw_path(mid), self._feat_path(mid)):
                if target_fp.exists():
                    target_fp.unlink(missing_ok=True)
                    removed_any = True
            if policy.clean_dem_and_traces:
                for extra_fp in (
                    self.replays_dir / f"{mid}.dem",
                    self.traces_dir / f"{mid}.trace.json",
                ):
                    if extra_fp.exists():
                        extra_fp.unlink(missing_ok=True)
                        removed_any = True
            if removed_any:
                evicted.append(mid)

        return {"kept": retained, "evicted": evicted}
