"""Flagship Tactical Minimap (Gaussian Heatmap + 22 Dynamic Towers + Interactive Layer Toggles + Click-to-Zoom Lightbox)
& Dual-Clipped Smooth Spline Networth Graph (Stratz / Dota Plus style, emerald above 0 / rose below 0).
"""

from __future__ import annotations

import html
from typing import List, Tuple

from src.features.entities import MacroState, MatchFeatureBundle, TimelineChapter, TowerStatus
from src.features.map_geometry import CLIFF_WARD_PILLARS, MAP_GRID_MAX, MAP_GRID_MIN, MAP_GRID_SPAN
from src.strategies.base import fmt_clock


def _grid_to_svg(gx: float, gy: float) -> Tuple[float, float]:
    """Convert Dota 2 7.42 `[58.5..197.5]` grid coordinates to `[0..320]` SVG canvas matching 900x900 `dota_map_740.webp`."""
    scale = 320.0 / MAP_GRID_SPAN
    sx = max(4.0, min(316.0, (gx - MAP_GRID_MIN) * scale))
    sy = max(4.0, min(316.0, (MAP_GRID_MAX - gy) * scale))
    return round(sx, 1), round(sy, 1)


def _catmull_rom_svg_path(points: List[Tuple[float, float]]) -> str:
    """Convert `[(x, y), ...]` into a smooth cubic Bezier SVG path string."""
    if not points:
        return ""
    if len(points) == 1:
        return f"M {points[0][0]:.1f},{points[0][1]:.1f}"
    if len(points) == 2:
        return f"M {points[0][0]:.1f},{points[0][1]:.1f} L {points[1][0]:.1f},{points[1][1]:.1f}"

    d = [f"M {points[0][0]:.1f},{points[0][1]:.1f}"]
    n = len(points)
    for i in range(n - 1):
        p0 = points[max(0, i - 1)]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[min(n - 1, i + 2)]
        cp1x = p1[0] + (p2[0] - p0[0]) / 6.0
        cp1y = p1[1] + (p2[1] - p0[1]) / 6.0
        cp2x = p2[0] - (p3[0] - p1[0]) / 6.0
        cp2y = p2[1] - (p3[1] - p1[1]) / 6.0
        d.append(f"C {cp1x:.1f},{cp1y:.1f} {cp2x:.1f},{cp2y:.1f} {p2[0]:.1f},{p2[1]:.1f}")
    return " ".join(d)


def _render_global_towers_svg(towers: List[TowerStatus], pin_filter_id: str) -> List[str]:
    marks: List[str] = []
    for tw in towers:
        sx, sy = _grid_to_svg(tw.x, tw.y)
        sz = 7.2 if tw.tier < 4 else 6.0
        half = sz / 2.0
        if tw.destroyed_sec is None:
            fill = "#10b981" if tw.is_ally else "#f43f5e"
            tip = f"🛡️ {tw.name_cn} · 终局仍存活矗立"
            tip_esc = html.escape(tip)
            marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#{pin_filter_id})">'
                f'<rect x="{sx-half:.1f}" y="{sy-half:.1f}" width="{sz:.1f}" height="{sz:.1f}" rx="1.8" '
                f'fill="{fill}" stroke="#ffffff" stroke-width="1.35"/>'
                f'<circle cx="{sx}" cy="{sy}" r="1.4" fill="#ffffff"/>'
                f'<title>{tip_esc}</title></g>'
            )
        else:
            by_s = f"（被{tw.destroyed_by_cn}摧毁）" if tw.destroyed_by_cn else ""
            tip = f"✖ {tw.name_cn} · 于 {fmt_clock(tw.destroyed_sec)} 告破{by_s}"
            tip_esc = html.escape(tip)
            rim = "#6ee7b7" if tw.is_ally else "#fda4af"
            marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}">'
                f'<rect x="{sx-half:.1f}" y="{sy-half:.1f}" width="{sz:.1f}" height="{sz:.1f}" rx="1.6" '
                f'fill="rgba(15,23,42,0.78)" stroke="{rim}" stroke-width="1.15" stroke-dasharray="2,1.4"/>'
                f'<line x1="{sx-2.0:.1f}" y1="{sy-2.0:.1f}" x2="{sx+2.0:.1f}" y2="{sy+2.0:.1f}" stroke="{rim}" stroke-width="1.2"/>'
                f'<line x1="{sx+2.0:.1f}" y1="{sy-2.0:.1f}" x2="{sx-2.0:.1f}" y2="{sy+2.0:.1f}" stroke="{rim}" stroke-width="1.2"/>'
                f'<title>{tip_esc}</title></g>'
            )
    return marks


def _render_chapter_towers_svg(towers: List[TowerStatus], ch: TimelineChapter, pin_filter_id: str) -> List[str]:
    """Render 3-state towers for `[ch.start_sec, ch.end_sec)`: Alive / Destroyed in this phase / Already fallen earlier."""
    marks: List[str] = []
    for tw in towers:
        sx, sy = _grid_to_svg(tw.x, tw.y)
        sz = 7.2 if tw.tier < 4 else 5.8
        half = sz / 2.0
        d_sec = tw.destroyed_sec

        if d_sec is not None and ch.start_sec <= d_sec < ch.end_sec:
            # Destroyed DURING this exact phase -> High-visibility amber-orange collapse halo!
            by_s = f"（被{tw.destroyed_by_cn}摧毁）" if tw.destroyed_by_cn else ""
            tip = f"💥 {tw.name_cn} · 本阶段 {fmt_clock(d_sec)} 告破{by_s}！"
            tip_esc = html.escape(tip)
            marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#{pin_filter_id})">'
                f'<circle cx="{sx}" cy="{sy}" r="8.2" fill="rgba(245,158,11,0.26)" stroke="#fbbf24" stroke-width="1.35"/>'
                f'<rect x="{sx-half:.1f}" y="{sy-half:.1f}" width="{sz:.1f}" height="{sz:.1f}" rx="1.6" '
                f'fill="#f97316" stroke="#ffffff" stroke-width="1.3"/>'
                f'<line x1="{sx-2.1:.1f}" y1="{sy-2.1:.1f}" x2="{sx+2.1:.1f}" y2="{sy+2.1:.1f}" stroke="#ffffff" stroke-width="1.4"/>'
                f'<line x1="{sx+2.1:.1f}" y1="{sy-2.1:.1f}" x2="{sx-2.1:.1f}" y2="{sy+2.1:.1f}" stroke="#ffffff" stroke-width="1.4"/>'
                f'<title>{tip_esc}</title></g>'
            )
        elif d_sec is not None and d_sec < ch.start_sec:
            # Already destroyed BEFORE this phase -> Faded dark hollow ruin
            tip = f"✖ {tw.name_cn} · 已于 {fmt_clock(d_sec)} 掉落（本阶段已无此塔保护）"
            tip_esc = html.escape(tip)
            marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" opacity="0.76">'
                f'<rect x="{sx-half:.1f}" y="{sy-half:.1f}" width="{sz:.1f}" height="{sz:.1f}" rx="1.5" '
                f'fill="rgba(15,23,42,0.7)" stroke="#94a3b8" stroke-width="1.1" stroke-dasharray="1.8,1.4"/>'
                f'<line x1="{sx-1.8:.1f}" y1="{sy-1.8:.1f}" x2="{sx+1.8:.1f}" y2="{sy+1.8:.1f}" stroke="#94a3b8" stroke-width="1.1"/>'
                f'<line x1="{sx+1.8:.1f}" y1="{sy-1.8:.1f}" x2="{sx-1.8:.1f}" y2="{sy+1.8:.1f}" stroke="#94a3b8" stroke-width="1.1"/>'
                f'<title>{tip_esc}</title></g>'
            )
        else:
            # Alive through the end of this phase!
            fill = "#10b981" if tw.is_ally else "#f43f5e"
            later_s = f"（后续于 {fmt_clock(d_sec)} 告破）" if d_sec is not None else "（全场未掉）"
            tip = f"🛡️ {tw.name_cn} · 本阶段存活矗立{later_s}"
            tip_esc = html.escape(tip)
            marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#{pin_filter_id})">'
                f'<rect x="{sx-half:.1f}" y="{sy-half:.1f}" width="{sz:.1f}" height="{sz:.1f}" rx="1.8" '
                f'fill="{fill}" stroke="#ffffff" stroke-width="1.3"/>'
                f'<circle cx="{sx}" cy="{sy}" r="1.3" fill="#ffffff"/>'
                f'<title>{tip_esc}</title></g>'
            )
    return marks


def render_tactical_minimap_svg(
    fb: MatchFeatureBundle,
    map_image_href: str = "./assets/dota_map_740.webp",
) -> str:
    """Render 320x320 high-clarity tactical minimap with 22 dynamic towers, Gaussian heatmap & interactive layer toggles."""
    mid = fb.match_id

    cliff_rings = []
    for px, py, p_cn in CLIFF_WARD_PILLARS:
        sx, sy = _grid_to_svg(px, py)
        tip_c = f"标准高台眼位: {p_cn}"
        cliff_rings.append(
            f'<circle cx="{sx}" cy="{sy}" r="7.5" fill="none" stroke="rgba(255,255,255,0.34)" '
            f'stroke-width="1" stroke-dasharray="2.5,2.5" data-tip="{html.escape(tip_c)}">'
            f'<title>{html.escape(tip_c)}</title></circle>'
        )

    heat_blobs = []
    if fb.laning and fb.laning.heatmap_cells:
        max_w = max(1, max(int(c["weight"]) for c in fb.laning.heatmap_cells))
        for c in fb.laning.heatmap_cells:
            sx, sy = _grid_to_svg(float(c["x"]), float(c["y"]))
            ratio = min(1.0, int(c["weight"]) / max_w)
            rad = round(6.5 + ratio * 10.5, 1)
            alpha = round(0.18 + ratio * 0.44, 2)
            color = "34, 211, 238" if ratio < 0.65 else "250, 204, 21"
            heat_blobs.append(f'<circle cx="{sx}" cy="{sy}" r="{rad}" fill="rgba({color}, {alpha})"/>')

    tower_marks = _render_global_towers_svg(fb.towers, f"pin-drop-{mid}")

    obs_marks = []
    sen_marks = []
    for w in fb.wards:
        sx, sy = _grid_to_svg(w.x, w.y)
        t_str = fmt_clock(w.placed_sec)
        if w.ward_type == "observer":
            life_s = f"{w.lifespan_sec}s" if w.lifespan_sec is not None else "未知"
            if w.was_dewarded_early:
                tip = f"假眼 {t_str} · {w.zone_cn} | 仅存活 {life_s} 被{w.destroyed_by_cn or '敌方'}反掉"
                tip_esc = html.escape(tip)
                obs_marks.append(
                    f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{mid})">'
                    f'<circle cx="{sx}" cy="{sy}" r="6.8" fill="#f43f5e" stroke="#ffffff" stroke-width="1.8"/>'
                    f'<text x="{sx}" y="{sy+3.2}" font-size="9.5" fill="#ffffff" text-anchor="middle" font-weight="800">×</text>'
                    f'<title>{tip_esc}</title></g>'
                )
            else:
                tip = f"假眼 {t_str} · {w.zone_cn} | 存活 {life_s} {'(非标高存活)' if not w.is_cliff_pillar else '(高台)'}"
                tip_esc = html.escape(tip)
                obs_marks.append(
                    f'<g class="ch-pin" data-tip="{tip_esc}">'
                    f'<circle cx="{sx}" cy="{sy}" r="18" fill="rgba(250, 204, 21, 0.13)" stroke="rgba(250, 204, 21, 0.6)" stroke-width="1" stroke-dasharray="3,2.5"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="6.0" fill="#facc15" stroke="#ffffff" stroke-width="1.6" filter="url(#pin-drop-{mid})"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="2.2" fill="#0f172a"/>'
                    f'<title>{tip_esc}</title></g>'
                )
        else:
            tip = f"真眼 {t_str} · {w.zone_cn}"
            tip_esc = html.escape(tip)
            sen_marks.append(
                f'<rect class="ch-pin" data-tip="{tip_esc}" x="{sx-3.8:.1f}" y="{sy-3.8:.1f}" width="7.6" height="7.6" rx="1.5" fill="#38bdf8" stroke="#0f172a" stroke-width="1.3" '
                f'transform="rotate(45 {sx} {sy})" filter="url(#pin-drop-{mid})">'
                f'<title>{tip_esc}</title></rect>'
            )

    death_marks = []
    for d in fb.deaths_list:
        if d.x is not None and d.y is not None:
            sx, sy = _grid_to_svg(d.x, d.y)
            tip = f"阵亡 {fmt_clock(d.time_sec)} · 被{d.killer_cn}击杀 ({'1800码孤立无友军' if d.isolated_no_ally_1800 else '团战交火区'})"
            tip_esc = html.escape(tip)
            death_marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{mid})">'
                f'<circle cx="{sx}" cy="{sy}" r="6.5" fill="rgba(15,23,42,0.78)" stroke="#fb7185" stroke-width="1.4"/>'
                f'<line x1="{sx-2.7}" y1="{sy-2.7}" x2="{sx+2.7}" y2="{sy+2.7}" stroke="#fda4af" stroke-width="1.9" stroke-linecap="round"/>'
                f'<line x1="{sx+2.7}" y1="{sy-2.7}" x2="{sx-2.7}" y2="{sy+2.7}" stroke="#fda4af" stroke-width="1.9" stroke-linecap="round"/>'
                f'<title>{tip_esc}</title></g>'
            )

    side_badge = "己方 · 天辉 (左下)" if fb.is_radiant else "己方 · 夜魇 (右上)"
    href_esc = html.escape(map_image_href)
    obs_total = len(obs_marks)
    sen_total = len(sen_marks)
    death_total = len(death_marks)

    return f"""
    <div class="minimap-widget" data-map-id="{mid}">
      <div class="minimap-toolbar">
        <span class="minimap-caption">7.42 战术地形沙盘</span>
        <div class="layer-pills">
          <button type="button" class="lp-btn active" onclick="filterMapLayer('{mid}','all',this)">全部</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{mid}','tower',this)">塔(22)</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{mid}','heat',this)">热区</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{mid}','obs',this)">假({obs_total})</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{mid}','sen',this)">真({sen_total})</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{mid}','death',this)">死({death_total})</button>
          <button type="button" class="lp-btn lp-zoom-btn" onclick="openMapLightbox('{mid}',event)" title="点击放大查看高清战术地图">🔍 放大</button>
        </div>
      </div>
      <div class="minimap-frame minimap-zoomable" onclick="openMapLightbox('{mid}',event)" title="点击放大查看高清沙盘（支持滚轮缩放与拖拽平移）">
        <span class="map-zoom-fab">⛶ 点击放大</span>
        <svg viewBox="0 0 320 320" class="minimap-svg" role="img" aria-label="Dota 2 战术地形迷你地图">
          <defs>
            <clipPath id="mclip-{mid}">
              <rect x="0" y="0" width="320" height="320" rx="14"/>
            </clipPath>
            <filter id="heat-blur-{mid}" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="5.2"/>
            </filter>
            <filter id="pin-drop-{mid}" x="-35%" y="-35%" width="170%" height="170%">
              <feDropShadow dx="0" dy="1.2" stdDeviation="1.4" flood-color="#020617" flood-opacity="0.72"/>
            </filter>
          </defs>
          <g clip-path="url(#mclip-{mid})">
            <rect x="0" y="0" width="320" height="320" fill="#1e293b"/>
            <image href="{href_esc}" x="0" y="0" width="320" height="320" preserveAspectRatio="xMidYMid slice"/>
            <rect x="0" y="0" width="320" height="320" fill="rgba(15, 23, 42, 0.06)"/>

            <!-- Thermal Heatmap Layer -->
            <g class="mlayer mlayer-heat" filter="url(#heat-blur-{mid})">{''.join(heat_blobs)}</g>
            <!-- 22 Dynamic Towers Layer -->
            <g class="mlayer mlayer-tower">{''.join(tower_marks)}</g>
            <!-- Cliff Reference Rings -->
            <g class="mlayer mlayer-obs">{''.join(cliff_rings)}</g>
            <!-- Sentry Layer -->
            <g class="mlayer mlayer-sen">{''.join(sen_marks)}</g>
            <!-- Observer Layer -->
            <g class="mlayer mlayer-obs">{''.join(obs_marks)}</g>
            <!-- Death Layer -->
            <g class="mlayer mlayer-death">{''.join(death_marks)}</g>

            <!-- Subtle Glass Corner Badges -->
            <rect x="10" y="10" width="102" height="22" rx="6" fill="rgba(15,23,42,0.76)"/>
            <text x="61" y="24.5" font-size="11" fill="#f8fafc" text-anchor="middle" font-weight="600">{side_badge}</text>
            <rect x="10" y="290" width="44" height="20" rx="5" fill="rgba(15,23,42,0.76)"/>
            <text x="32" y="303.5" font-size="10.5" fill="#4ade80" text-anchor="middle" font-weight="700">天辉</text>
            <rect x="266" y="10" width="44" height="20" rx="5" fill="rgba(15,23,42,0.76)"/>
            <text x="288" y="23.5" font-size="10.5" fill="#fb7185" text-anchor="middle" font-weight="700">夜魇</text>
          </g>
        </svg>
      </div>
      <div class="ch-map-live-tip">悬停防御塔/假眼/阵亡图标查看掉落与事件时间</div>
      <div class="minimap-legend-html">
        <span><i class="lg-dot lg-tw-alive"></i>存活塔</span>
        <span><i class="lg-dot lg-tw-dead"></i>已掉塔</span>
        <span><i class="lg-dot lg-heat"></i>对线热区</span>
        <span><i class="lg-dot lg-obs"></i>高存活假眼</span>
        <span><i class="lg-dot lg-deward"></i>被反假眼</span>
        <span><i class="lg-dot lg-sen"></i>真眼</span>
        <span><i class="lg-dot lg-death"></i>阵亡</span>
      </div>
    </div>
    """


def render_chapter_minimap_svg(
    fb: MatchFeatureBundle,
    ch: TimelineChapter,
    map_image_href: str = "../assets/dota_map_740.webp",
) -> str:
    """Render a per-chapter (`[start_sec, end_sec)`) tactical minimap showing 3-state towers, phase heatmap, kills/assists, deaths, wards & tactical nodes."""
    map_id = f"{fb.match_id}-ch{ch.chapter_index}"
    href_esc = html.escape(map_image_href)
    side_badge = "己方·天辉(左下)" if fb.is_radiant else "己方·夜魇(右上)"
    range_lbl = f"{fmt_clock(ch.start_sec)}–{fmt_clock(ch.end_sec)}"

    heat_blobs: List[str] = []
    hotspot_beacon = ""
    if ch.heatmap_cells:
        max_w = max(1, max(int(c.get("weight", 1)) for c in ch.heatmap_cells))
        for idx_c, c in enumerate(ch.heatmap_cells):
            sx, sy = _grid_to_svg(float(c["x"]), float(c["y"]))
            ratio = min(1.0, int(c.get("weight", 1)) / max_w)
            rad = round(7.0 + ratio * 12.0, 1)
            alpha = round(0.22 + ratio * 0.48, 2)
            if ratio >= 0.72:
                rgb = "249, 115, 22"
            elif ratio >= 0.42:
                rgb = "250, 204, 21"
            else:
                rgb = "34, 211, 238"
            heat_blobs.append(f'<circle cx="{sx}" cy="{sy}" r="{rad}" fill="rgba({rgb}, {alpha})"/>')
            if idx_c == 0:
                top_z = ch.primary_zones_cn[0] if ch.primary_zones_cn else "本段核心驻留区"
                tip_hot = f"本段头号活动重心 · {top_z}"
                hotspot_beacon = (
                    f'<circle cx="{sx}" cy="{sy}" r="11" fill="none" stroke="rgba(255,255,255,0.75)" '
                    f'stroke-width="1.2" stroke-dasharray="2.5,2" data-tip="{html.escape(tip_hot)}">'
                    f'<title>{html.escape(tip_hot)}</title></circle>'
                )

    tower_marks = _render_chapter_towers_svg(fb.towers, ch, f"pin-drop-{map_id}")

    obs_marks: List[str] = []
    sen_marks: List[str] = []
    ka_marks: List[str] = []
    death_marks: List[str] = []
    node_marks: List[str] = []

    for ev in ch.map_events:
        kind = str(ev.get("kind", ""))
        sx, sy = _grid_to_svg(float(ev.get("x", 128.0)), float(ev.get("y", 128.0)))
        tip = str(ev.get("label", ""))
        tip_esc = html.escape(tip)

        if kind == "obs":
            if ev.get("dewarded"):
                obs_marks.append(
                    f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{map_id})">'
                    f'<circle cx="{sx}" cy="{sy}" r="6.8" fill="#f43f5e" stroke="#ffffff" stroke-width="1.7"/>'
                    f'<text x="{sx}" y="{sy+3.2}" font-size="9.5" fill="#ffffff" text-anchor="middle" font-weight="800">×</text>'
                    f'<title>{tip_esc}</title></g>'
                )
            else:
                halo_stroke = "rgba(167, 139, 250, 0.85)" if ev.get("smoke_ward") else "rgba(250, 204, 21, 0.65)"
                obs_marks.append(
                    f'<g class="ch-pin" data-tip="{tip_esc}">'
                    f'<circle cx="{sx}" cy="{sy}" r="17" fill="rgba(250, 204, 21, 0.14)" stroke="{halo_stroke}" stroke-width="1.1" stroke-dasharray="3,2.5"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="6.0" fill="#facc15" stroke="#ffffff" stroke-width="1.6" filter="url(#pin-drop-{map_id})"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="2.2" fill="#0f172a"/>'
                    f'<title>{tip_esc}</title></g>'
                )
        elif kind == "sen":
            sen_marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{map_id})">'
                f'<rect x="{sx-3.9:.1f}" y="{sy-3.9:.1f}" width="7.8" height="7.8" rx="1.5" fill="#38bdf8" stroke="#0f172a" stroke-width="1.3" '
                f'transform="rotate(45 {sx} {sy})"/>'
                f'<title>{tip_esc}</title></g>'
            )
        elif kind == "kill":
            ka_marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{map_id})">'
                f'<circle cx="{sx}" cy="{sy}" r="10.5" fill="rgba(16, 185, 129, 0.25)"/>'
                f'<circle cx="{sx}" cy="{sy}" r="6.8" fill="#10b981" stroke="#ffffff" stroke-width="1.7"/>'
                f'<text x="{sx}" y="{sy+3.1}" font-size="8.6" fill="#ffffff" text-anchor="middle" font-weight="900">K</text>'
                f'<title>{tip_esc}</title></g>'
            )
        elif kind == "assist":
            ka_marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{map_id})">'
                f'<circle cx="{sx}" cy="{sy}" r="6.1" fill="#059669" stroke="#d1fae5" stroke-width="1.5"/>'
                f'<text x="{sx}" y="{sy+3.0}" font-size="8.8" fill="#ffffff" text-anchor="middle" font-weight="800">+</text>'
                f'<title>{tip_esc}</title></g>'
            )
        elif kind == "death":
            warn_ring = (
                f'<circle cx="{sx}" cy="{sy}" r="11.2" fill="none" stroke="#fb7185" stroke-width="1.4" stroke-dasharray="2.5,2"/>'
                if ev.get("warn")
                else ""
            )
            death_marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{map_id})">'
                f'{warn_ring}'
                f'<circle cx="{sx}" cy="{sy}" r="6.8" fill="#0f172a" stroke="#fb7185" stroke-width="1.7"/>'
                f'<line x1="{sx-2.7}" y1="{sy-2.7}" x2="{sx+2.7}" y2="{sy+2.7}" stroke="#fda4af" stroke-width="2.0" stroke-linecap="round"/>'
                f'<line x1="{sx+2.7}" y1="{sy-2.7}" x2="{sx-2.7}" y2="{sy+2.7}" stroke="#fda4af" stroke-width="2.0" stroke-linecap="round"/>'
                f'<title>{tip_esc}</title></g>'
            )
        elif kind == "action":
            sub = str(ev.get("subkind", "node"))
            short_ch = html.escape(str(ev.get("short", "节"))[:1])
            bg_map = {
                "smoke": "#8b5cf6",
                "wisdom": "#f59e0b",
                "rune": "#0ea5e9",
                "lotus": "#ec4899",
                "gate": "#6366f1",
            }
            bg = bg_map.get(sub, "#6366f1")
            node_marks.append(
                f'<g class="ch-pin" data-tip="{tip_esc}" filter="url(#pin-drop-{map_id})">'
                f'<rect x="{sx-6.5:.1f}" y="{sy-6.5:.1f}" width="13" height="13" rx="4" fill="{bg}" stroke="#ffffff" stroke-width="1.4"/>'
                f'<text x="{sx}" y="{sy+3.1}" font-size="8.4" fill="#ffffff" text-anchor="middle" font-weight="800">{short_ch}</text>'
                f'<title>{tip_esc}</title></g>'
            )

    vis_total = len(obs_marks) + len(sen_marks)
    ka_total = len(ka_marks)
    death_total = len(death_marks)

    return f"""
    <div class="minimap-widget ch-minimap-widget" data-map-id="{map_id}">
      <div class="minimap-toolbar ch-map-toolbar">
        <span class="minimap-caption">{range_lbl}</span>
        <div class="layer-pills">
          <button type="button" class="lp-btn active" onclick="filterMapLayer('{map_id}','all',this)">全部</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{map_id}','tower',this)">塔</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{map_id}','heat',this)">热区</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{map_id}','ka',this)">杀({ka_total})</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{map_id}','vision',this)">眼({vis_total})</button>
          <button type="button" class="lp-btn" onclick="filterMapLayer('{map_id}','death',this)">死({death_total})</button>
          <button type="button" class="lp-btn lp-zoom-btn" onclick="openMapLightbox('{map_id}',event)" title="点击放大查看本段高清沙盘">🔍 放大</button>
        </div>
      </div>
      <div class="minimap-frame ch-minimap-frame minimap-zoomable" onclick="openMapLightbox('{map_id}',event)" title="点击放大查看本时段高清沙盘（支持滚轮缩放与拖拽平移）">
        <span class="map-zoom-fab">⛶ 放大</span>
        <svg viewBox="0 0 320 320" class="minimap-svg" role="img" aria-label="阶段 0{ch.chapter_index} 战术地形沙盘">
          <defs>
            <clipPath id="mclip-{map_id}">
              <rect x="0" y="0" width="320" height="320" rx="12"/>
            </clipPath>
            <filter id="heat-blur-{map_id}" x="-20%" y="-20%" width="140%" height="140%">
              <feGaussianBlur stdDeviation="5.5"/>
            </filter>
            <filter id="pin-drop-{map_id}" x="-35%" y="-35%" width="170%" height="170%">
              <feDropShadow dx="0" dy="1.2" stdDeviation="1.4" flood-color="#020617" flood-opacity="0.76"/>
            </filter>
          </defs>
          <g clip-path="url(#mclip-{map_id})">
            <rect x="0" y="0" width="320" height="320" fill="#1e293b"/>
            <image href="{href_esc}" x="0" y="0" width="320" height="320" preserveAspectRatio="xMidYMid slice"/>
            <rect x="0" y="0" width="320" height="320" fill="rgba(15, 23, 42, 0.08)"/>

            <!-- Phase Thermal Activity Heatmap -->
            <g class="mlayer mlayer-heat" filter="url(#heat-blur-{map_id})">{''.join(heat_blobs)}</g>
            <g class="mlayer mlayer-heat">{hotspot_beacon}</g>
            <!-- 3-State Dynamic Towers (Standing / Destroyed This Phase / Already Fallen) -->
            <g class="mlayer mlayer-tower">{''.join(tower_marks)}</g>
            <!-- Vision Work (Sentries + Observers) -->
            <g class="mlayer mlayer-vision">{''.join(sen_marks)}{''.join(obs_marks)}</g>
            <!-- Tactical Nodes (Smoke / Wisdom / Rune / Lotus / Gate) -->
            <g class="mlayer mlayer-node">{''.join(node_marks)}</g>
            <!-- Kills & Assisted Kills -->
            <g class="mlayer mlayer-ka">{''.join(ka_marks)}</g>
            <!-- Deaths -->
            <g class="mlayer mlayer-death">{''.join(death_marks)}</g>

            <!-- Corner Orientation Badges -->
            <rect x="8" y="8" width="96" height="20" rx="5" fill="rgba(15,23,42,0.76)"/>
            <text x="56" y="21.5" font-size="10.2" fill="#f8fafc" text-anchor="middle" font-weight="600">{side_badge}</text>
            <rect x="8" y="292" width="40" height="19" rx="5" fill="rgba(15,23,42,0.74)"/>
            <text x="28" y="304.8" font-size="10" fill="#4ade80" text-anchor="middle" font-weight="700">天辉</text>
            <rect x="272" y="8" width="40" height="19" rx="5" fill="rgba(15,23,42,0.74)"/>
            <text x="292" y="20.8" font-size="10" fill="#fb7185" text-anchor="middle" font-weight="700">夜魇</text>
          </g>
        </svg>
      </div>
      <div class="ch-map-live-tip">悬停防御塔或标记查看掉落与事件秒数</div>
      <div class="minimap-legend-html ch-map-legend">
        <span><i class="lg-dot lg-tw-alive"></i>存活塔</span>
        <span><i class="lg-dot lg-tw-burst"></i>本段破塔</span>
        <span><i class="lg-dot lg-tw-dead"></i>已掉塔</span>
        <span><i class="lg-dot lg-heat"></i>热区</span>
        <span><i class="lg-dot lg-kill"></i>击杀</span>
        <span><i class="lg-dot lg-obs"></i>假眼</span>
        <span><i class="lg-dot lg-sen"></i>真眼</span>
        <span><i class="lg-dot lg-death"></i>阵亡</span>
      </div>
    </div>
    """


def render_gold_macro_curve_svg(fb: MatchFeatureBundle) -> str:
    """Render Stratz-style dual-clipped smooth spline economy graph (emerald above 0, coral rose below 0)."""
    if len(fb.minute_slices) < 3:
        return '<div class="empty-chart">无逐分钟经济曲线（未解析局）</div>'

    mid = fb.match_id
    w, h = 660.0, 210.0
    pad_l, pad_r, pad_t, pad_b = 52.0, 18.0, 18.0, 28.0
    raw_vals = [float(s.our_gold_adv) for s in fb.minute_slices]
    bound = max(4500.0, max(abs(v) for v in raw_vals) * 1.12)
    vmin, vmax = -bound, bound
    span = vmax - vmin

    n = len(fb.minute_slices)

    def xy(i: int, v: float) -> Tuple[float, float]:
        x = pad_l + (w - pad_l - pad_r) * (i / max(1, n - 1))
        y = pad_t + (h - pad_t - pad_b) * (1.0 - (v - vmin) / span)
        return x, y

    _, y_zero = xy(0, 0.0)
    _, y_ahead = xy(0, 3000.0)
    _, y_def = xy(0, -3000.0)

    pts = [xy(i, float(s.our_gold_adv)) for i, s in enumerate(fb.minute_slices)]
    spline_d = _catmull_rom_svg_path(pts)
    poly_fallback = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    area_d = f"{spline_d} L {pts[-1][0]:.1f},{y_zero:.1f} L {pts[0][0]:.1f},{y_zero:.1f} Z"

    ahead_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.AHEAD)
    even_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.EVEN)
    def_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.DEFICIT)

    ticks_svg = []
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        idx = min(n - 1, int(round(frac * (n - 1))))
        tx, _ = xy(idx, 0.0)
        m_num = fb.minute_slices[idx].minute
        anchor = "start" if frac == 0 else ("end" if frac == 1.0 else "middle")
        ticks_svg.append(
            f'<line x1="{tx:.1f}" y1="{pad_t}" x2="{tx:.1f}" y2="{h-pad_b}" stroke="#f1f5f9" stroke-width="1"/>'
            f'<text x="{tx:.1f}" y="{h-8}" font-size="11" fill="#64748b" text-anchor="{anchor}">{m_num}:00</text>'
        )

    return f"""
    <div class="macro-curve-wrap">
      <div class="chart-header">
        <span class="chart-title">己方团队经济差走势</span>
        <div class="macro-state-pills">
          <span class="ms-pill ms-ahead">顺风 {ahead_m}m</span>
          <span class="ms-pill ms-even">均势 {even_m}m</span>
          <span class="ms-pill ms-def">逆风 {def_m}m</span>
        </div>
      </div>
      <svg viewBox="0 0 {w} {h}" class="line-svg">
        <defs>
          <clipPath id="above-zero-{mid}">
            <rect x="{pad_l}" y="{pad_t}" width="{w-pad_l-pad_r}" height="{max(0.0, y_zero - pad_t):.1f}"/>
          </clipPath>
          <clipPath id="below-zero-{mid}">
            <rect x="{pad_l}" y="{y_zero:.1f}" width="{w-pad_l-pad_r}" height="{max(0.0, (h - pad_b) - y_zero):.1f}"/>
          </clipPath>
          <linearGradient id="gain-grad-{mid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#10b981" stop-opacity="0.28"/>
            <stop offset="100%" stop-color="#10b981" stop-opacity="0.02"/>
          </linearGradient>
          <linearGradient id="loss-grad-{mid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#f43f5e" stop-opacity="0.02"/>
            <stop offset="100%" stop-color="#f43f5e" stop-opacity="0.26"/>
          </linearGradient>
        </defs>
        {''.join(ticks_svg)}
        <line x1="{pad_l}" y1="{y_ahead:.1f}" x2="{w-pad_r}" y2="{y_ahead:.1f}" stroke="#a7f3d0" stroke-width="1" stroke-dasharray="4,4"/>
        <text x="{pad_l-8}" y="{y_ahead+3.5:.1f}" font-size="10.5" fill="#059669" text-anchor="end" font-weight="600">+3k</text>
        <line x1="{pad_l}" y1="{y_zero:.1f}" x2="{w-pad_r}" y2="{y_zero:.1f}" stroke="#cbd5e1" stroke-width="1.3"/>
        <text x="{pad_l-8}" y="{y_zero+3.5:.1f}" font-size="10.5" fill="#64748b" text-anchor="end">0</text>
        <line x1="{pad_l}" y1="{y_def:.1f}" x2="{w-pad_r}" y2="{y_def:.1f}" stroke="#fecdd3" stroke-width="1" stroke-dasharray="4,4"/>
        <text x="{pad_l-8}" y="{y_def+3.5:.1f}" font-size="10.5" fill="#e11d48" text-anchor="end" font-weight="600">-3k</text>

        <path d="{area_d}" fill="url(#gain-grad-{mid})" clip-path="url(#above-zero-{mid})"/>
        <path d="{area_d}" fill="url(#loss-grad-{mid})" clip-path="url(#below-zero-{mid})"/>
        <path d="{spline_d}" fill="none" stroke="#10b981" stroke-width="2.4" clip-path="url(#above-zero-{mid})"/>
        <path d="{spline_d}" fill="none" stroke="#f43f5e" stroke-width="2.4" clip-path="url(#below-zero-{mid})"/>
        <polyline points="{poly_fallback}" fill="none" stroke="none"/>
      </svg>
    </div>
    """
