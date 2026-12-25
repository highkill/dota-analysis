"""OpenDota API client with local JSON archive cache, rate limiting, and retries."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests


class OpenDotaClient:
    BASE_URL = "https://api.opendota.com/api"

    def __init__(
        self,
        raw_dir: Path | str = "data/raw",
        min_interval_sec: float = 1.05,
        timeout_sec: int = 25,
    ) -> None:
        self.raw_dir = Path(raw_dir)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        (self.raw_dir / "matches").mkdir(parents=True, exist_ok=True)
        (self.raw_dir / "constants").mkdir(parents=True, exist_ok=True)
        (self.raw_dir / "benchmarks").mkdir(parents=True, exist_ok=True)
        (self.raw_dir / "item_popularity").mkdir(parents=True, exist_ok=True)
        (self.raw_dir / "players").mkdir(parents=True, exist_ok=True)

        self.min_interval_sec = min_interval_sec
        self.timeout_sec = timeout_sec
        self._last_request_ts = 0.0

        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36 DotaPersonalCoach/1.0"
                ),
                "Accept": "application/json",
            }
        )

    def _throttle(self) -> None:
        elapsed = time.time() - self._last_request_ts
        if elapsed < self.min_interval_sec:
            time.sleep(self.min_interval_sec - elapsed)

    def _get(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        max_retries: int = 4,
    ) -> Any:
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        for attempt in range(max_retries):
            self._throttle()
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout_sec)
                self._last_request_ts = time.time()
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code in (429, 500, 502, 503, 504):
                    wait = (2 ** attempt) * 2.0
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
            except requests.RequestException:
                if attempt == max_retries - 1:
                    raise
                time.sleep((2 ** attempt) * 1.5)
        raise RuntimeError(f"Failed to fetch {url} after {max_retries} attempts")

    def _post(self, endpoint: str) -> Any:
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        self._throttle()
        resp = self.session.post(url, timeout=self.timeout_sec)
        self._last_request_ts = time.time()
        if resp.status_code in (200, 201):
            return resp.json()
        return {"status_code": resp.status_code}

    def get_constant(self, resource: str, force_refresh: bool = False) -> Any:
        cache_path = self.raw_dir / "constants" / f"{resource}.json"
        if cache_path.exists() and not force_refresh:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        data = self._get(f"constants/{resource}")
        cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def get_player_profile(self, account_id: int, force_refresh: bool = False) -> Dict[str, Any]:
        cache_path = self.raw_dir / "players" / f"{account_id}_profile.json"
        if cache_path.exists() and not force_refresh:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        data = self._get(f"players/{account_id}")
        cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def get_player_matches(
        self,
        account_id: int,
        limit: int = 180,
        significant: int = 0,
        save_snapshot: bool = True,
    ) -> List[Dict[str, Any]]:
        """Fetch player matches including lobby/tournament games (significant=0)."""
        params: List[tuple[str, Any]] = [
            ("limit", limit),
            ("significant", significant),
            ("project", "duration"),
            ("project", "game_mode"),
            ("project", "lobby_type"),
            ("project", "hero_id"),
            ("project", "start_time"),
            ("project", "version"),
            ("project", "kills"),
            ("project", "deaths"),
            ("project", "assists"),
            ("project", "skill"),
            ("project", "average_rank"),
            ("project", "leaver_status"),
            ("project", "party_size"),
            ("project", "hero_variant"),
            ("project", "lane"),
            ("project", "lane_role"),
            ("project", "is_roaming"),
            ("project", "gold_per_min"),
            ("project", "xp_per_min"),
            ("project", "hero_damage"),
            ("project", "tower_damage"),
            ("project", "hero_healing"),
            ("project", "last_hits"),
        ]
        url = f"{self.BASE_URL}/players/{account_id}/matches"
        self._throttle()
        resp = self.session.get(url, params=params, timeout=self.timeout_sec)
        self._last_request_ts = time.time()
        resp.raise_for_status()
        data = resp.json()
        if save_snapshot:
            snap_path = self.raw_dir / "players" / f"{account_id}_matches_raw.json"
            snap_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def get_match_detail(self, match_id: int, force_refresh: bool = False) -> Dict[str, Any]:
        cache_path = self.raw_dir / "matches" / f"{match_id}.json"
        if cache_path.exists() and not force_refresh:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        data = self._get(f"matches/{match_id}")
        cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def request_parse(self, match_id: int) -> Dict[str, Any]:
        return self._post(f"request/{match_id}")

    def get_hero_benchmarks(self, hero_id: int, force_refresh: bool = False) -> Dict[str, Any]:
        cache_path = self.raw_dir / "benchmarks" / f"hero_{hero_id}.json"
        if cache_path.exists() and not force_refresh:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        data = self._get("benchmarks", params={"hero_id": hero_id})
        cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def get_hero_item_popularity(self, hero_id: int, force_refresh: bool = False) -> Dict[str, Any]:
        cache_path = self.raw_dir / "item_popularity" / f"hero_{hero_id}.json"
        if cache_path.exists() and not force_refresh:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        data = self._get(f"heroes/{hero_id}/itemPopularity")
        cache_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    def query_explorer(self, sql: str) -> Dict[str, Any]:
        return self._get("explorer", params={"sql": sql})
