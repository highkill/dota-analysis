"""Dota 2 Patch 7.42 Spatial Map Geometry in `[64..192]` Grid Coordinates (Module 2).
Unifies OpenDota `obs_log` / `lane_pos` and Clarity `.dem` `cell + vec/128` coordinates.
"""

from __future__ import annotations

import math
from typing import Tuple

# Calibrated Patch 7.33+/7.42 "New Frontiers" playable terrain bounds matching OpenDota 900x900 `dota_map_740.webp`
MAP_GRID_MIN: float = 58.5
MAP_GRID_MAX: float = 197.5
MAP_GRID_SPAN: float = 139.0  # MAP_GRID_MAX - MAP_GRID_MIN

# Exact ground-truth Patch 7.42 coordinates for all 22 towers (extracted from .dem CDOTA_BaseNPC_Tower entities):
# (canonical_key, is_radiant_tower, tier, short_lane_cn, gx, gy)
STANDARD_742_TOWERS: Tuple[Tuple[str, bool, int, str, float, float], ...] = (
    # Radiant (goodguys, 11 towers)
    ("npc_dota_goodguys_tower1_top", True, 1, "上路一塔", 78.50, 142.50),
    ("npc_dota_goodguys_tower2_top", True, 2, "上路二塔", 77.21, 121.19),
    ("npc_dota_goodguys_tower3_top", True, 3, "上路高地塔", 76.50, 101.38),
    ("npc_dota_goodguys_tower1_mid", True, 1, "中路一塔", 118.36, 118.38),
    ("npc_dota_goodguys_tower2_mid", True, 2, "中路二塔", 104.50, 106.56),
    ("npc_dota_goodguys_tower3_mid", True, 3, "中路高地塔", 91.75, 95.63),
    ("npc_dota_goodguys_tower1_bot", True, 1, "下路一塔", 165.97, 78.16),
    ("npc_dota_goodguys_tower2_bot", True, 2, "下路二塔", 125.19, 79.13),
    ("npc_dota_goodguys_tower3_bot", True, 3, "下路高地塔", 97.13, 80.25),
    ("npc_dota_goodguys_tower4_1", True, 4, "基地上四塔", 83.38, 90.00),
    ("npc_dota_goodguys_tower4_2", True, 4, "基地下四塔", 85.88, 87.44),
    # Dire (badguys, 11 towers)
    ("npc_dota_badguys_tower1_top", False, 1, "上路一塔", 86.79, 175.16),
    ("npc_dota_badguys_tower2_top", False, 2, "上路二塔", 127.00, 175.00),
    ("npc_dota_badguys_tower3_top", False, 3, "上路高地塔", 155.75, 173.13),
    ("npc_dota_badguys_tower1_mid", False, 1, "中路一塔", 134.50, 134.63),
    ("npc_dota_badguys_tower2_mid", False, 2, "中路二塔", 149.13, 145.75),
    ("npc_dota_badguys_tower3_mid", False, 3, "中路高地塔", 161.38, 157.37),
    ("npc_dota_badguys_tower1_bot", False, 1, "下路一塔", 176.98, 110.50),
    ("npc_dota_badguys_tower2_bot", False, 2, "下路二塔", 178.00, 131.00),
    ("npc_dota_badguys_tower3_bot", False, 3, "下路高地塔", 177.50, 151.69),
    ("npc_dota_badguys_tower4_1", False, 4, "基地上四塔", 166.63, 165.31),
    ("npc_dota_badguys_tower4_2", False, 4, "基地下四塔", 169.25, 162.63),
)

# Known standard high-ground ward cliff pillars in [58.5..197.5] grid coordinates
CLIFF_WARD_PILLARS: Tuple[Tuple[float, float, str], ...] = (
    (110.0, 100.0, "天辉主野区高台"),
    (134.0, 97.0, "天辉下路野区高台"),
    (103.0, 126.0, "天辉三角区高台"),
    (146.0, 156.0, "夜魇主野区高台"),
    (122.0, 159.0, "夜魇上路野区高台"),
    (153.0, 130.0, "夜魇三角区高台"),
    (108.0, 145.0, "上河道符点高台"),
    (148.0, 111.0, "下河道符点高台"),
)


def grid_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """Distance in grid cells (1 grid cell = 128 Dota 2 world units; 14 cells ≈ 1792 units)."""
    return math.hypot(x1 - x2, y1 - y2)


def is_standard_cliff_ward(x: float, y: float, threshold_cells: float = 4.2) -> bool:
    return any(grid_distance(x, y, px, py) <= threshold_cells for px, py, _ in CLIFF_WARD_PILLARS)


def is_pull_or_camp_block_zone(x: float, y: float) -> Tuple[bool, str]:
    """Detect whether a pre-10m ward/position falls inside top or bottom lane pull/block camps."""
    if 82.0 <= x <= 112.0 and 152.0 <= y <= 176.0:
        return True, "上路大小野封拉区"
    if 144.0 <= x <= 174.0 and 80.0 <= y <= 104.0:
        return True, "下路大小野封拉区"
    return False, ""


def is_enemy_high_ground(x: float, y: float, is_radiant_player: bool) -> bool:
    if is_radiant_player:
        return x >= 158.0 and y >= 158.0
    return x <= 98.0 and y <= 98.0


def is_in_enemy_half(x: float, y: float, is_radiant_player: bool) -> bool:
    """River diagonal runs approximately along x + y = 256."""
    diag = x + y
    if is_radiant_player:
        return diag > 261.0
    return diag < 251.0


def classify_map_zone(x: float, y: float, is_radiant_player: bool) -> Tuple[str, str, bool, bool]:
    """Return `(zone_key, zone_cn, is_enemy_territory, is_cliff_pillar)`."""
    cliff = is_standard_cliff_ward(x, y)
    enemy_half = is_in_enemy_half(x, y, is_radiant_player)

    # Lotus / Twin Gate outer corners
    if (x <= 86.0 and y >= 166.0) or (x >= 170.0 and y <= 90.0):
        side_cn = "上路莲花/双生门角" if y > 128.0 else "下路莲花/双生门角"
        return "lotus_twingate", side_cn, enemy_half, cliff

    # Bases / High ground
    if x <= 96.0 and y <= 96.0:
        return "radiant_base", "天辉高地/基地", not is_radiant_player, cliff
    if x >= 160.0 and y >= 160.0:
        return "dire_base", "夜魇高地/基地", is_radiant_player, cliff

    # Pull camp boxes
    in_pull, pull_cn = is_pull_or_camp_block_zone(x, y)
    if in_pull:
        return "pull_camp", pull_cn, enemy_half, cliff

    # River / Mid / Rune / Roshan corridor
    diag = x + y
    if 248.0 <= diag <= 264.0 and 98.0 <= x <= 158.0 and 98.0 <= y <= 158.0:
        if 118.0 <= x <= 138.0 and 118.0 <= y <= 138.0:
            return "mid_river", "中路河道", False, cliff
        return "river_roshan", "河道符点/肉山走廊", False, cliff

    # Side lanes outer corridors
    if x <= 95.0 or y >= 162.0:
        return "top_lane", "上路兵线与树林带", enemy_half, cliff
    if y <= 95.0 or x >= 162.0:
        return "bot_lane", "下路兵线与树林带", enemy_half, cliff

    # Triangles & Main Jungles
    if diag < 248.0:
        # Radiant side interior
        if y > x + 10.0:
            z_cn = "己方三角区" if is_radiant_player else "敌方三角区(天辉)"
        else:
            z_cn = "己方主野区" if is_radiant_player else "敌方主野区(天辉)"
        return ("own_jungle" if is_radiant_player else "enemy_jungle"), z_cn, not is_radiant_player, cliff
    else:
        # Dire side interior
        if x > y + 10.0:
            z_cn = "敌方三角区(夜魇)" if is_radiant_player else "己方三角区"
        else:
            z_cn = "敌方主野区(夜魇)" if is_radiant_player else "己方主野区"
        return ("enemy_jungle" if is_radiant_player else "own_jungle"), z_cn, is_radiant_player, cliff
