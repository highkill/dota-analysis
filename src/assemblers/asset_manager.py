"""Local & Steam-CDN Game Artwork Asset Manager (Module 4 `src/assemblers/asset_manager.py`).
Downloads and locally caches authentic Dota 2 hero portraits, hero mini-icons, item icons,
rank medals, player Steam avatar, and the 7.40+ terrain minimap into `src/assemblers/assets/`
and mirrors them to `<reports_dir>/assets/` so generated HTML works 100% offline & on GitHub Pages.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
from typing import Dict, Iterable, Optional, Set, Tuple
import requests

from src.constants_zh import HERO_CN_NAMES

STEAM_CDN = "https://cdn.cloudflare.steamstatic.com"
ODOTA_RANK_CDN = "https://raw.githubusercontent.com/odota/web/master/public/assets/images/dota2/rank_icons"
MASTER_ASSETS_DIR = Path(__file__).resolve().parent / "assets"


class AssetManager:
    def __init__(
        self,
        reports_root: Path | str = "reports",
        constants_dir: Path | str = "data/raw/constants",
        allow_download: bool = True,
    ) -> None:
        self.reports_root = Path(reports_root)
        self.out_assets = self.reports_root / "assets"
        self.constants_dir = Path(constants_dir)
        self.allow_download = allow_download

        self.hero_by_id: Dict[int, Dict[str, str]] = {}
        self.hero_id_by_cn: Dict[str, int] = {v: k for k, v in HERO_CN_NAMES.items()}
        self.item_img_by_key: Dict[str, str] = {}
        self._load_constants()
        self._ensure_dirs()

    def _ensure_dirs(self) -> None:
        for base in (MASTER_ASSETS_DIR, self.out_assets):
            for sub in ("", "heroes", "hero_icons", "items", "ranks", "profile"):
                (base / sub).mkdir(parents=True, exist_ok=True)
        # Always mirror minimap
        src_map = MASTER_ASSETS_DIR / "dota_map_740.webp"
        dst_map = self.out_assets / "dota_map_740.webp"
        if src_map.exists() and (not dst_map.exists() or dst_map.stat().st_size != src_map.stat().st_size):
            shutil.copy2(src_map, dst_map)

    def _load_constants(self) -> None:
        h_path = self.constants_dir / "heroes.json"
        if h_path.exists():
            raw_h = json.loads(h_path.read_text(encoding="utf-8"))
            entries = raw_h.values() if isinstance(raw_h, dict) else raw_h
            for h in entries:
                hid = int(h.get("id", 0))
                npc = str(h.get("name", ""))
                slug = npc.replace("npc_dota_hero_", "")
                img = str(h.get("img", "")).split("?")[0]
                icon = str(h.get("icon", "")).split("?")[0]
                if hid and slug:
                    self.hero_by_id[hid] = {
                        "slug": slug,
                        "img_url": f"{STEAM_CDN}{img}" if img.startswith("/") else img,
                        "icon_url": f"{STEAM_CDN}{icon}" if icon.startswith("/") else icon,
                    }

        i_path = self.constants_dir / "items.json"
        if i_path.exists():
            raw_i = json.loads(i_path.read_text(encoding="utf-8"))
            if isinstance(raw_i, dict):
                for ikey, idata in raw_i.items():
                    if isinstance(idata, dict) and idata.get("img"):
                        img = str(idata["img"]).split("?")[0]
                        self.item_img_by_key[ikey] = f"{STEAM_CDN}{img}" if img.startswith("/") else img

    def _sync_single(self, url: str, rel_subpath: str) -> bool:
        master_fp = MASTER_ASSETS_DIR / rel_subpath
        out_fp = self.out_assets / rel_subpath
        if not master_fp.exists() or master_fp.stat().st_size == 0:
            if not self.allow_download or not url:
                return False
            try:
                resp = requests.get(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 DotaAnalysisCoach/2.5"},
                    timeout=6,
                )
                if resp.status_code == 200 and len(resp.content) > 80:
                    master_fp.parent.mkdir(parents=True, exist_ok=True)
                    master_fp.write_bytes(resp.content)
                else:
                    return False
            except Exception:
                return False
        if master_fp.exists() and (not out_fp.exists() or out_fp.stat().st_size != master_fp.stat().st_size):
            out_fp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(master_fp, out_fp)
        return out_fp.exists()

    def prewarm_batch(
        self,
        hero_ids: Iterable[int] = (),
        hero_cns: Iterable[str] = (),
        item_keys: Iterable[str] = (),
        rank_tiers: Iterable[int] = (61, 71),
        avatar_url: str = "",
    ) -> None:
        tasks: Set[Tuple[str, str]] = set()
        all_hids = set(int(x) for x in hero_ids if x)
        for cn in hero_cns:
            if cn in self.hero_id_by_cn:
                all_hids.add(self.hero_id_by_cn[cn])

        for hid in all_hids:
            info = self.hero_by_id.get(hid)
            if info:
                slug = info["slug"]
                tasks.add((info["img_url"], f"heroes/{slug}.png"))
                tasks.add((info["icon_url"], f"hero_icons/{slug}.png"))

        for ikey in set(k for k in item_keys if k):
            iurl = self.item_img_by_key.get(ikey)
            if iurl:
                tasks.add((iurl, f"items/{ikey}.png"))

        for rt in rank_tiers:
            if rt:
                medal = int(rt) // 10
                star = int(rt) % 10
                tasks.add((f"{ODOTA_RANK_CDN}/rank_icon_{medal}.png", f"ranks/rank_icon_{medal}.png"))
                if 1 <= star <= 7:
                    tasks.add((f"{ODOTA_RANK_CDN}/rank_star_{star}.png", f"ranks/rank_star_{star}.png"))

        if avatar_url:
            tasks.add((avatar_url, "profile/player_avatar.jpg"))

        missing = [
            (u, rel) for (u, rel) in tasks
            if not (self.out_assets / rel).exists()
        ]
        if not missing:
            return
        with ThreadPoolExecutor(max_workers=10) as pool:
            list(pool.map(lambda pair: self._sync_single(pair[0], pair[1]), missing))

    def hero_portrait_href(self, hero_id: Optional[int] = None, hero_cn: str = "", rel_prefix: str = "./assets") -> str:
        hid = hero_id or self.hero_id_by_cn.get(hero_cn, 0)
        info = self.hero_by_id.get(int(hid)) if hid else None
        if not info:
            return ""
        rel = f"heroes/{info['slug']}.png"
        if self._sync_single(info["img_url"], rel):
            return f"{rel_prefix}/{rel}"
        return info["img_url"]

    def hero_icon_href(self, hero_id: Optional[int] = None, hero_cn: str = "", rel_prefix: str = "./assets") -> str:
        hid = hero_id or self.hero_id_by_cn.get(hero_cn, 0)
        info = self.hero_by_id.get(int(hid)) if hid else None
        if not info:
            return ""
        rel = f"hero_icons/{info['slug']}.png"
        if self._sync_single(info["icon_url"], rel):
            return f"{rel_prefix}/{rel}"
        return info["icon_url"]

    def item_icon_href(self, item_key: str, rel_prefix: str = "./assets") -> str:
        if not item_key:
            return ""
        iurl = self.item_img_by_key.get(item_key, "")
        rel = f"items/{item_key}.png"
        if self._sync_single(iurl, rel):
            return f"{rel_prefix}/{rel}"
        return iurl

    def avatar_href(self, avatar_url: str = "", rel_prefix: str = "./assets") -> str:
        rel = "profile/player_avatar.jpg"
        if self._sync_single(avatar_url, rel):
            return f"{rel_prefix}/{rel}"
        return avatar_url

    def rank_medal_hrefs(self, rank_tier: int = 61, rel_prefix: str = "./assets") -> Tuple[str, str]:
        medal = int(rank_tier) // 10
        star = int(rank_tier) % 10
        r_rel = f"ranks/rank_icon_{medal}.png"
        s_rel = f"ranks/rank_star_{star}.png"
        r_ok = self._sync_single(f"{ODOTA_RANK_CDN}/rank_icon_{medal}.png", r_rel)
        s_ok = (1 <= star <= 7) and self._sync_single(f"{ODOTA_RANK_CDN}/rank_star_{star}.png", s_rel)
        return (
            f"{rel_prefix}/{r_rel}" if r_ok else "",
            f"{rel_prefix}/{s_rel}" if s_ok else "",
        )
