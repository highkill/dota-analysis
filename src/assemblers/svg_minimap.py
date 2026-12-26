"""Offline SVG Tactical Minimap (with real Dota 2 7.40+ terrain basemap) & Team Economy Advantage Curve Renderer (Module 4)."""

from __future__ import annotations

import html
from src.features.entities import MacroState, MatchFeatureBundle
from src.features.map_geometry import CLIFF_WARD_PILLARS
from src.strategies.base import fmt_clock


def _grid_to_svg(gx: float, gy: float) -> tuple[float, float]:
    """Convert Dota 2 `[64..191]` grid coordinates to `[0..256]` SVG coordinates matching OpenDota `gameCoordToUV` on `detailed_740.webp`."""
    scale = 256.0 / 127.0
    sx = max(4.0, min(252.0, (gx - 64.0) * scale))
    sy = max(4.0, min(252.0, (127.0 - (gy - 64.0)) * scale))
    return round(sx, 1), round(sy, 1)


def render_tactical_minimap_svg(
    fb: MatchFeatureBundle,
    map_image_href: str = "./assets/dota_map_740.webp",
) -> str:
    """Render 0-10m positioning heatmap + Observer/Sentry ward lifespans + L3 Death positions over the real Dota 2 terrain basemap."""
    # Cliff pillar subtle reference rings
    cliff_rings = []
    for px, py, p_cn in CLIFF_WARD_PILLARS:
        sx, sy = _grid_to_svg(px, py)
        cliff_rings.append(
            f'<circle cx="{sx}" cy="{sy}" r="6.8" fill="none" stroke="rgba(255,255,255,0.55)" stroke-width="0.9" stroke-dasharray="2,2">'
            f'<title>常规高台眼位: {html.escape(p_cn)}</title></circle>'
        )

    # 0-10m Laning Heatmap (glowing cyan-sky dots over terrain)
    heat_circles = []
    if fb.laning and fb.laning.heatmap_cells:
        max_w = max(1, max(int(c["weight"]) for c in fb.laning.heatmap_cells))
        for c in fb.laning.heatmap_cells:
            sx, sy = _grid_to_svg(float(c["x"]), float(c["y"]))
            ratio = min(1.0, int(c["weight"]) / max_w)
            rad = round(3.4 + ratio * 6.0, 1)
            alpha = round(0.22 + ratio * 0.42, 2)
            heat_circles.append(
                f'<circle cx="{sx}" cy="{sy}" r="{rad}" fill="rgba(56, 189, 248, {alpha})" stroke="rgba(255,255,255,0.18)" stroke-width="0.5"/>'
            )

    # Wards (high-contrast double-stroked pins + subtle vision ring for live observers)
    ward_marks = []
    for w in fb.wards:
        sx, sy = _grid_to_svg(w.x, w.y)
        t_str = fmt_clock(w.placed_sec)
        if w.ward_type == "observer":
            life_s = f"{w.lifespan_sec}s" if w.lifespan_sec is not None else "未知"
            if w.was_dewarded_early:
                tip = f"假眼 {t_str} ({w.zone_cn}) — 存活 {life_s} 被{w.destroyed_by_cn or '敌方'}秒反"
                ward_marks.append(
                    f'<g filter="url(#pin-shadow)">'
                    f'<circle cx="{sx}" cy="{sy}" r="5.5" fill="#ef4444" stroke="#ffffff" stroke-width="1.5"/>'
                    f'<text x="{sx}" y="{sy+2.8}" font-size="8" fill="#ffffff" text-anchor="middle" font-weight="800">×</text>'
                    f'<title>{html.escape(tip)}</title></g>'
                )
            else:
                tip = f"假眼 {t_str} ({w.zone_cn}) — 存活 {life_s} {'(非标高存活)' if not w.is_cliff_pillar else '(高台)'}"
                ward_marks.append(
                    f'<g>'
                    f'<circle cx="{sx}" cy="{sy}" r="13.5" fill="rgba(250, 204, 21, 0.14)" stroke="rgba(250, 204, 21, 0.55)" stroke-width="0.8" stroke-dasharray="2.5,2"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="5.0" fill="#facc15" stroke="#0f172a" stroke-width="1.4" filter="url(#pin-shadow)"/>'
                    f'<circle cx="{sx}" cy="{sy}" r="1.8" fill="#0f172a"/>'
                    f'<title>{html.escape(tip)}</title></g>'
                )
        else:
            tip = f"真眼 {t_str} ({w.zone_cn})"
            ward_marks.append(
                f'<rect x="{sx-3.1:.1f}" y="{sy-3.1:.1f}" width="6.2" height="6.2" rx="1" fill="#3b82f6" stroke="#ffffff" stroke-width="1.1" '
                f'transform="rotate(45 {sx} {sy})" filter="url(#pin-shadow)">'
                f'<title>{html.escape(tip)}</title></rect>'
            )

    # L3 Death Positions (white outer halo + crimson X)
    death_marks = []
    for d in fb.deaths_list:
        if d.x is not None and d.y is not None:
            sx, sy = _grid_to_svg(d.x, d.y)
            tip = f"阵亡 {fmt_clock(d.time_sec)} 被{d.killer_cn}击杀 ({'孤立无友军' if d.isolated_no_ally_1800 else '团战/交火区'})"
            death_marks.append(
                f'<g filter="url(#pin-shadow)">'
                f'<line x1="{sx-4.0}" y1="{sy-4.0}" x2="{sx+4.0}" y2="{sy+4.0}" stroke="#ffffff" stroke-width="3.6" stroke-linecap="round"/>'
                f'<line x1="{sx+4.0}" y1="{sy-4.0}" x2="{sx-4.0}" y2="{sy+4.0}" stroke="#ffffff" stroke-width="3.6" stroke-linecap="round"/>'
                f'<line x1="{sx-4.0}" y1="{sy-4.0}" x2="{sx+4.0}" y2="{sy+4.0}" stroke="#e11d48" stroke-width="2.1" stroke-linecap="round"/>'
                f'<line x1="{sx+4.0}" y1="{sy-4.0}" x2="{sx-4.0}" y2="{sy+4.0}" stroke="#e11d48" stroke-width="2.1" stroke-linecap="round"/>'
                f'<title>{html.escape(tip)}</title></g>'
            )

    side_badge = "己方:天辉(左下)" if fb.is_radiant else "己方:夜魇(右上)"
    href_esc = html.escape(map_image_href)

    return f"""
    <svg viewBox="0 0 256 290" class="minimap-svg" role="img" aria-label="Dota 2 战术地形迷你地图">
      <defs>
        <clipPath id="map-clip-{fb.match_id}">
          <rect x="2" y="2" width="252" height="252" rx="10"/>
        </clipPath>
        <filter id="pin-shadow" x="-30%" y="-30%" width="160%" height="160%">
          <feDropShadow dx="0" dy="1" stdDeviation="1.1" flood-color="#0f172a" flood-opacity="0.65"/>
        </filter>
      </defs>
      <!-- Fallback terrain canvas & real Dota 2 7.40+ basemap -->
      <rect x="2" y="2" width="252" height="252" rx="10" fill="#1e293b"/>
      <g clip-path="url(#map-clip-{fb.match_id})">
        <image href="{href_esc}" x="2" y="2" width="252" height="252" preserveAspectRatio="xMidYMid slice"/>
        <rect x="2" y="2" width="252" height="252" fill="rgba(15, 23, 42, 0.08)"/>
        <!-- Faction orientation tags -->
        <rect x="8" y="232" width="38" height="16" rx="4" fill="rgba(15,23,42,0.74)"/>
        <text x="27" y="243" font-size="9.5" fill="#4ade80" text-anchor="middle" font-weight="700">天辉</text>
        <rect x="210" y="8" width="38" height="16" rx="4" fill="rgba(15,23,42,0.74)"/>
        <text x="229" y="19" font-size="9.5" fill="#f87171" text-anchor="middle" font-weight="700">夜魇</text>
        <rect x="8" y="8" width="76" height="16" rx="4" fill="rgba(15,23,42,0.72)"/>
        <text x="46" y="19" font-size="9" fill="#f8fafc" text-anchor="middle" font-weight="600">{side_badge}</text>
        {''.join(cliff_rings)}
        {''.join(heat_circles)}
        {''.join(ward_marks)}
        {''.join(death_marks)}
      </g>
      <rect x="2" y="2" width="252" height="252" rx="10" fill="none" stroke="#cbd5e1" stroke-width="1.5"/>
      <!-- Clean Daylight Legend -->
      <g transform="translate(4, 270)" font-size="9.5" fill="#475569" font-weight="500">
        <circle cx="6" cy="-3" r="4.2" fill="rgba(56,189,248,0.75)"/><text x="13" y="0">对线热区</text>
        <circle cx="63" cy="-3" r="4" fill="#facc15" stroke="#0f172a" stroke-width="1"/><text x="70" y="0">存活假眼</text>
        <circle cx="120" cy="-3" r="4" fill="#ef4444"/><text x="127" y="0">被反假眼</text>
        <rect x="174" y="-6.2" width="5.5" height="5.5" fill="#3b82f6" transform="rotate(45 176.7 -3.4)"/><text x="183" y="0">真眼</text>
        <text x="212" y="0.5" fill="#e11d48" font-weight="800">✕</text><text x="221" y="0">阵亡点</text>
      </g>
    </svg>
    """


def render_gold_macro_curve_svg(fb: MatchFeatureBundle) -> str:
    """Render our team's minute-by-minute gold advantage curve with AHEAD (+3k) / DEFICIT (-3k) bands on bright cards."""
    if len(fb.minute_slices) < 3:
        return '<div class="empty-chart">无逐分钟经济曲线（未解析局）</div>'

    w, h = 500.0, 182.0
    pad_l, pad_r, pad_t, pad_b = 48.0, 16.0, 18.0, 26.0
    vals = [s.our_gold_adv for s in fb.minute_slices] + [3800, -3800, 0]
    vmin, vmax = float(min(vals)), float(max(vals))
    span = max(2000.0, vmax - vmin)

    n = len(fb.minute_slices)

    def xy(i: int, v: float) -> tuple[float, float]:
        x = pad_l + (w - pad_l - pad_r) * (i / max(1, n - 1))
        y = pad_t + (h - pad_t - pad_b) * (1.0 - (v - vmin) / span)
        return x, y

    _, y_zero = xy(0, 0.0)
    _, y_ahead = xy(0, 3000.0)
    _, y_def = xy(0, -3000.0)
    pts_list = [xy(i, float(s.our_gold_adv)) for i, s in enumerate(fb.minute_slices)]
    poly = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts_list)
    area_poly = f"{pts_list[0][0]:.1f},{y_zero:.1f} " + poly + f" {pts_list[-1][0]:.1f},{y_zero:.1f}"

    ahead_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.AHEAD)
    even_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.EVEN)
    def_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.DEFICIT)

    return f"""
    <div class="macro-curve-wrap">
      <div class="chart-header">
        <span><strong>己方经济差走势</strong>（顺/均/逆风时间轴）</span>
        <small>顺风 <b>{ahead_m}m</b> · 均势 <b>{even_m}m</b> · 逆风 <b>{def_m}m</b></small>
      </div>
      <svg viewBox="0 0 {w} {h}" class="line-svg">
        <defs>
          <linearGradient id="econ-grad-{fb.match_id}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#2563eb" stop-opacity="0.22"/>
            <stop offset="50%" stop-color="#2563eb" stop-opacity="0.04"/>
            <stop offset="100%" stop-color="#e11d48" stop-opacity="0.16"/>
          </linearGradient>
        </defs>
        <!-- Subtle Ahead / Deficit background bands -->
        <rect x="{pad_l}" y="{pad_t}" width="{w-pad_l-pad_r}" height="{max(0.0, y_ahead-pad_t):.1f}" fill="rgba(16, 185, 129, 0.06)"/>
        <rect x="{pad_l}" y="{y_def:.1f}" width="{w-pad_l-pad_r}" height="{max(0.0, (h-pad_b)-y_def):.1f}" fill="rgba(244, 63, 94, 0.06)"/>
        <polygon points="{area_poly}" fill="url(#econ-grad-{fb.match_id})"/>
        <line x1="{pad_l}" y1="{y_ahead:.1f}" x2="{w-pad_r}" y2="{y_ahead:.1f}" stroke="#10b981" stroke-width="1.1" stroke-dasharray="4,3"/>
        <text x="{pad_l-6}" y="{y_ahead+3.5:.1f}" font-size="10" fill="#059669" text-anchor="end" font-weight="600">+3k顺</text>
        <line x1="{pad_l}" y1="{y_zero:.1f}" x2="{w-pad_r}" y2="{y_zero:.1f}" stroke="#94a3b8" stroke-width="1.2"/>
        <text x="{pad_l-6}" y="{y_zero+3.5:.1f}" font-size="10" fill="#64748b" text-anchor="end">0</text>
        <line x1="{pad_l}" y1="{y_def:.1f}" x2="{w-pad_r}" y2="{y_def:.1f}" stroke="#f43f5e" stroke-width="1.1" stroke-dasharray="4,3"/>
        <text x="{pad_l-6}" y="{y_def+3.5:.1f}" font-size="10" fill="#e11d48" text-anchor="end" font-weight="600">-3k逆</text>
        <polyline fill="none" stroke="#2563eb" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" points="{poly}"/>
        <text x="{pad_l}" y="{h-7}" font-size="10" fill="#64748b">1:00</text>
        <text x="{(pad_l+w-pad_r)/2:.1f}" y="{h-7}" font-size="10" fill="#94a3b8" text-anchor="middle">{fb.minute_slices[len(fb.minute_slices)//2].minute}:00</text>
        <text x="{w-pad_r}" y="{h-7}" font-size="10" fill="#64748b" text-anchor="end">{fb.minute_slices[-1].minute}:00</text>
      </svg>
    </div>
    """
