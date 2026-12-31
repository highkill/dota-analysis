"""Native `.dem` replay locator, CDN downloader (`.dem.bz2`), and Clarity 5.2.1 trace runner (Module 1)."""

from __future__ import annotations

import bz2
import json
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests

from src.ingestion.models import DataTier, RawMatchBundle
from tools.clarity_extractor.setup_clarity import ensure_clarity_built, find_java_exe, OUT_JAR


class DemIngestor:
    def __init__(
        self,
        replays_dir: Path | str = "data/replays",
        traces_dir: Path | str = "data/traces",
        steam_replays_dirs: Optional[List[str]] = None,
    ) -> None:
        self.replays_dir = Path(replays_dir)
        self.traces_dir = Path(traces_dir)
        self.replays_dir.mkdir(parents=True, exist_ok=True)
        self.traces_dir.mkdir(parents=True, exist_ok=True)
        self.steam_replays_dirs = [Path(p) for p in (steam_replays_dirs or [])]

    def get_cached_trace_path(self, match_id: int) -> Path:
        return self.traces_dir / f"{match_id}.trace.json"

    def find_local_dem(self, match_id: int) -> Optional[Path]:
        """Check workspace `data/replays/` first, then local Steam Dota 2 `replays/` directories."""
        local_candidate = self.replays_dir / f"{match_id}.dem"
        if local_candidate.exists() and local_candidate.stat().st_size > 1024 * 100:
            return local_candidate
        for sdir in self.steam_replays_dirs:
            cand = sdir / f"{match_id}.dem"
            if cand.exists() and cand.stat().st_size > 1024 * 100:
                return cand
        return None

    def download_dem(self, match_id: int, replay_url: str, timeout_sec: int = 90) -> Optional[Path]:
        """Download and stream-decompress `.dem.bz2` from Valve or Perfect World CN CDN."""
        if not replay_url:
            return None
        dest = self.replays_dir / f"{match_id}.dem"
        if dest.exists() and dest.stat().st_size > 1024 * 100:
            return dest

        tmp_dest = self.replays_dir / f"{match_id}.dem.part"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) DotaPersonalCoach/2.0"
        }
        try:
            with requests.get(replay_url, headers=headers, stream=True, timeout=timeout_sec) as resp:
                if resp.status_code != 200:
                    return None
                first_chunk = True
                decompressor = None
                with tmp_dest.open("wb") as out_f:
                    for chunk in resp.iter_content(chunk_size=1024 * 256):
                        if not chunk:
                            continue
                        if first_chunk:
                            first_chunk = False
                            # Sniff actual stream magic bytes: 'BZh' = bzip2; 0x28 B5 2F FD = zstd (unpacked by Clarity JAR); 'PBDEMS2' = raw .dem
                            if chunk[:3] == b"BZh":
                                decompressor = bz2.BZ2Decompressor()
                        data = decompressor.decompress(chunk) if decompressor else chunk
                        if data:
                            out_f.write(data)
            if tmp_dest.exists() and tmp_dest.stat().st_size > 1024 * 100:
                tmp_dest.replace(dest)
                return dest
        except Exception:
            tmp_dest.unlink(missing_ok=True)
            return None
        return None

    def parse_dem_to_trace(
        self,
        match_id: int,
        dem_path: Path,
        auto_setup_clarity: bool = True,
        force_reparse: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Run Clarity 5.2.1 JAR against `dem_path` and return parsed trace dict."""
        trace_path = self.get_cached_trace_path(match_id)
        if trace_path.exists() and not force_reparse:
            cached = json.loads(trace_path.read_text(encoding="utf-8"))
            if int(cached.get("schema_version", 1)) >= 4:
                return cached

        jar_path = OUT_JAR
        if not jar_path.exists():
            if not auto_setup_clarity:
                return None
            jar_path = ensure_clarity_built()

        java_exe = find_java_exe()
        if java_exe is None:
            return None

        subprocess.run(
            [str(java_exe), "-Xmx1536m", "-jar", str(jar_path), str(dem_path), str(trace_path)],
            check=True,
            timeout=180,
        )
        if trace_path.exists():
            return json.loads(trace_path.read_text(encoding="utf-8"))
        return None

    def enrich_bundle(
        self,
        bundle: RawMatchBundle,
        auto_download: bool = False,
        auto_setup_clarity: bool = False,
    ) -> RawMatchBundle:
        """Attach L3 `.dem` tick stream, lane events & full combat events to `bundle` if available."""
        trace_path = self.get_cached_trace_path(bundle.match_id)
        trace_data: Optional[Dict[str, Any]] = None
        local_dem = self.find_local_dem(bundle.match_id)

        if trace_path.exists():
            try:
                trace_data = json.loads(trace_path.read_text(encoding="utf-8"))
            except Exception:
                trace_data = None
            # Auto-upgrade older trace to v4 (monotonic 4Hz sub-ticks, towers & auto-attacks) if local .dem is available
            if trace_data and int(trace_data.get("schema_version", 1)) < 4 and local_dem is not None:
                try:
                    upgraded = self.parse_dem_to_trace(
                        bundle.match_id, local_dem, auto_setup_clarity=auto_setup_clarity, force_reparse=True
                    )
                    if upgraded:
                        trace_data = upgraded
                except Exception:
                    pass
        else:
            dem_file = local_dem
            if dem_file is None and auto_download and bundle.replay_url:
                dem_file = self.download_dem(bundle.match_id, bundle.replay_url)
            if dem_file is not None:
                try:
                    trace_data = self.parse_dem_to_trace(
                        bundle.match_id, dem_file, auto_setup_clarity=auto_setup_clarity
                    )
                except Exception:
                    trace_data = None

        if trace_data and trace_data.get("tick_positions"):
            sv = int(trace_data.get("schema_version", 1))
            bundle.game_start_time = int(trace_data.get("game_start_time") or 90)
            bundle.tick_positions = dict(trace_data["tick_positions"])
            bundle.combat_sub_ticks = dict(trace_data.get("combat_sub_ticks") or {})
            bundle.combat_sub_tick_scale = 100.0 if sv >= 4 else 10.0
            bundle.dem_towers = list(trace_data.get("dem_towers") or [])
            bundle.dem_lane_events = list(trace_data.get("dem_lane_events") or [])
            bundle.dem_combat_events = list(trace_data.get("dem_combat_events") or [])
            bundle.data_tier = DataTier.L3_DEM
        return bundle
