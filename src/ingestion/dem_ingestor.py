"""Native `.dem` replay locator, CDN downloader (`.dem.bz2`), and Clarity 5.2.1 trace runner (Module 1)."""

from __future__ import annotations

import bz2
from collections import Counter
import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import requests

from src.features.map_geometry import STANDARD_742_TOWERS, grid_distance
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

    @staticmethod
    def _candidate_replay_urls(replay_url: str) -> List[str]:
        """Return prioritized CDN URLs, trying Perfect World `.dota2.com.cn` first for CN clusters (`>=210`)."""
        if not replay_url:
            return []
        urls = [replay_url]
        m = re.search(r"replay(\d+)\.(valve\.net|dota2\.com\.cn)", replay_url)
        if m:
            cluster = int(m.group(1))
            host_dom = m.group(2)
            alt_dom = "dota2.com.cn" if host_dom == "valve.net" else "valve.net"
            alt_url = replay_url.replace(host_dom, alt_dom)
            if cluster >= 210 and host_dom == "valve.net":
                urls = [alt_url, replay_url]
            else:
                urls = [replay_url, alt_url]
        return urls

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
        for cand_url in self._candidate_replay_urls(replay_url):
            try:
                with requests.get(cand_url, headers=headers, stream=True, timeout=timeout_sec) as resp:
                    if resp.status_code != 200:
                        continue
                    first_chunk = True
                    decompressor = None
                    with tmp_dest.open("wb") as out_f:
                        for chunk in resp.iter_content(chunk_size=1024 * 256):
                            if not chunk:
                                continue
                            if first_chunk:
                                first_chunk = False
                                if chunk[:3] == b"BZh":
                                    decompressor = bz2.BZ2Decompressor()
                            data = decompressor.decompress(chunk) if decompressor else chunk
                            if data:
                                out_f.write(data)
                if tmp_dest.exists() and tmp_dest.stat().st_size > 1024 * 100:
                    tmp_dest.replace(dest)
                    return dest
                tmp_dest.unlink(missing_ok=True)
            except Exception:
                tmp_dest.unlink(missing_ok=True)
                continue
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
            # If match was unparsed by OpenDota (L1_BASIC) and local_dem exists with older schema < 5, reparse to v5 for full L2+L3 backfill!
            if not bundle.raw_teamfights and sv < 5 and local_dem is not None:
                try:
                    upgraded5 = self.parse_dem_to_trace(
                        bundle.match_id, local_dem, auto_setup_clarity=auto_setup_clarity, force_reparse=True
                    )
                    if upgraded5:
                        trace_data = upgraded5
                        sv = int(trace_data.get("schema_version", 5))
                except Exception:
                    pass

            bundle.game_start_time = int(trace_data.get("game_start_time") or 90)
            bundle.tick_positions = dict(trace_data["tick_positions"])
            bundle.combat_sub_ticks = dict(trace_data.get("combat_sub_ticks") or {})
            bundle.combat_sub_tick_scale = 100.0 if sv >= 4 else 10.0
            bundle.dem_towers = list(trace_data.get("dem_towers") or [])
            bundle.dem_lane_events = list(trace_data.get("dem_lane_events") or [])
            bundle.dem_combat_events = list(trace_data.get("dem_combat_events") or [])
            self._backfill_from_dem_trace_if_unparsed(bundle, trace_data)
            bundle.data_tier = DataTier.L3_DEM
        return bundle

    def _backfill_from_dem_trace_if_unparsed(
        self,
        bundle: RawMatchBundle,
        trace_data: Dict[str, Any],
    ) -> None:
        """Synthesize full minute arrays, purchases, wards, objectives & teamfights directly from Clarity v5 `.dem` trace
        whenever OpenDota failed to parse the match (e.g. CN Perfect World `cluster=308` league matches).
        """
        slot_to_player = {p.slot: p for p in bundle.players}

        # 1. Minute economy & LH/XP/Stack arrays
        min_stats = trace_data.get("dem_minute_stats") or {}
        if min_stats and not bundle.radiant_gold_adv:
            sorted_mins = sorted(int(k) for k in min_stats.keys())
            rad_adv: List[int] = []
            xp_adv: List[int] = []
            for p in bundle.players:
                p.times = []
                p.gold_t = []
                p.xp_t = []
                p.lh_t = []
                p.dn_t = []
                p.camps_stacked_t = []
            for m_idx in sorted_mins:
                rows = min_stats.get(str(m_idx)) or []
                by_sl = {int(r[0]): r for r in rows if len(r) >= 7}
                r_nw = sum(int(by_sl[s][2]) for s in range(5) if s in by_sl)
                d_nw = sum(int(by_sl[s][2]) for s in range(5, 10) if s in by_sl)
                r_xp = sum(int(by_sl[s][3]) for s in range(5) if s in by_sl)
                d_xp = sum(int(by_sl[s][3]) for s in range(5, 10) if s in by_sl)
                rad_adv.append(r_nw - d_nw)
                xp_adv.append(r_xp - d_xp)
                for sl, p in slot_to_player.items():
                    r = by_sl.get(sl, [sl, 0, 0, 0, 0, 0, 0])
                    p.times.append(m_idx * 60)
                    p.gold_t.append(int(r[1]))
                    p.xp_t.append(int(r[3]))
                    p.lh_t.append(int(r[4]))
                    p.dn_t.append(int(r[5]))
                    p.camps_stacked_t.append(int(r[6]))
            bundle.radiant_gold_adv = rad_adv
            bundle.radiant_xp_adv = xp_adv
            for p in bundle.players:
                if p.camps_stacked is None and p.camps_stacked_t:
                    p.camps_stacked = p.camps_stacked_t[-1]

        # 2. Item Purchase Logs
        purchases = trace_data.get("dem_purchases") or []
        if purchases and not any(p.purchase_log for p in bundle.players):
            for pev in purchases:
                sl = pev.get("slot")
                if sl in slot_to_player and pev.get("key"):
                    slot_to_player[int(sl)].purchase_log.append(
                        {"time": int(pev.get("time_sec", 0)), "key": str(pev["key"])}
                    )

        # 3. Observer & Sentry Ward Logs + Lifespans
        dem_wards = trace_data.get("dem_wards") or []
        if dem_wards and not any(p.obs_log for p in bundle.players):
            for idx_w, wm in enumerate(dem_wards, start=1):
                sl = wm.get("slot")
                if sl not in slot_to_player or wm.get("x") is None or wm.get("y") is None:
                    continue
                pl = slot_to_player[int(sl)]
                wtype = str(wm.get("ward_type", "observer"))
                p_sec = int(wm.get("placed_sec", 0))
                wx, wy = float(wm["x"]), float(wm["y"])
                if wtype == "observer":
                    pl.obs_log.append({"time": p_sec, "x": wx, "y": wy, "ehandle": idx_w})
                    if wm.get("left_sec") is not None:
                        pl.obs_left_log.append({
                            "time": int(wm["left_sec"]),
                            "x": wx,
                            "y": wy,
                            "ehandle": idx_w,
                            "attackername": str(wm.get("killer") or ""),
                        })
                else:
                    pl.sen_log.append({"time": p_sec, "x": wx, "y": wy, "ehandle": idx_w})
            deward_counts: Counter[str] = Counter(
                str(wm.get("killer")) for wm in dem_wards if wm.get("killer")
            )
            for p in bundle.players:
                if p.obs_placed is None:
                    p.obs_placed = len(p.obs_log)
                if p.sen_placed is None:
                    p.sen_placed = len(p.sen_log)
                if p.obs_killed is None:
                    p.obs_killed = deward_counts.get(p.hero_npc, 0)

        # 4. Objectives (Tower Destruction Timestamps + Roshan / Tormentor)
        if not bundle.objectives:
            synth_objs: List[Dict[str, Any]] = []
            for dt in bundle.dem_towers:
                if dt.get("destroyed_sec") is not None and dt.get("x") is not None and dt.get("y") is not None:
                    is_rad_t = (int(dt.get("team", 0)) == 2)
                    cands = [t for t in STANDARD_742_TOWERS if t[1] == is_rad_t]
                    best = min(cands, key=lambda t: grid_distance(t[4], t[5], float(dt["x"]), float(dt["y"])))
                    okey = ("npc_dota_goodguys_tower4" if is_rad_t else "npc_dota_badguys_tower4") if best[2] == 4 else best[0]
                    synth_objs.append({"time": int(dt["destroyed_sec"]), "type": "building_kill", "key": okey})
            for ob in (trace_data.get("dem_objectives") or []):
                synth_objs.append(dict(ob))
            synth_objs.sort(key=lambda x: int(x.get("time", 0)))
            bundle.objectives = synth_objs

        # 5. Combat-event derived kills_log, deaths_log, item_uses, ability_uses & Teamfight Clustering
        cevs = bundle.dem_combat_events
        if cevs and not any(p.kills_log for p in bundle.players):
            item_cnts: Dict[int, Counter[str]] = {s: Counter() for s in slot_to_player}
            ab_cnts: Dict[int, Counter[str]] = {s: Counter() for s in slot_to_player}
            kill_evs: List[Dict[str, Any]] = []
            for ev in cevs:
                kd = ev.get("kind")
                sl = ev.get("slot")
                t = int(ev.get("time_sec", 0))
                if kd == "item" and sl in item_cnts:
                    ik = str(ev.get("item", "")).replace("item_", "")
                    if ik:
                        item_cnts[int(sl)][ik] += 1
                elif kd == "ability" and sl in ab_cnts:
                    ak = str(ev.get("ability", ""))
                    if ak:
                        ab_cnts[int(sl)][ak] += 1
                elif kd == "kill":
                    kill_evs.append(ev)
                    aslot = ev.get("attacker_slot")
                    tslot = ev.get("target_slot")
                    tgt_npc = str(ev.get("target", ""))
                    atk_npc = str(ev.get("attacker", ""))
                    if aslot in slot_to_player and tgt_npc:
                        slot_to_player[int(aslot)].kills_log.append({"time": t, "key": tgt_npc})
                    if tslot in slot_to_player:
                        slot_to_player[int(tslot)].deaths_log.append({"time": t, "key": atk_npc})

            for sl, p in slot_to_player.items():
                if not p.item_uses:
                    p.item_uses = dict(item_cnts[sl])
                if not p.ability_uses:
                    p.ability_uses = dict(ab_cnts[sl])

            # Cluster hero kill events within 20s of each other into OpenDota-compatible `raw_teamfights` (>=2 deaths)
            if not bundle.raw_teamfights and kill_evs:
                clusters: List[List[Dict[str, Any]]] = []
                for kev in sorted(kill_evs, key=lambda e: int(e.get("time_sec", 0))):
                    kt = int(kev.get("time_sec", 0))
                    if clusters and kt - int(clusters[-1][-1].get("time_sec", 0)) <= 20:
                        clusters[-1].append(kev)
                    else:
                        clusters.append([kev])

                synth_tfs: List[Dict[str, Any]] = []
                for cl in clusters:
                    if len(cl) < 2:
                        continue
                    tf_start = max(0, int(cl[0]["time_sec"]) - 12)
                    tf_end = int(cl[-1]["time_sec"]) + 5
                    p_entries: List[Dict[str, Any]] = [
                        {"deaths": 0, "damage": 0, "healing": 0, "gold_delta": 0, "ability_uses": Counter(), "item_uses": Counter()}
                        for _ in range(10)
                    ]
                    for ev in cevs:
                        et = int(ev.get("time_sec", -999))
                        if not (tf_start <= et <= tf_end):
                            continue
                        kd = ev.get("kind")
                        sl = ev.get("slot")
                        if kd == "ability" and sl is not None and 0 <= int(sl) < 10:
                            p_entries[int(sl)]["ability_uses"][str(ev.get("ability", ""))] += 1
                        elif kd == "item" and sl is not None and 0 <= int(sl) < 10:
                            ik = str(ev.get("item", "")).replace("item_", "")
                            p_entries[int(sl)]["item_uses"][ik] += 1
                        elif kd == "damage" and sl is not None and 0 <= int(sl) < 10:
                            p_entries[int(sl)]["damage"] += int(ev.get("value", 0))
                        elif kd == "kill" and ev.get("target_slot") is not None:
                            tsl = int(ev["target_slot"])
                            if 0 <= tsl < 10:
                                p_entries[tsl]["deaths"] += 1

                    # Estimate gold_delta per player from minute gold_t curve across [tf_start, tf_end]
                    m0 = max(0, tf_start // 60)
                    m1 = max(m0 + 1, (tf_end + 59) // 60)
                    for sl in range(10):
                        pl_obj = slot_to_player.get(sl)
                        if pl_obj and len(pl_obj.gold_t) > m0:
                            g0 = pl_obj.gold_t[min(len(pl_obj.gold_t) - 1, m0)]
                            g1 = pl_obj.gold_t[min(len(pl_obj.gold_t) - 1, m1)]
                            d_cnt = p_entries[sl]["deaths"]
                            p_entries[sl]["gold_delta"] = int(g1 - g0) - (d_cnt * 320)
                        p_entries[sl]["ability_uses"] = dict(p_entries[sl]["ability_uses"])
                        p_entries[sl]["item_uses"] = dict(p_entries[sl]["item_uses"])

                    synth_tfs.append({"start": tf_start, "end": tf_end, "players": p_entries})
                bundle.raw_teamfights = synth_tfs
