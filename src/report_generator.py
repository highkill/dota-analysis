"""Interactive HTML Dashboard, Coaching Report & Long-Term Growth Ledger Generator.
Zero external JS dependency (100% self-contained responsive HTML + SVG charts + JS tabs) so reports work permanently offline.
"""

from __future__ import annotations

import html
import json
import math
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.constants_zh import get_item_cn

CST = timezone(timedelta(hours=8))


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""))


def _build_radar_svg(scores: Dict[str, int]) -> str:
    """Render a 5-axis SVG Radar Chart comparing Player Current vs Peer (65) vs Target Divine (80) on bright cards."""
    axes = [
        ("英雄池与版本", scores.get("hero_pool", 60)),
        ("前10分钟对线", scores.get("laning", 60)),
        ("关键装Timing", scores.get("tempo_timing", 60)),
        ("团战参战与生存", scores.get("teamfight_survival", 60)),
        ("视野反制与资源", scores.get("vision_objective", 60)),
    ]
    cx, cy, radius = 190.0, 175.0, 116.0
    n = len(axes)

    def pt(idx: int, val_pct: float) -> tuple[float, float]:
        angle = -math.pi / 2 + (2 * math.pi * idx / n)
        r = radius * max(0.0, min(1.0, val_pct / 100.0))
        return cx + r * math.cos(angle), cy + r * math.sin(angle)

    grid_polys = []
    for ring in (25, 50, 65, 80, 100):
        pts = " ".join(f"{pt(i, ring)[0]:.1f},{pt(i, ring)[1]:.1f}" for i in range(n))
        stroke = "#e2e8f0" if ring not in (65, 80) else ("#94a3b8" if ring == 65 else "#f59e0b")
        dash = 'stroke-dasharray="4,3"' if ring in (65, 80) else ""
        fill = "rgba(248,250,252,0.7)" if ring == 100 else "none"
        grid_polys.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="1.1" {dash}/>')

    spokes = []
    labels = []
    for i, (label, val) in enumerate(axes):
        x_end, y_end = pt(i, 100)
        spokes.append(f'<line x1="{cx}" y1="{cy}" x2="{x_end:.1f}" y2="{y_end:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        lx, ly = pt(i, 123)
        anchor = "middle"
        if lx < cx - 25:
            anchor = "end"
        elif lx > cx + 25:
            anchor = "start"
        labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" fill="#1e293b" font-size="12" font-weight="600" text-anchor="{anchor}" dominant-baseline="middle">'
            f'{_esc(label)} ({val})</text>'
        )

    divine_pts = " ".join(f"{pt(i, 80)[0]:.1f},{pt(i, 80)[1]:.1f}" for i in range(n))
    player_pts = " ".join(f"{pt(i, v)[0]:.1f},{pt(i, v)[1]:.1f}" for i, (_, v) in enumerate(axes))
    dots = "".join(
        f'<circle cx="{pt(i, v)[0]:.1f}" cy="{pt(i, v)[1]:.1f}" r="4.5" fill="#2563eb" stroke="#ffffff" stroke-width="1.8"/>'
        for i, (_, v) in enumerate(axes)
    )

    return f"""
    <svg viewBox="0 0 380 355" class="radar-svg" role="img" aria-label="五维能力雷达图">
      {''.join(grid_polys)}
      {''.join(spokes)}
      <polygon points="{divine_pts}" fill="rgba(245, 158, 11, 0.08)" stroke="#d97706" stroke-width="1.5" stroke-dasharray="5,3"/>
      <polygon points="{player_pts}" fill="rgba(37, 99, 235, 0.18)" stroke="#2563eb" stroke-width="2.5"/>
      {dots}
      {''.join(labels)}
      <g transform="translate(16, 338)" font-size="11" fill="#475569" font-weight="500">
        <rect x="0" y="-8" width="10" height="10" rx="2" fill="rgba(37,99,235,0.28)" stroke="#2563eb" stroke-width="1.4"/>
        <text x="15" y="0">当前基线</text>
        <line x1="80" y1="-3" x2="96" y2="-3" stroke="#64748b" stroke-width="1.5" stroke-dasharray="3,2"/>
        <text x="101" y="0">万古同段(65)</text>
        <line x1="185" y1="-3" x2="201" y2="-3" stroke="#d97706" stroke-width="1.5" stroke-dasharray="4,2"/>
        <text x="206" y="0">超凡目标线(80)</text>
      </g>
    </svg>
    """


def _build_rolling_line_svg(
    rolling: List[Dict[str, Any]],
    key: str,
    title: str,
    target_line: Optional[float] = None,
    color: str = "#2563eb",
    unit: str = "",
) -> str:
    pts_raw = [(r["index"], r[key], r.get("hero_cn", ""), r.get("match_date", "")) for r in rolling if r.get(key) is not None]
    if len(pts_raw) < 2:
        return f'<div class="empty-chart">{_esc(title)}：样本不足</div>'

    w, h = 520.0, 200.0
    pad_l, pad_r, pad_t, pad_b = 46.0, 18.0, 24.0, 28.0
    vals = [float(p[1]) for p in pts_raw]
    if target_line is not None:
        vals.append(target_line)
    vmin = min(vals)
    vmax = max(vals)
    span = max(1.0, vmax - vmin)
    vmin = max(0.0, vmin - span * 0.15)
    vmax = vmax + span * 0.15

    n = len(pts_raw)

    def xy(pos_i: int, val: float) -> tuple[float, float]:
        x = pad_l + (w - pad_l - pad_r) * (pos_i / max(1, n - 1))
        y = pad_t + (h - pad_t - pad_b) * (1.0 - (val - vmin) / max(0.01, vmax - vmin))
        return x, y

    pts_xy = [xy(i, float(p[1])) for i, p in enumerate(pts_raw)]
    poly = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts_xy)
    area_poly = f"{pts_xy[0][0]:.1f},{h - pad_b:.1f} " + poly + f" {pts_xy[-1][0]:.1f},{h - pad_b:.1f}"

    grid_lines = []
    for step in range(4):
        gv = vmin + (vmax - vmin) * (step / 3.0)
        _, gy = xy(0, gv)
        grid_lines.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
            f'<text x="{pad_l - 6}" y="{gy + 4:.1f}" fill="#64748b" font-size="10.5" text-anchor="end">{gv:.1f}{unit}</text>'
        )

    target_svg = ""
    if target_line is not None:
        _, ty = xy(0, target_line)
        target_svg = (
            f'<line x1="{pad_l}" y1="{ty:.1f}" x2="{w - pad_r}" y2="{ty:.1f}" stroke="#d97706" stroke-width="1.5" stroke-dasharray="5,3"/>'
            f'<text x="{w - pad_r - 4}" y="{ty - 5:.1f}" fill="#b45309" font-size="10.5" font-weight="600" text-anchor="end">目标 {target_line}{unit}</text>'
        )

    circles = []
    for i, (idx_num, val, hcn, mdate) in enumerate(pts_raw):
        cx, cy = pts_xy[i]
        if i % max(1, n // 15) == 0 or i == n - 1:
            circles.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="3.6" fill="{color}" stroke="#ffffff" stroke-width="1.5">'
                f'<title>第{idx_num}场 ({mdate} {hcn}): {val}{unit}</title></circle>'
            )

    first_date = pts_raw[0][3]
    last_date = pts_raw[-1][3]
    last_val = pts_raw[-1][1]

    return f"""
    <div class="chart-box">
      <div class="chart-header">
        <span><strong>{_esc(title)}</strong> <small>(10场滚动均值)</small></span>
        <strong style="color:{color}">当前: {last_val}{unit}</strong>
      </div>
      <svg viewBox="0 0 {w} {h}" class="line-svg">
        <polygon points="{area_poly}" fill="{color}" fill-opacity="0.08"/>
        {''.join(grid_lines)}
        {target_svg}
        <polyline fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" points="{poly}"/>
        {''.join(circles)}
        <text x="{pad_l}" y="{h - 8}" fill="#64748b" font-size="10">最早 ({_esc(first_date)})</text>
        <text x="{w - pad_r}" y="{h - 8}" fill="#64748b" font-size="10" text-anchor="end">最新 ({_esc(last_date)})</text>
      </svg>
    </div>
    """


class ReportGenerator:
    def __init__(
        self,
        reports_dir: Path | str = "reports",
        journal_dir: Path | str = "journal",
    ) -> None:
        self.reports_dir = Path(reports_dir)
        self.journal_dir = Path(journal_dir)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.journal_dir.mkdir(parents=True, exist_ok=True)

    def generate_all(
        self,
        snapshot_tag: str,
        profile_cfg: Dict[str, Any],
        player_meta: Dict[str, Any],
        analysis: Dict[str, Any],
        rolling_series: List[Dict[str, Any]],
        halves_cmp: Dict[str, Any],
        patch_segments: List[Dict[str, Any]],
        reviews: List[Dict[str, Any]],
        snapshots_history: List[Dict[str, Any]],
        active_goals: List[Dict[str, Any]],
    ) -> Dict[str, str]:
        date_str = datetime.now(tz=CST).strftime("%Y%m%d")
        html_path = self.reports_dir / f"dashboard_{date_str}.html"
        latest_html_path = self.reports_dir / "latest_dashboard.html"
        md_report_path = self.reports_dir / f"coaching_report_{date_str}.md"
        growth_log_path = self.journal_dir / "growth_log.md"
        milestones_path = self.journal_dir / "milestones.json"

        html_content = self._render_html_dashboard(
            snapshot_tag=snapshot_tag,
            profile_cfg=profile_cfg,
            player_meta=player_meta,
            analysis=analysis,
            rolling_series=rolling_series,
            halves_cmp=halves_cmp,
            patch_segments=patch_segments,
            reviews=reviews,
            snapshots_history=snapshots_history,
            active_goals=active_goals,
        )
        html_path.write_text(html_content, encoding="utf-8")
        latest_html_path.write_text(html_content, encoding="utf-8")

        md_content = self._render_markdown_coaching_report(
            snapshot_tag=snapshot_tag,
            profile_cfg=profile_cfg,
            player_meta=player_meta,
            analysis=analysis,
            halves_cmp=halves_cmp,
            patch_segments=patch_segments,
            reviews=reviews,
            active_goals=active_goals,
        )
        md_report_path.write_text(md_content, encoding="utf-8")

        self._update_milestones_json(milestones_path, snapshot_tag, active_goals, analysis)
        self._append_or_update_growth_ledger(growth_log_path, snapshot_tag, profile_cfg, player_meta, analysis, halves_cmp, active_goals)

        return {
            "dashboard_html": str(html_path),
            "latest_dashboard_html": str(latest_html_path),
            "coaching_report_md": str(md_report_path),
            "growth_log_md": str(growth_log_path),
            "milestones_json": str(milestones_path),
        }

    def _update_milestones_json(
        self,
        milestones_path: Path,
        snapshot_tag: str,
        active_goals: List[Dict[str, Any]],
        analysis: Dict[str, Any],
    ) -> None:
        existing: Dict[str, Any] = {"history": []}
        if milestones_path.exists():
            try:
                existing = json.loads(milestones_path.read_text(encoding="utf-8"))
            except Exception:
                existing = {"history": []}

        entry = {
            "snapshot_tag": snapshot_tag,
            "updated_at": datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M:%S"),
            "dimension_scores": analysis.get("dimension_scores", {}),
            "key_metrics": analysis.get("metrics", {}),
            "goals": active_goals,
        }
        hist = [h for h in existing.get("history", []) if h.get("snapshot_tag") != snapshot_tag]
        hist.append(entry)
        existing["latest_snapshot"] = snapshot_tag
        existing["history"] = hist
        milestones_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")

    def _append_or_update_growth_ledger(
        self,
        ledger_path: Path,
        snapshot_tag: str,
        profile_cfg: Dict[str, Any],
        player_meta: Dict[str, Any],
        analysis: Dict[str, Any],
        halves_cmp: Dict[str, Any],
        active_goals: List[Dict[str, Any]],
    ) -> None:
        now_str = datetime.now(tz=CST).strftime("%Y-%m-%d %H:%M")
        m = analysis.get("metrics", {})
        scores = analysis.get("dimension_scores", {})

        header = (
            "# 个人 Dota 2 长期成长账本 (Growth Ledger)\n\n"
            f"- **账号 ID**: `{profile_cfg.get('account_id')}` ({player_meta.get('persona_name', '')})\n"
            f"- **起点分段**: {profile_cfg.get('rank_name')} (~{profile_cfg.get('estimated_mmr')} MMR) → **阶段目标**: {profile_cfg.get('target_rank_name')}\n"
            f"- **主修位置与标杆英雄**: {profile_cfg.get('primary_role_name')} | 小花仙、天涯墨客、森海飞霞(小松鼠)、风行者\n\n"
            "> 本文件采用**周期快照追加记录**，与 `data/dota_history.db` 长期数据库双轨配合。每打完 15~20 场新比赛运行 `python main.py sync && python main.py report` 即可自动追加新一期对比快照与目标验收结果。\n\n---\n"
        )

        status_icons = {
            "achieved": "✅ 已达标",
            "improving": "🟡 改善中",
            "needs_work": "❌ 待突破",
            "pending": "🎯 基线目标设定",
        }
        goal_lines = []
        for g in active_goals:
            st = status_icons.get(g.get("status", "pending"), "🎯 设定")
            goal_lines.append(
                f"- **{st}** [{g['category']}] {g['description']} "
                f"(基线: `{g.get('baseline_value')}` → 当前: `{g.get('current_value')}` | 目标: `{g['operator']} {g.get('target_value')}`)\n"
                f"  - *局内执行清单*: {g['action_plan']}"
            )

        bottleneck_lines = [
            f"{idx}. **{b['title']}** — {b['evidence']}"
            for idx, b in enumerate(analysis.get("bottlenecks", []), start=1)
        ]

        half_summary = ""
        if halves_cmp.get("available"):
            e = halves_cmp["earlier"]
            r = halves_cmp["recent"]
            d = halves_cmp["diff"]
            half_summary = (
                f"\n#### 近期趋势切片（前 {e['count']} 场 vs 最近 {r['count']} 场）\n"
                f"- 胜率：`{e['win_rate']}%` → `{r['win_rate']}%` (`{d['win_rate']:+.1f}%`)\n"
                f"- 场均死亡：`{e['avg_deaths']}` → `{r['avg_deaths']}` (`{d['avg_deaths']:+.2f}`)\n"
                f"- 参战率：`{e['avg_kp']}%` → `{r['avg_kp']}%` (`{d['avg_kp']:+.1f}%`)\n"
            )

        section = (
            f"\n## 快照 [{snapshot_tag}] — 记录时间: {now_str}\n\n"
            f"- **样本范围**: 有效对局 `{analysis['match_count']}` 场（含深度解析 `{analysis['parsed_count']}` 场） | "
            f"总胜率 `{analysis['win_rate']}%` ({analysis['wins']}胜 {analysis['losses']}负) | "
            f"4号位样本 `{analysis['pos4_count']}` 场 (胜率 `{analysis['pos4_win_rate']}%`)\n"
            f"- **五维能力评分** (65=万古同段, 80=超凡目标): "
            f"英雄池 `{scores.get('hero_pool')}` | 对线期 `{scores.get('laning')}` | "
            f"关键装Timing `{scores.get('tempo_timing')}` | 团战与生存 `{scores.get('teamfight_survival')}` | "
            f"视野与资源 `{scores.get('vision_objective')}`\n"
            f"- **核心量化基线 ({analysis['focus_label']})**: "
            f"KDA `{m.get('avg_kda')}` | 场均死亡 `{m.get('avg_deaths')}` (胜局 `{m.get('avg_deaths_win')}` / 败局 `{m.get('avg_deaths_loss')}`) | "
            f"参战率 `{m.get('avg_kp_pct')}%` | GPM/XPM `{m.get('avg_gpm')}/{m.get('avg_xpm')}` | "
            f"前10分钟死亡 `{m.get('avg_deaths_before_10')}` | 首件核心装 `{m.get('avg_first_core_min')} min` | "
            f"假眼/真眼/反眼 `{m.get('avg_obs_placed')}/{m.get('avg_sen_placed')}/{m.get('avg_obs_killed')}`\n"
            f"{half_summary}\n"
            f"#### 当期锁定的核心短板\n"
            + "\n".join(bottleneck_lines)
            + "\n\n#### 阶段量化训练目标与验收状态\n"
            + "\n".join(goal_lines)
            + "\n\n---\n"
        )

        if not ledger_path.exists():
            ledger_path.write_text(header + section, encoding="utf-8")
        else:
            current_txt = ledger_path.read_text(encoding="utf-8")
            marker = f"## 快照 [{snapshot_tag}]"
            if marker in current_txt:
                # Replace existing snapshot block with updated one
                before = current_txt.split(marker)[0]
                after_parts = current_txt.split(marker)[1].split("\n## 快照 [", 1)
                tail = ("\n## 快照 [" + after_parts[1]) if len(after_parts) > 1 else ""
                ledger_path.write_text(before.rstrip() + "\n" + section + tail, encoding="utf-8")
            else:
                ledger_path.write_text(current_txt.rstrip() + "\n" + section, encoding="utf-8")

    def _render_markdown_coaching_report(
        self,
        snapshot_tag: str,
        profile_cfg: Dict[str, Any],
        player_meta: Dict[str, Any],
        analysis: Dict[str, Any],
        halves_cmp: Dict[str, Any],
        patch_segments: List[Dict[str, Any]],
        reviews: List[Dict[str, Any]],
        active_goals: List[Dict[str, Any]],
    ) -> str:
        m = analysis.get("metrics", {})
        corr = analysis.get("win_correlations", {})
        lines = [
            f"# Dota 2 深度诊断报告与冲分训练方案 ({snapshot_tag})",
            "",
            f"- **玩家**: `{player_meta.get('persona_name', '')}` (`{profile_cfg.get('account_id')}`) | **当前分段**: {profile_cfg.get('rank_name')} → **目标**: {profile_cfg.get('target_rank_name')}",
            f"- **分析样本**: 近 `{analysis['match_count']}` 场有效对局（已剔除 RPG/活动/加速，保留天梯单双排、普通开黑及房间对黑/职业联赛；其中 `{analysis['parsed_count']}` 场含完整录像级时间轴数据）",
            f"- **总体战绩**: `{analysis['wins']}胜 {analysis['losses']}负` (**{analysis['win_rate']}%**) | **4号位战绩**: `{analysis['pos4_count']}` 场 (**{analysis['pos4_win_rate']}%**)",
            "",
            "---",
            "",
            "## 一、 队列与位置表现拆解（单排 vs 开黑 vs 对黑联赛）",
            "",
            "| 对局场景 | 场次 | 胜-负 | 胜率 | 场均死亡 | 参战率 | 平均KDA |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        for q in analysis.get("queue_breakdown", []):
            lines.append(
                f"| {q['label']} | {q['matches']} | {q['wins']}-{q['losses']} | **{q['win_rate']}%** | {q['avg_deaths']} | {q['avg_kp']}% | {q['avg_kda']} |"
            )

        lines.extend([
            "",
            "### 位置分布",
            "| 位置 | 场次 | 胜率 | 场均死亡 | 参战率 |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ])
        for r in analysis.get("role_breakdown", []):
            lines.append(f"| {r['role_name']} | {r['matches']} | **{r['win_rate']}%** | {r['avg_deaths']} | {r['avg_kp']}% |")

        lines.extend([
            "",
            "---",
            "",
            "## 二、 你自己数据里的“胜负铁律”（实证相关性）",
            "",
        ])
        ld = corr.get("low_death_le_6", {})
        hd = corr.get("high_death_ge_7", {})
        if ld.get("win_rate") is not None and hd.get("win_rate") is not None:
            lines.append(f"- **生存决定胜率**: 当你单场死亡 `≤ 6 次`（{ld['games']}场）时胜率高达 **{ld['win_rate']}%**；一旦死亡 `≥ 7 次`（{hd['games']}场），胜率变为 **{hd['win_rate']}%**。")
        fc = corr.get("fast_core_le_17m", {})
        sc = corr.get("slow_core_gt_17m", {})
        if fc.get("win_rate") is not None and sc.get("win_rate") is not None:
            lines.append(f"- **首件核心装 Timing 效应**: 17 分钟内做出第一件功能/先手装（{fc['games']}场）时胜率 **{fc['win_rate']}%**；晚于 17 分钟（{sc['games']}场）胜率 **{sc['win_rate']}%**。")
        hk = corr.get("high_kp_ge_60", {})
        lk = corr.get("low_kp_lt_60", {})
        if hk.get("win_rate") is not None and lk.get("win_rate") is not None:
            lines.append(f"- **游走连接效率**: 参战率 `≥ 60%`（{hk['games']}场）时胜率 **{hk['win_rate']}%**；参战率 `< 60%`（{lk['games']}场）时胜率 **{lk['win_rate']}%**。")

        lines.extend([
            "",
            "---",
            "",
            "## 三、 四大标杆 4 号位英雄：三层科学对标诊断",
            "",
        ])
        for ev in analysis.get("benchmark_hero_evals", []):
            guide = ev.get("guide") or {}
            lines.append(f"### {ev['hero_cn']} ({ev.get('en_name', '')})")
            if ev["matches_played"] == 0:
                lines.append("- **近期样本**: 近 60 场未使用该英雄（本地高分段 4 号位版本标杆已建档就绪，可直接参考下方出装与节奏模板投入练习）。")
            else:
                t2 = ev["tier2_comparison"]
                c_min_str = f"{ev['avg_first_core_sec'] / 60:.1f} 分钟" if ev.get("avg_first_core_sec") else "未解析"
                lines.append(
                    f"- **个人近期战绩**: `{ev['matches_played']}` 场 (`{ev['wins']}胜 {ev['losses']}负`, 胜率 **{round(ev['win_rate']*100,1)}%**) | "
                    f"场均死亡 `{ev['avg_deaths']}` | 参战率 `{round(ev['avg_kp']*100,1)}%` | 首件核心装 `{c_min_str}`"
                )
                lines.append(
                    f"- **分位定量对标**: GPM `{t2['gpm']['player']}` (分位 `{round(t2['gpm']['percentile']*100)}%`, 同段标尺 `{t2['gpm']['peer_target']}` / 超凡标尺 `{t2['gpm']['divine_target']}`) | "
                    f"每分钟伤害 `{t2['damage_per_min']['player']}` (分位 `{round(t2['damage_per_min']['percentile']*100)}%`) | "
                    f"每分钟控制 `{t2['stuns_per_min']['player']}s` (分位 `{round(t2['stuns_per_min']['percentile']*100)}%`)"
                )
                for fd in ev.get("tier3_findings", []):
                    lines.append(f"- **高分标杆纠偏**: {fd}")
            if guide:
                lines.append(f"- **当前版本高分(7k-8.5k) 4号位模板**:")
                lines.append(f"  - *推荐命石*: **{guide.get('recommended_facet', '')}** — {guide.get('facet_reason', '')}")
                lines.append(f"  - *主流加点*: `{guide.get('skill_build', '')}`")
                lines.append(f"  - *核心出装与变招*: {guide.get('item_progression_summary', '')}")
                lines.append(f"  - *高分可迁移细节*: {guide.get('high_mmr_habits', '')}")
            lines.append("")

        lines.extend([
            "---",
            "",
            "## 四、 Top 核心短板与两周可执行提分计划",
            "",
        ])
        for idx, b in enumerate(analysis.get("bottlenecks", []), start=1):
            lines.append(f"### 短板 {idx}：{b['title']}")
            lines.append(f"- **数据证据**：{b['evidence']}")
            lines.append(f"- **实战改进方案**：{b['fix']}")
            lines.append("")

        lines.append("### 未来 15~20 场量化验收指标（已写入 `dota_history.db` 与 `milestones.json`）")
        for g in active_goals:
            lines.append(f"- **[ {g['category']} ]** {g['description']}")
            lines.append(f"  - 执行动作：{g['action_plan']}")

        lines.extend([
            "",
            "---",
            "",
            "## 五、 重点典型对局深度复盘（带分路语境校准）",
            "",
        ])
        for rv in reviews:
            res_tag = "胜利" if rv["win"] else "失利"
            lines.append(
                f"### [{rv['archetype']}] Match `{rv['match_id']}` — {rv['hero_cn']} ({res_tag}, {rv['duration_min']}分钟, {rv['queue_label']})"
            )
            lines.append(
                f"- **面板概览**: KDA `{rv['kda_str']}` (`{rv['kda_ratio']}`) | 参战率 `{rv['kp_pct']}%` | GPM/XPM `{rv['gpm']}/{rv['xpm']}` | 伤害占比 `{rv['damage_share_pct']}%` | 命石 `{rv['facet_name']}`"
            )
            lines.append(f"- **对线语境**: {rv['matchup_str']}")
            if rv["timings"]:
                t_str = " → ".join(f"{t['item_cn']}({t['time_str']})" for t in rv["timings"])
                lines.append(f"- **关键装备时间轴**: {t_str}")
            elif rv["final_items_cn"]:
                lines.append(f"- **终局装备**: {'、'.join(rv['final_items_cn'])}")
            if rv["deaths_timeline"]:
                d_str = "，".join(f"{d['time_str']} 被{d['killer_cn']}击杀" for d in rv["deaths_timeline"][:8])
                lines.append(f"- **阵亡时间点**: {d_str}")
            for nt in rv["notes"]:
                lines.append(f"- {nt}")
            lines.append("")

        return "\n".join(lines)

    def _render_html_dashboard(
        self,
        snapshot_tag: str,
        profile_cfg: Dict[str, Any],
        player_meta: Dict[str, Any],
        analysis: Dict[str, Any],
        rolling_series: List[Dict[str, Any]],
        halves_cmp: Dict[str, Any],
        patch_segments: List[Dict[str, Any]],
        reviews: List[Dict[str, Any]],
        snapshots_history: List[Dict[str, Any]],
        active_goals: List[Dict[str, Any]],
    ) -> str:
        m = analysis.get("metrics", {})
        corr = analysis.get("win_correlations", {})
        radar_svg = _build_radar_svg(analysis.get("dimension_scores", {}))

        chart_wr = _build_rolling_line_svg(rolling_series, "rolling_win_rate", "胜率趋势", target_line=55.0, color="#34d399", unit="%")
        chart_deaths = _build_rolling_line_svg(rolling_series, "rolling_deaths", "场均死亡趋势 (越低越好)", target_line=6.0, color="#f87171", unit="")
        chart_kp = _build_rolling_line_svg(rolling_series, "rolling_kp", "参战率趋势", target_line=63.0, color="#38bdf8", unit="%")
        chart_core = _build_rolling_line_svg(rolling_series, "rolling_first_core_min", "首件核心装时间 (越早越好)", target_line=15.5, color="#c084fc", unit="m")

        # Queue rows
        queue_rows = "".join(
            f"<tr><td>{_esc(q['label'])}</td><td>{q['matches']}</td><td>{q['wins']}-{q['losses']}</td>"
            f"<td class='{'good' if q['win_rate']>=52 else ('bad' if q['win_rate']<48 else '')}'>{q['win_rate']}%</td>"
            f"<td>{q['avg_deaths']}</td><td>{q['avg_kp']}%</td><td>{q['avg_kda']}</td></tr>"
            for q in analysis.get("queue_breakdown", [])
        )

        # Hero matrix rows
        hero_rows = "".join(
            f"<tr><td><strong>{_esc(h['hero_cn'])}</strong></td><td>{h['primary_role']}号位</td><td>{h['matches']}</td>"
            f"<td>{h['wins']}-{h['losses']}</td>"
            f"<td class='{'good' if h['win_rate']>=55 else ('bad' if h['win_rate']<=42 else '')}'>{h['win_rate']}%</td>"
            f"<td>{h['avg_kda']}</td><td>{h['avg_deaths']}</td><td>{h['avg_kp']}%</td><td>{h['avg_gpm']}</td></tr>"
            for h in analysis.get("hero_matrix", [])[:18]
        )

        # Benchmark Hero Cards
        bench_cards = []
        for ev in analysis.get("benchmark_hero_evals", []):
            guide = ev.get("guide") or {}
            if ev["matches_played"] > 0:
                t2 = ev["tier2_comparison"]
                wr_pct = round(ev["win_rate"] * 100, 1)
                core_str = f"{ev['avg_first_core_sec']/60:.1f}m" if ev.get("avg_first_core_sec") else "未解析"
                stats_html = f"""
                <div class="bh-stats">
                  <div><span>场次 / 胜率</span><strong>{ev['matches_played']}场 ({wr_pct}%)</strong></div>
                  <div><span>场均死亡</span><strong>{ev['avg_deaths']}</strong></div>
                  <div><span>参战率</span><strong>{round(ev['avg_kp']*100, 1)}%</strong></div>
                  <div><span>首件核心装</span><strong>{core_str}</strong></div>
                  <div><span>伤害分位</span><strong>{round(t2['damage_per_min']['percentile']*100)}%</strong></div>
                  <div><span>控制分位</span><strong>{round(t2['stuns_per_min']['percentile']*100)}%</strong></div>
                </div>
                <ul class="bh-findings">
                  {''.join(f'<li>{_esc(fd)}</li>' for fd in ev.get('tier3_findings', []))}
                </ul>
                """
            else:
                stats_html = '<div class="bh-empty">近60场暂无出场记录 — 已为你备好当前版本高分4号位标杆模板</div>'

            guide_html = ""
            if guide:
                guide_html = f"""
                <div class="bh-guide">
                  <div><span class="tag">高分推荐命石</span> <strong>{_esc(guide.get('recommended_facet'))}</strong> — {_esc(guide.get('facet_reason'))}</div>
                  <div><span class="tag">主流加点</span> {_esc(guide.get('skill_build'))}</div>
                  <div><span class="tag">出装路线与变招</span> {_esc(guide.get('item_progression_summary'))}</div>
                  <div><span class="tag">7k-8.5k实战习惯</span> {_esc(guide.get('high_mmr_habits'))}</div>
                </div>
                """
            bench_cards.append(
                f"""
                <div class="card bh-card">
                  <h3>{_esc(ev['hero_cn'])} <small>{_esc(ev.get('en_name', ''))}</small></h3>
                  {stats_html}
                  {guide_html}
                </div>
                """
            )

        # Bottlenecks & Goals
        bottleneck_html = "".join(
            f"""
            <div class="bottleneck-item">
              <div class="bn-head"><span class="bn-rank">TOP {i}</span> <strong>{_esc(b['title'])}</strong></div>
              <div class="bn-ev">{_esc(b['evidence'])}</div>
              <div class="bn-fix"><strong>实战解法：</strong>{_esc(b['fix'])}</div>
            </div>
            """
            for i, b in enumerate(analysis.get("bottlenecks", []), start=1)
        )

        goal_rows = "".join(
            f"""
            <div class="goal-card">
              <div class="goal-top">
                <span class="tag">{_esc(g['category'])}</span>
                <span class="goal-status status-{_esc(g.get('status', 'pending'))}">{_esc(g.get('status', 'pending').upper())}</span>
              </div>
              <h4>{_esc(g['description'])}</h4>
              <div class="goal-nums">基线: <strong>{g.get('baseline_value')}</strong> → 当前: <strong>{g.get('current_value')}</strong> | 验收线: <strong>{g['operator']} {g.get('target_value')}</strong></div>
              <p>{_esc(g['action_plan'])}</p>
            </div>
            """
            for g in active_goals
        )

        # Reviews HTML
        review_cards = []
        for rv in reviews:
            badge_cls = "win-badge" if rv["win"] else "loss-badge"
            badge_txt = "胜利" if rv["win"] else "失利"
            timings_html = (
                "<div class='timeline-chips'>"
                + "".join(f"<span class='chip'>{_esc(t['item_cn'])} <b>{t['time_str']}</b></span>" for t in rv["timings"])
                + "</div>"
                if rv["timings"]
                else (
                    "<div class='timeline-chips'>终局装备："
                    + "".join(f"<span class='chip'>{_esc(it)}</span>" for it in rv["final_items_cn"])
                    + "</div>"
                )
            )
            deaths_html = (
                "<div class='death-chips'>阵亡节点："
                + "".join(f"<span class='dchip'>{d['time_str']} ({_esc(d['killer_cn'])})</span>" for d in rv["deaths_timeline"][:9])
                + "</div>"
                if rv["deaths_timeline"]
                else ""
            )
            notes_html = "".join(f"<li>{_esc(nt)}</li>" for nt in rv["notes"])
            review_cards.append(
                f"""
                <div class="card review-card">
                  <div class="rv-header">
                    <div>
                      <span class="tag">{_esc(rv['archetype'])}</span>
                      <span class="{badge_cls}">{badge_txt}</span>
                      <strong>{_esc(rv['hero_cn'])}</strong>
                      <small>Match #{rv['match_id']} · {_esc(rv['match_date'])} · {rv['duration_min']}分钟 · {_esc(rv['queue_label'])}</small>
                    </div>
                    <div class="rv-kda">KDA {rv['kda_str']} | 参战 {rv['kp_pct']}% | GPM {rv['gpm']}</div>
                  </div>
                  <div class="rv-sub">分路语境：<strong>{_esc(rv['matchup_str'])}</strong> | 命石：{_esc(rv['facet_name'] or '默认')}</div>
                  {timings_html}
                  {deaths_html}
                  <ul class="rv-notes">{notes_html}</ul>
                </div>
                """
            )

        # Snapshots History Table
        snap_rows = "".join(
            f"<tr><td>{_esc(s['snapshot_tag'])}</td><td>{_esc(s['created_at'][:16])}</td><td>{s['match_count']}</td>"
            f"<td>{s['win_rate']}%</td><td>{s['pos4_win_rate']}%</td><td>{s['avg_deaths']}</td>"
            f"<td>{round((s['avg_kp'] or 0)*100,1) if (s.get('avg_kp') or 0) <= 1.5 else s.get('avg_kp')}%</td>"
            f"<td>{round((s['avg_first_core_sec'] or 0)/60.0, 1) if s.get('avg_first_core_sec') else '-'}m</td></tr>"
            for s in snapshots_history
        )

        ld = corr.get("low_death_le_6", {})
        hd = corr.get("high_death_ge_7", {})
        fc = corr.get("fast_core_le_17m", {})
        sc = corr.get("slow_core_gt_17m", {})

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Dota 2 个人长期诊断与4号位冲分仪表盘 — {_esc(player_meta.get('persona_name'))}</title>
<style>
  :root {{
    --bg: #0b1120; --panel: #131c31; --panel-2: #1a2642; --border: #263554;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #38bdf8; --gold: #f59e0b;
    --good: #34d399; --bad: #f87171; --purple: #c084fc;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height: 1.55; }}
  .container {{ max-width: 1280px; margin: 0 auto; padding: 24px 20px 60px; }}
  header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px; padding-bottom: 18px; border-bottom: 1px solid var(--border); margin-bottom: 20px; }}
  header h1 {{ margin: 0; font-size: 22px; color: #f8fafc; }}
  header .sub {{ color: var(--muted); font-size: 13px; margin-top: 4px; }}
  .pill-bar {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .tab-btn {{ background: var(--panel); color: var(--muted); border: 1px solid var(--border); padding: 8px 16px; border-radius: 8px; cursor: pointer; font-size: 13px; font-weight: 600; transition: all .15s; }}
  .tab-btn.active, .tab-btn:hover {{ background: #1e3a5f; color: #fff; border-color: var(--accent); }}
  .tab-pane {{ display: none; }}
  .tab-pane.active {{ display: block; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-bottom: 20px; }}
  .kpi {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .kpi span {{ display: block; font-size: 12px; color: var(--muted); }}
  .kpi strong {{ display: block; font-size: 22px; margin-top: 4px; color: #fff; }}
  .kpi small {{ font-size: 11px; color: var(--muted); }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1.35fr; gap: 16px; margin-bottom: 20px; }}
  .charts-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; margin-bottom: 20px; }}
  @media (max-width: 920px) {{ .grid-2, .charts-grid {{ grid-template-columns: 1fr; }} }}
  .card {{ background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 18px; margin-bottom: 16px; }}
  .card h2, .card h3 {{ margin-top: 0; font-size: 16px; color: #f8fafc; }}
  .radar-svg {{ width: 100%; max-width: 390px; display: block; margin: 0 auto; }}
  .bottleneck-item {{ background: var(--panel-2); border-left: 3px solid var(--gold); padding: 12px 14px; border-radius: 6px; margin-bottom: 10px; }}
  .bn-rank {{ background: var(--gold); color: #0f172a; font-weight: 700; font-size: 11px; padding: 2px 6px; border-radius: 4px; margin-right: 6px; }}
  .bn-ev {{ font-size: 12.5px; color: #cbd5e1; margin: 6px 0; }}
  .bn-fix {{ font-size: 12.5px; color: #93c5fd; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 9px 10px; text-align: left; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-weight: 600; font-size: 12px; }}
  .good {{ color: var(--good); font-weight: 600; }}
  .bad {{ color: var(--bad); font-weight: 600; }}
  .tag {{ display: inline-block; background: #1e3a5f; color: var(--accent); padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; margin-right: 6px; }}
  .bh-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(520px, 1fr)); gap: 16px; }}
  .bh-stats {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; background: var(--panel-2); padding: 10px; border-radius: 8px; margin-bottom: 10px; font-size: 12px; }}
  .bh-stats span {{ display: block; color: var(--muted); font-size: 11px; }}
  .bh-findings {{ margin: 8px 0 10px; padding-left: 18px; font-size: 12.5px; color: #fcd34d; }}
  .bh-guide {{ border-top: 1px dashed var(--border); padding-top: 10px; font-size: 12.5px; display: flex; flex-direction: column; gap: 6px; }}
  .bh-empty {{ background: var(--panel-2); padding: 10px; border-radius: 8px; color: var(--muted); font-size: 12.5px; margin-bottom: 10px; }}
  .chart-box {{ background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }}
  .chart-header {{ display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 6px; }}
  .line-svg {{ width: 100%; height: auto; display: block; }}
  .goals-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
  .goal-card {{ background: var(--panel-2); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }}
  .goal-card h4 {{ margin: 8px 0 6px; font-size: 14px; }}
  .goal-card p {{ margin: 8px 0 0; font-size: 12px; color: var(--muted); }}
  .goal-top {{ display: flex; justify-content: space-between; align-items: center; }}
  .goal-nums {{ font-size: 12px; color: #cbd5e1; }}
  .goal-status {{ font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 4px; background: #334155; }}
  .status-achieved {{ background: rgba(52,211,153,0.2); color: var(--good); }}
  .status-improving {{ background: rgba(245,158,11,0.2); color: var(--gold); }}
  .rv-header {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }}
  .rv-header small {{ color: var(--muted); margin-left: 8px; }}
  .rv-kda {{ font-weight: 600; color: var(--accent); font-size: 13px; }}
  .rv-sub {{ font-size: 12.5px; color: var(--muted); margin-bottom: 8px; }}
  .win-badge {{ background: rgba(52,211,153,0.2); color: var(--good); padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 700; margin-right: 6px; }}
  .loss-badge {{ background: rgba(248,113,113,0.2); color: var(--bad); padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 700; margin-right: 6px; }}
  .timeline-chips, .death-chips {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; font-size: 12px; align-items: center; }}
  .chip {{ background: var(--panel-2); border: 1px solid var(--border); padding: 2px 8px; border-radius: 14px; font-size: 11.5px; }}
  .dchip {{ background: rgba(248,113,113,0.12); border: 1px solid rgba(248,113,113,0.3); color: #fca5a5; padding: 2px 8px; border-radius: 14px; font-size: 11.5px; }}
  .rv-notes {{ margin: 8px 0 0; padding-left: 18px; font-size: 13px; }}
  .rv-notes li {{ margin-bottom: 4px; }}
</style>
</head>
<body>
<div class="container">
  <header>
    <div>
      <h1>Dota 2 个人长期追踪与 4 号位冲分仪表盘</h1>
      <div class="sub">
        玩家：<strong>{_esc(player_meta.get('persona_name'))}</strong> (ID: {profile_cfg.get('account_id')}) ·
        当前分段：{_esc(profile_cfg.get('rank_name'))} → 目标：{_esc(profile_cfg.get('target_rank_name'))} ·
        快照：<code>{_esc(snapshot_tag)}</code> (最新版本 {_esc(player_meta.get('latest_patch'))})
      </div>
    </div>
    <div class="pill-bar">
      <button class="tab-btn active" onclick="switchTab('overview', this)">当期五维诊断</button>
      <button class="tab-btn" onclick="switchTab('benchmarks', this)">四大标杆英雄对标</button>
      <button class="tab-btn" onclick="switchTab('reviews', this)">重点场次深度复盘</button>
      <button class="tab-btn" onclick="switchTab('trends', this)">长期趋势与成长账本</button>
    </div>
  </header>

  <div class="kpi-grid">
    <div class="kpi"><span>有效样本总胜率</span><strong>{analysis['win_rate']}%</strong><small>{analysis['wins']}胜 {analysis['losses']}负 (共{analysis['match_count']}场 / 解析{analysis['parsed_count']}场)</small></div>
    <div class="kpi"><span>主修 4号位胜率</span><strong>{analysis['pos4_win_rate']}%</strong><small>共识别 {analysis['pos4_count']} 场 4号位对局</small></div>
    <div class="kpi"><span>场均死亡 (胜/败对比)</span><strong>{m.get('avg_deaths')}</strong><small>胜局 {m.get('avg_deaths_win')} 次 vs 败局 {m.get('avg_deaths_loss')} 次</small></div>
    <div class="kpi"><span>场均参战率 (KP)</span><strong>{m.get('avg_kp_pct')}%</strong><small>超凡4号位目标 ≥ 63%</small></div>
    <div class="kpi"><span>首件核心装 Timing</span><strong>{m.get('avg_first_core_min') or '-'} min</strong><small>高分4号位标杆 14.5~16.0m</small></div>
    <div class="kpi"><span>视野 (假眼/真眼/反眼)</span><strong>{m.get('avg_obs_placed') or '-'} / {m.get('avg_sen_placed') or '-'} / {m.get('avg_obs_killed') or '-'}</strong><small>前10分钟死亡: {m.get('avg_deaths_before_10') or '-'}</small></div>
  </div>

  <!-- TAB 1: OVERVIEW -->
  <div id="tab-overview" class="tab-pane active">
    <div class="grid-2">
      <div class="card">
        <h2>五维能力雷达 (对标万古同段 65 / 超凡目标 80)</h2>
        {radar_svg}
        <div style="font-size:12.5px; color:var(--muted); margin-top:8px;">
          <strong>自身胜负铁律：</strong>
          死亡≤6次时胜率 <b class="good">{ld.get('win_rate') if ld.get('win_rate') is not None else '-'}%</b> (≥7次时 <b class="bad">{hd.get('win_rate') if hd.get('win_rate') is not None else '-'}%</b>)；
          首件核心装≤17分钟胜率 <b class="good">{fc.get('win_rate') if fc.get('win_rate') is not None else '-'}%</b> (&gt;17分钟 <b class="bad">{sc.get('win_rate') if sc.get('win_rate') is not None else '-'}%</b>)。
        </div>
      </div>
      <div class="card">
        <h2>最高优先级提分短板 (按胜率影响排序)</h2>
        {bottleneck_html}
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>队列场景拆解 (单排 / 开黑 / 对黑联赛)</h3>
        <table>
          <thead><tr><th>场景类型</th><th>场次</th><th>胜-负</th><th>胜率</th><th>场均死</th><th>参战率</th><th>KDA</th></tr></thead>
          <tbody>{queue_rows}</tbody>
        </table>
      </div>
      <div class="card">
        <h3>近期英雄池表现矩阵 (共使用 {analysis['unique_heroes']} 个英雄)</h3>
        <table>
          <thead><tr><th>英雄</th><th>常打位置</th><th>场次</th><th>胜-负</th><th>胜率</th><th>KDA</th><th>场均死</th><th>参战率</th><th>GPM</th></tr></thead>
          <tbody>{hero_rows}</tbody>
        </table>
      </div>
    </div>
  </div>

  <!-- TAB 2: BENCHMARKS -->
  <div id="tab-benchmarks" class="tab-pane">
    <div class="bh-grid">
      {''.join(bench_cards)}
    </div>
  </div>

  <!-- TAB 3: DEEP REVIEWS -->
  <div id="tab-reviews" class="tab-pane">
    {''.join(review_cards)}
  </div>

  <!-- TAB 4: LONG-TERM TRENDS & GOALS -->
  <div id="tab-trends" class="tab-pane">
    <div class="card">
      <h2>阶段量化训练目标看板 (持久化于 SQLite & milestones.json)</h2>
      <div class="goals-grid">{goal_rows}</div>
    </div>
    <div class="charts-grid">
      {chart_wr}
      {chart_deaths}
      {chart_kp}
      {chart_core}
    </div>
    <div class="card">
      <h3>历史周期快照归档 (Long-Term Snapshots)</h3>
      <table>
        <thead><tr><th>快照标识</th><th>记录时间</th><th>样本数</th><th>总胜率</th><th>4号位胜率</th><th>场均死亡</th><th>参战率</th><th>首件核心装</th></tr></thead>
        <tbody>{snap_rows}</tbody>
      </table>
    </div>
  </div>
</div>
<script>
function switchTab(tabId, btn) {{
  document.querySelectorAll('.tab-pane').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(el => el.classList.remove('active'));
  document.getElementById('tab-' + tabId).classList.add('active');
  btn.classList.add('active');
}}
</script>
</body>
</html>
"""
