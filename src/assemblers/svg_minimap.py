"""Offline SVG Tactical Minimap & Team Economy Advantage Curve Renderer (Module 4)."""

from __future__ import annotations

import html
from typing import List

from src.features.entities import MacroState, MatchFeatureBundle
from src.features.map_geometry import CLIFF_WARD_PILLARS
from src.strategies.base import fmt_clock


def _grid_to_svg(gx: float, gy: float) -> tuple[float, float]:
    """Convert Dota 2 `[64..192]` grid coordinates to `[0..256]` SVG coordinates (Y inverted: North=top)."""
    sx = max(4.0, min(252.0, (gx - 64.0) * 2.0))
    sy = max(4.0, min(252.0, 256.0 - (gy - 64.0) * 2.0))
    return round(sx, 1), round(sy, 1)


def render_tactical_minimap_svg(fb: MatchFeatureBundle) -> str:
    """Render 0-10m positioning heatmap + Observer/Sentry ward lifespans + L3 Death positions on a 256x282 SVG minimap."""
    # Cliff pillar reference rings
    cliff_rings = []
    for px, py, p_cn in CLIFF_WARD_PILLARS:
        sx, sy = _grid_to_svg(px, py)
        cliff_rings.append(
            f'<circle cx="{sx}" cy="{sy}" r="6.5" fill="none" stroke="#475569" stroke-width="0.9" stroke-dasharray="2,2">'
            f'<title>常规高台眼位: {html.escape(p_cn)}</title></circle>'
        )

    # 0-10m Laning Heatmap
    heat_circles = []
    if fb.laning and fb.laning.heatmap_cells:
        max_w = max(1, max(int(c["weight"]) for c in fb.laning.heatmap_cells))
        for c in fb.laning.heatmap_cells:
            sx, sy = _grid_to_svg(float(c["x"]), float(c["y"]))
            ratio = min(1.0, int(c["weight"]) / max_w)
            rad = round(3.0 + ratio * 5.5, 1)
            alpha = round(0.14 + ratio * 0.36, 2)
            heat_circles.append(
                f'<circle cx="{sx}" cy="{sy}" r="{rad}" fill="rgba(56, 189, 248, {alpha})"/>'
            )

    # Wards
    ward_marks = []
    for w in fb.wards:
        sx, sy = _grid_to_svg(w.x, w.y)
        t_str = fmt_clock(w.placed_sec)
        if w.ward_type == "observer":
            life_s = f"{w.lifespan_sec}s" if w.lifespan_sec is not None else "未知"
            if w.was_dewarded_early:
                tip = f"假眼 {t_str} ({w.zone_cn}) — 存活 {life_s} 被{w.destroyed_by_cn or '敌方'}反掉"
                ward_marks.append(
                    f'<g><circle cx="{sx}" cy="{sy}" r="4.8" fill="#ef4444" stroke="#0f172a" stroke-width="1"/>'
                    f'<text x="{sx}" y="{sy+2.5}" font-size="7" fill="#fff" text-anchor="middle" font-weight="bold">×</text>'
                    f'<title>{html.escape(tip)}</title></g>'
                )
            else:
                tip = f"假眼 {t_str} ({w.zone_cn}) — 存活 {life_s} {'(非标高存活)' if not w.is_cliff_pillar else '(高台)'}"
                ward_marks.append(
                    f'<circle cx="{sx}" cy="{sy}" r="4.4" fill="#facc15" stroke="#0f172a" stroke-width="1.1">'
                    f'<title>{html.escape(tip)}</title></circle>'
                )
        else:
            tip = f"真眼 {t_str} ({w.zone_cn})"
            ward_marks.append(
                f'<rect x="{sx-2.6:.1f}" y="{sy-2.6:.1f}" width="5.2" height="5.2" fill="#60a5fa" opacity="0.85" transform="rotate(45 {sx} {sy})">'
                f'<title>{html.escape(tip)}</title></rect>'
            )

    # L3 Death Positions
    death_marks = []
    for d in fb.deaths_list:
        if d.x is not None and d.y is not None:
            sx, sy = _grid_to_svg(d.x, d.y)
            tip = f"阵亡 {fmt_clock(d.time_sec)} 被{d.killer_cn}击杀 ({'孤立无友军' if d.isolated_no_ally_1800 else '交火区'})"
            death_marks.append(
                f'<g><line x1="{sx-3.5}" y1="{sy-3.5}" x2="{sx+3.5}" y2="{sy+3.5}" stroke="#f43f5e" stroke-width="2"/>'
                f'<line x1="{sx+3.5}" y1="{sy-3.5}" x2="{sx-3.5}" y2="{sy+3.5}" stroke="#f43f5e" stroke-width="2"/>'
                f'<title>{html.escape(tip)}</title></g>'
            )

    return f"""
    <svg viewBox="0 0 256 282" class="minimap-svg" role="img" aria-label="战术迷你地图">
      <rect x="2" y="2" width="252" height="252" rx="8" fill="#0f1f1c" stroke="#334155" stroke-width="1.5"/>
      <!-- River diagonal (top-left to bottom-right in screen coords: (16,30) -> (238,236)) -->
      <path d="M 18 36 Q 128 128 238 226" fill="none" stroke="#164e63" stroke-width="14" stroke-linecap="round" opacity="0.7"/>
      <!-- Lanes -->
      <polyline points="24,232 24,24 232,24" fill="none" stroke="#1e293b" stroke-width="5" opacity="0.65"/>
      <polyline points="24,232 232,232 232,24" fill="none" stroke="#1e293b" stroke-width="5" opacity="0.65"/>
      <line x1="24" y1="232" x2="232" y2="24" stroke="#1e293b" stroke-width="5" opacity="0.65"/>
      <!-- Radiant & Dire Bases -->
      <rect x="12" y="206" width="38" height="38" rx="4" fill="rgba(34,197,94,0.2)" stroke="#22c55e" stroke-width="1"/>
      <text x="31" y="229" font-size="9" fill="#86efac" text-anchor="middle">天辉</text>
      <rect x="206" y="12" width="38" height="38" rx="4" fill="rgba(239,68,68,0.2)" stroke="#ef4444" stroke-width="1"/>
      <text x="225" y="35" font-size="9" fill="#fca5a5" text-anchor="middle">夜魇</text>
      {''.join(cliff_rings)}
      {''.join(heat_circles)}
      {''.join(ward_marks)}
      {''.join(death_marks)}
      <!-- Legend -->
      <g transform="translate(8, 271)" font-size="9.5" fill="#94a3b8">
        <circle cx="5" cy="-3" r="4" fill="rgba(56,189,248,0.55)"/><text x="12" y="0">0-10m热区</text>
        <circle cx="72" cy="-3" r="3.8" fill="#facc15"/><text x="79" y="0">存活假眼</text>
        <circle cx="131" cy="-3" r="3.8" fill="#ef4444"/><text x="138" y="0">被反假眼</text>
        <rect x="188" y="-6" width="5" height="5" fill="#60a5fa"/><text x="197" y="0">真眼</text>
      </g>
    </svg>
    """


def render_gold_macro_curve_svg(fb: MatchFeatureBundle) -> str:
    """Render our team's minute-by-minute gold advantage curve with AHEAD (+3k) / DEFICIT (-3k) bands."""
    if len(fb.minute_slices) < 3:
        return '<div class="empty-chart">无逐分钟经济曲线（未解析局）</div>'

    w, h = 480.0, 175.0
    pad_l, pad_r, pad_t, pad_b = 46.0, 14.0, 20.0, 26.0
    vals = [s.our_gold_adv for s in fb.minute_slices] + [3500, -3500, 0]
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
    poly = " ".join(f"{xy(i, float(s.our_gold_adv))[0]:.1f},{xy(i, float(s.our_gold_adv))[1]:.1f}" for i, s in enumerate(fb.minute_slices))

    ahead_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.AHEAD)
    even_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.EVEN)
    def_m = sum(1 for s in fb.minute_slices if s.macro_state == MacroState.DEFICIT)

    return f"""
    <div class="macro-curve-wrap">
      <div class="chart-header">
        <span>己方视角经济差与顺/均/逆风分布</span>
        <small>顺风 {ahead_m}m · 均势 {even_m}m · 逆风 {def_m}m</small>
      </div>
      <svg viewBox="0 0 {w} {h}" class="line-svg">
        <line x1="{pad_l}" y1="{y_ahead:.1f}" x2="{w-pad_r}" y2="{y_ahead:.1f}" stroke="#34d399" stroke-width="1" stroke-dasharray="3,3"/>
        <text x="{pad_l-4}" y="{y_ahead+3:.1f}" font-size="9.5" fill="#34d399" text-anchor="end">+3k顺</text>
        <line x1="{pad_l}" y1="{y_zero:.1f}" x2="{w-pad_r}" y2="{y_zero:.1f}" stroke="#475569" stroke-width="1.2"/>
        <text x="{pad_l-4}" y="{y_zero+3:.1f}" font-size="9.5" fill="#94a3b8" text-anchor="end">0</text>
        <line x1="{pad_l}" y1="{y_def:.1f}" x2="{w-pad_r}" y2="{y_def:.1f}" stroke="#f87171" stroke-width="1" stroke-dasharray="3,3"/>
        <text x="{pad_l-4}" y="{y_def+3:.1f}" font-size="9.5" fill="#f87171" text-anchor="end">-3k逆</text>
        <polyline fill="none" stroke="#38bdf8" stroke-width="2.2" points="{poly}"/>
        <text x="{pad_l}" y="{h-6}" font-size="9.5" fill="#64748b">1:00</text>
        <text x="{w-pad_r}" y="{h-6}" font-size="9.5" fill="#64748b" text-anchor="end">{fb.minute_slices[-1].minute}:00</text>
      </svg>
    </div>
    """
