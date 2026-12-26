"""V2 Dashboard, Coaching Report & Long-Term Growth Ledger Assemblers (Module 4).
Daylight Tactical Studio Edition:
  - Bright, refined porcelain-and-slate visual design
  - Distinct, collapsible Match Dossier Summary Cards on Tab 1 (with Expand All / Collapse All + Result Filters + Direct Jump to Standalone Dossier)
  - Real Dota 2 7.40+ terrain basemap in `reports/assets/dota_map_740.webp`
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.assemblers.match_review_assembler import (
    DeepMatchReviewAssembler,
    SHARED_V2_REVIEW_CSS,
    ensure_minimap_asset,
)
from src.features.entities import MatchFeatureBundle
from src.report_generator import _build_radar_svg, _build_rolling_line_svg
from src.strategies.base import MatchStrategyReport

CST = timezone(timedelta(hours=8))


def _esc(v: Any) -> str:
    return html.escape(str(v if v is not None else ""))


class V2ReportAssembler:
    def __init__(
        self,
        reports_dir: Path | str = "reports",
        journal_dir: Path | str = "journal",
    ) -> None:
        self.reports_dir = Path(reports_dir)
        self.matches_report_dir = self.reports_dir / "matches"
        self.journal_dir = Path(journal_dir)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.matches_report_dir.mkdir(parents=True, exist_ok=True)
        self.journal_dir.mkdir(parents=True, exist_ok=True)
        self.match_asm = DeepMatchReviewAssembler()

    def render_all(
        self,
        snapshot_tag: str,
        profile_cfg: Dict[str, Any],
        player_meta: Dict[str, Any],
        analysis: Dict[str, Any],
        rolling_series: List[Dict[str, Any]],
        halves_cmp: Dict[str, Any],
        deep_reviews: List[Tuple[str, MatchFeatureBundle, MatchStrategyReport]],
        snapshots_history: List[Dict[str, Any]],
        active_goals: List[Dict[str, Any]],
    ) -> Dict[str, str]:
        ensure_minimap_asset(self.reports_dir)

        date_str = datetime.now(tz=CST).strftime("%Y%m%d")
        html_path = self.reports_dir / f"dashboard_{date_str}.html"
        latest_html_path = self.reports_dir / "latest_dashboard.html"
        md_report_path = self.reports_dir / f"coaching_report_{date_str}.md"
        growth_log_path = self.journal_dir / "growth_log.md"
        milestones_path = self.journal_dir / "milestones.json"

        # 1. Generate standalone deep match review files & collapsible summary cards
        review_html_cards: List[str] = []
        review_md_blocks: List[str] = []
        for idx, (tag_label, fb, s_rep) in enumerate(deep_reviews, start=1):
            self.match_asm.save_standalone_match_files(
                fb, s_rep, out_dir=self.matches_report_dir, archetype_tag=tag_label
            )
            rel_link = f"./matches/match_{fb.match_id}.html"
            review_html_cards.append(
                self.match_asm.assemble_html_card(
                    fb,
                    s_rep,
                    archetype_tag=tag_label,
                    standalone_link=rel_link,
                    card_index=idx,
                    default_expanded=False,
                    map_image_href="./assets/dota_map_740.webp",
                )
            )
            review_md_blocks.append(
                self.match_asm.assemble_markdown(fb, s_rep, archetype_tag=tag_label)
            )

        # 2. Render Dashboard HTML
        dash_html = self._build_dashboard_html(
            snapshot_tag=snapshot_tag,
            profile_cfg=profile_cfg,
            player_meta=player_meta,
            analysis=analysis,
            rolling_series=rolling_series,
            review_html_cards=review_html_cards,
            snapshots_history=snapshots_history,
            active_goals=active_goals,
        )
        html_path.write_text(dash_html, encoding="utf-8")
        latest_html_path.write_text(dash_html, encoding="utf-8")

        # 3. Render Coaching Markdown Report
        md_report = self._build_coaching_markdown(
            snapshot_tag=snapshot_tag,
            profile_cfg=profile_cfg,
            player_meta=player_meta,
            analysis=analysis,
            active_goals=active_goals,
            review_md_blocks=review_md_blocks,
        )
        md_report_path.write_text(md_report, encoding="utf-8")

        # 4. Update Milestones JSON & Symmetric Growth Ledger
        self._write_milestones(milestones_path, snapshot_tag, analysis, active_goals)
        self._write_growth_ledger(growth_log_path, snapshot_tag, profile_cfg, player_meta, analysis, halves_cmp, active_goals)

        return {
            "dashboard_html": str(html_path),
            "latest_dashboard_html": str(latest_html_path),
            "coaching_report_md": str(md_report_path),
            "growth_log_md": str(growth_log_path),
            "milestones_json": str(milestones_path),
            "deep_match_reviews_count": str(len(deep_reviews)),
        }

    def _write_milestones(
        self,
        milestones_path: Path,
        snapshot_tag: str,
        analysis: Dict[str, Any],
        active_goals: List[Dict[str, Any]],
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
            "tactical_summary": analysis.get("tactical_summary", {}),
            "key_metrics": analysis.get("metrics", {}),
            "global_strengths": analysis.get("global_strengths", []),
            "goals": active_goals,
        }
        hist = [h for h in existing.get("history", []) if h.get("snapshot_tag") != snapshot_tag]
        hist.append(entry)
        existing["latest_snapshot"] = snapshot_tag
        existing["history"] = hist
        milestones_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")

    def _write_growth_ledger(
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
        tsum = analysis.get("tactical_summary", {})

        header = (
            "# 个人 Dota 2 长期成长账本 (Growth Ledger — V2 双向战术版)\n\n"
            f"- **账号 ID**: `{profile_cfg.get('account_id')}` ({player_meta.get('persona_name', '')})\n"
            f"- **起点分段**: {profile_cfg.get('rank_name')} (~{profile_cfg.get('estimated_mmr')} MMR) → **阶段目标**: {profile_cfg.get('target_rank_name')}\n"
            f"- **主修位置与标杆英雄**: {profile_cfg.get('primary_role_name')} | 小花仙、天涯墨客、森海飞霞(小松鼠)、风行者\n\n"
            "> 本账本与 `data/dota_history.db` 长期库双轨配合，每期同时记录 **【继续保持的优势高光】**、**【五大局势过程评分】** 与 **【核心短板目标验收】**。\n\n---\n"
        )

        strength_lines = [
            f"{i}. **{s['title']}** — {s['evidence']}\n   - *保持动作*: {s['keep_doing']}"
            for i, s in enumerate(analysis.get("global_strengths", []), start=1)
        ] or ["- 基线建立中"]

        bottleneck_lines = [
            f"{i}. **{b['title']}** — {b['evidence']}\n   - *改进方案*: {b['fix']}"
            for i, b in enumerate(analysis.get("bottlenecks", []), start=1)
        ]

        status_icons = {"achieved": "✅ 已达标", "improving": "🟡 改善中", "needs_work": "❌ 待突破", "pending": "🎯 目标设定"}
        goal_lines = [
            f"- **{status_icons.get(g.get('status', 'pending'), '🎯 设定')}** [{g['category']}] {g['description']} "
            f"(基线: `{g.get('baseline_value')}` → 当前: `{g.get('current_value')}` | 目标: `{g['operator']} {g.get('target_value')}`)\n"
            f"  - *局内执行清单*: {g['action_plan']}"
            for g in active_goals
        ]

        section = (
            f"\n## 快照 [{snapshot_tag}] — 记录时间: {now_str}\n\n"
            f"- **样本范围**: 有效对局 `{analysis['match_count']}` 场（深度战术评估 `{tsum.get('deep_evaluated_count', analysis['parsed_count'])}` 场） | "
            f"总胜率 `{analysis['win_rate']}%` ({analysis['wins']}胜 {analysis['losses']}负) | 4号位 `{analysis['pos4_count']}` 场 (**{analysis['pos4_win_rate']}%**)\n"
            f"- **宏观五维评分** (65=万古同段, 80=超凡目标): 英雄池 `{scores.get('hero_pool')}` | 对线 `{scores.get('laning')}` | "
            f"关键装Timing `{scores.get('tempo_timing')}` | 团战生存 `{scores.get('teamfight_survival')}` | 视野效率 `{scores.get('vision_objective')}`\n"
            f"- **五大实战局势平均得分**: 对线与弃线 `{tsum.get('avg_laning_score') or '-'}` | 游走与神符 `{tsum.get('avg_rotation_score') or '-'}` | "
            f"顺风压制 `{tsum.get('avg_ahead_score') or '-'}` | 均势破局 `{tsum.get('avg_even_score') or '-'}` | "
            f"逆风转型 `{tsum.get('avg_deficit_score') or '-'}` | 暗图视野 `{tsum.get('avg_dark_vision_score') or '-'}` | "
            f"假眼平均寿命 `{tsum.get('avg_obs_lifespan_sec') or '-'}s` | 10-25m闲逛空窗 `{tsum.get('avg_idle_wander_minutes') or '-'}m`\n"
            f"- **核心量化基线**: KDA `{m.get('avg_kda')}` | 场均死亡 `{m.get('avg_deaths')}` (胜 `{m.get('avg_deaths_win')}` / 败 `{m.get('avg_deaths_loss')}`) | "
            f"参战率 `{m.get('avg_kp_pct')}%` | 首件核心装 `{m.get('avg_first_core_min')}m` | 假眼/真眼/反眼 `{m.get('avg_obs_placed')}/{m.get('avg_sen_placed')}/{m.get('avg_obs_killed')}`\n\n"
            f"#### ✅ 本周期做得好、需继续保持的优势高光\n"
            + "\n".join(strength_lines)
            + "\n\n#### 🔧 本周期锁定的核心改进短板\n"
            + "\n".join(bottleneck_lines)
            + "\n\n#### 🎯 阶段量化训练目标与验收状态\n"
            + "\n".join(goal_lines)
            + "\n\n---\n"
        )

        if not ledger_path.exists():
            ledger_path.write_text(header + section, encoding="utf-8")
        else:
            cur = ledger_path.read_text(encoding="utf-8")
            marker = f"## 快照 [{snapshot_tag}]"
            if marker in cur:
                before = cur.split(marker)[0]
                after_parts = cur.split(marker)[1].split("\n## 快照 [", 1)
                tail = ("\n## 快照 [" + after_parts[1]) if len(after_parts) > 1 else ""
                ledger_path.write_text(before.rstrip() + "\n" + section + tail, encoding="utf-8")
            else:
                ledger_path.write_text(cur.rstrip() + "\n" + section, encoding="utf-8")

    def _build_coaching_markdown(
        self,
        snapshot_tag: str,
        profile_cfg: Dict[str, Any],
        player_meta: Dict[str, Any],
        analysis: Dict[str, Any],
        active_goals: List[Dict[str, Any]],
        review_md_blocks: List[str],
    ) -> str:
        tsum = analysis.get("tactical_summary", {})
        lines = [
            f"# Dota 2 V2 深度战术诊断报告与冲分方案 ({snapshot_tag})",
            "",
            f"- **玩家**: `{player_meta.get('persona_name', '')}` (`{profile_cfg.get('account_id')}`) | **当前分段**: {profile_cfg.get('rank_name')} → **目标**: {profile_cfg.get('target_rank_name')}",
            f"- **样本概览**: 近 `{analysis['match_count']}` 场有效对局（总胜率 **{analysis['win_rate']}%**，主修 4 号位 `{analysis['pos4_count']}` 场胜率 **{analysis['pos4_win_rate']}%**；含 `{tsum.get('deep_evaluated_count', 0)}` 场录像级过程评估）",
            "",
            "---",
            "",
            "## 一、 双向全局总结：要继续保持的优势 vs 要重点突破的不足",
            "",
            "### ✅ 你做得非常好、必须继续保持的优势习惯",
        ]
        for i, s in enumerate(analysis.get("global_strengths", []), start=1):
            lines.extend([
                f"{i}. **{s['title']}**",
                f"   - **数据证据**: {s['evidence']}",
                f"   - **保持建议**: {s['keep_doing']}",
            ])

        lines.extend(["", "### 🔧 制约你从万古 1 升入超凡的核心短板"])
        for i, b in enumerate(analysis.get("bottlenecks", []), start=1):
            lines.extend([
                f"{i}. **{b['title']}**",
                f"   - **数据证据**: {b['evidence']}",
                f"   - **实战改进方案**: {b['fix']}",
            ])

        lines.extend([
            "",
            "---",
            "",
            "## 二、 顺风 / 均势 / 逆风 / 暗图视野 跨场次过程指标汇总",
            "",
            f"- **对线与弃线决策均分**: `{tsum.get('avg_laning_score') or '-'}` | **游走与经验符节点均分**: `{tsum.get('avg_rotation_score') or '-'}`（7m经验符控下率 `{tsum.get('wisdom_7m_rate_pct') or '-'}%`，场均翻灯台 `{tsum.get('avg_watcher_captures') or '-'}` 次）",
            f"- **顺风局压制均分**: `{tsum.get('avg_ahead_score') or '-'}` | **均势局机会把握均分**: `{tsum.get('avg_even_score') or '-'}` | **逆风局运营与出装转型均分**: `{tsum.get('avg_deficit_score') or '-'}`",
            f"- **视野与外塔失守安全做眼均分**: `{tsum.get('avg_dark_vision_score') or '-'}`（假眼平均存活 `{tsum.get('avg_obs_lifespan_sec') or '-'}s` / 满分360s） | **10–25分钟场均闲逛空窗**: `{tsum.get('avg_idle_wander_minutes') or '-'} 分钟` vs **有效收线抠钱**: `{tsum.get('avg_farm_wave_minutes') or '-'} 分钟`",
            "",
            "---",
            "",
            "## 三、 重点典型对局：六阶段 + 五大局势全量深度复盘",
            "",
            "\n\n---\n\n".join(review_md_blocks),
        ])
        return "\n".join(lines)

    def _build_dashboard_html(
        self,
        snapshot_tag: str,
        profile_cfg: Dict[str, Any],
        player_meta: Dict[str, Any],
        analysis: Dict[str, Any],
        rolling_series: List[Dict[str, Any]],
        review_html_cards: List[str],
        snapshots_history: List[Dict[str, Any]],
        active_goals: List[Dict[str, Any]],
    ) -> str:
        m = analysis.get("metrics", {})
        tsum = analysis.get("tactical_summary", {})
        radar_svg = _build_radar_svg(analysis.get("dimension_scores", {}))

        chart_wr = _build_rolling_line_svg(rolling_series, "rolling_win_rate", "胜率趋势", target_line=55.0, color="#059669", unit="%")
        chart_deaths = _build_rolling_line_svg(rolling_series, "rolling_deaths", "场均死亡趋势 (越低越好)", target_line=6.5, color="#e11d48", unit="")
        chart_kp = _build_rolling_line_svg(rolling_series, "rolling_kp", "参战率趋势", target_line=63.0, color="#2563eb", unit="%")
        chart_core = _build_rolling_line_svg(rolling_series, "rolling_first_core_min", "首件核心装时间 (越早越好)", target_line=15.5, color="#7c3aed", unit="m")

        strengths_cards = "".join(
            f"""
            <div class="finding-box strength-box">
              <div class="fb-title">✅ <strong>{_esc(s['title'])}</strong></div>
              <div class="fb-ev">{_esc(s['evidence'])}</div>
              <div class="fb-drill"><b>继续保持：</b>{_esc(s['keep_doing'])}</div>
            </div>
            """
            for s in analysis.get("global_strengths", [])
        )

        bottleneck_cards = "".join(
            f"""
            <div class="finding-box weakness-box">
              <div class="fb-title"><span class="tag">TOP {i}</span> <strong>{_esc(b['title'])}</strong></div>
              <div class="fb-ev">{_esc(b['evidence'])}</div>
              <div class="fb-why"><b>实战解法：</b>{_esc(b['fix'])}</div>
            </div>
            """
            for i, b in enumerate(analysis.get("bottlenecks", []), start=1)
        )

        queue_rows = "".join(
            f"<tr><td><strong>{_esc(q['label'])}</strong></td><td>{q['matches']}</td><td>{q['wins']}-{q['losses']}</td>"
            f"<td class='{'good' if q['win_rate']>=52 else ('bad' if q['win_rate']<48 else '')}'>{q['win_rate']}%</td>"
            f"<td>{q['avg_deaths']}</td><td>{q['avg_kp']}%</td><td>{q['avg_kda']}</td></tr>"
            for q in analysis.get("queue_breakdown", [])
        )

        hero_rows = "".join(
            f"<tr><td><strong>{_esc(h['hero_cn'])}</strong></td><td>{h['primary_role']}号位</td><td>{h['matches']}</td>"
            f"<td>{h['wins']}-{h['losses']}</td>"
            f"<td class='{'good' if h['win_rate']>=55 else ('bad' if h['win_rate']<=42 else '')}'>{h['win_rate']}%</td>"
            f"<td>{h['avg_kda']}</td><td>{h['avg_deaths']}</td><td>{h['avg_kp']}%</td><td>{h['avg_gpm']}</td></tr>"
            for h in analysis.get("hero_matrix", [])[:12]
        )

        bench_cards = []
        for ev in analysis.get("benchmark_hero_evals", []):
            guide = ev.get("guide") or {}
            if ev["matches_played"] > 0:
                t2 = ev["tier2_comparison"]
                core_str = f"{ev['avg_first_core_sec']/60:.1f}m" if ev.get("avg_first_core_sec") else "未解析"
                stats_html = f"""
                <div class="bh-stats">
                  <div><span>场次 / 胜率</span><strong>{ev['matches_played']}场 ({round(ev['win_rate']*100,1)}%)</strong></div>
                  <div><span>场均死亡</span><strong>{ev['avg_deaths']}</strong></div>
                  <div><span>参战率</span><strong>{round(ev['avg_kp']*100,1)}%</strong></div>
                  <div><span>首件核心装</span><strong>{core_str}</strong></div>
                  <div><span>伤害分位</span><strong>{round(t2['damage_per_min']['percentile']*100)}%</strong></div>
                  <div><span>控制分位</span><strong>{round(t2['stuns_per_min']['percentile']*100)}%</strong></div>
                </div>
                <ul class="bh-findings">{''.join(f'<li>{_esc(fd)}</li>' for fd in ev.get('tier3_findings', []))}</ul>
                """
            else:
                stats_html = '<div class="muted-note">近60场暂无出场记录 — 已备好 7.42 高分4号位标杆模板</div>'
            guide_html = (
                f"""
                <div class="bh-guide">
                  <div><span class="tag">7.42先天机制</span> <strong>{_esc(guide.get('recommended_facet'))}</strong></div>
                  <div><span class="tag">主流加点</span> {_esc(guide.get('skill_build'))}</div>
                  <div><span class="tag">出装与变招</span> {_esc(guide.get('item_progression_summary'))}</div>
                  <div><span class="tag">高分细节</span> {_esc(guide.get('high_mmr_habits'))}</div>
                </div>
                """
                if guide else ""
            )
            bench_cards.append(
                f'<div class="card"><h3>{_esc(ev["hero_cn"])} <small style="color:#64748b;font-weight:500;">{_esc(ev.get("en_name",""))}</small></h3>{stats_html}{guide_html}</div>'
            )

        status_label_map = {
            "achieved": ("已达标", "win-badge"),
            "improving": ("改善中", "tag"),
            "needs_work": ("待突破", "loss-badge"),
            "pending": ("基线跟踪", "tier-tag"),
        }
        goal_cards_list = []
        for g in active_goals:
            st_cn, st_cls = status_label_map.get(str(g.get("status", "pending")), ("跟踪中", "tier-tag"))
            goal_cards_list.append(
                f"""
                <div class="goal-card">
                  <div class="goal-top"><span class="tag">{_esc(g['category'])}</span><span class="{st_cls}">{st_cn}</span></div>
                  <h4>{_esc(g['description'])}</h4>
                  <div class="fb-ev">基线: <b>{g.get('baseline_value')}</b> → 当前: <b>{g.get('current_value')}</b> | 验收线: <b>{g['operator']} {g.get('target_value')}</b></div>
                  <p style="font-size:12px;color:#64748b;margin:7px 0 0;">{_esc(g['action_plan'])}</p>
                </div>
                """
            )
        goal_cards = "".join(goal_cards_list)

        snap_rows = "".join(
            f"<tr><td><code>{_esc(s['snapshot_tag'])}</code></td><td>{_esc(s['created_at'][:16])}</td><td>{s['match_count']}</td>"
            f"<td><b>{s['win_rate']}%</b></td><td class='good'>{s['pos4_win_rate']}%</td><td>{s['avg_deaths']}</td>"
            f"<td>{s.get('avg_kp')}%</td><td>{round((s['avg_first_core_sec'] or 0)/60.0,1) if s.get('avg_first_core_sec') else '-'}m</td></tr>"
            for s in snapshots_history
        )

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Dota 2 个人长期追踪与 4 号位深度战术复盘仪表盘 — {_esc(player_meta.get('persona_name'))}</title>
<style>
  {SHARED_V2_REVIEW_CSS}
  /* Bright Header & Segmented Navigation */
  .hero-header {{ background:#ffffff; border:1px solid #e2e8f0; border-top:4px solid #2563eb; border-radius:18px; padding:20px 24px; margin-bottom:18px; display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:16px; box-shadow:0 4px 20px -6px rgba(15,23,42,0.06); }}
  .hero-header h1 {{ margin:0; font-size:21px; color:#0f172a; letter-spacing:-0.02em; }}
  .hero-header .sub {{ color:#475569; font-size:13px; margin-top:5px; }}

  .pill-bar {{ display:flex; gap:6px; flex-wrap:wrap; background:#f1f5f9; padding:5px; border-radius:12px; border:1px solid #e2e8f0; }}
  .tab-btn {{ background:transparent; color:#475569; border:none; padding:8px 15px; border-radius:9px; cursor:pointer; font-size:13px; font-weight:700; transition:all 0.15s; }}
  .tab-btn:hover {{ color:#0f172a; background:rgba(255,255,255,0.6); }}
  .tab-btn.active {{ background:#ffffff; color:#2563eb; box-shadow:0 1px 4px rgba(15,23,42,0.08); }}
  .tab-pane {{ display:none; }}
  .tab-pane.active {{ display:block; }}

  /* KPI Strip */
  .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(175px, 1fr)); gap:12px; margin-bottom:20px; }}
  .kpi {{ background:#ffffff; border:1px solid #e2e8f0; border-radius:14px; padding:14px 16px; box-shadow:0 1px 3px rgba(15,23,42,0.03); position:relative; overflow:hidden; }}
  .kpi::before {{ content:""; position:absolute; top:0; left:0; right:0; height:3px; background:var(--kpi-accent, #2563eb); }}
  .kpi span {{ display:block; font-size:12px; color:#64748b; font-weight:600; }}
  .kpi strong {{ display:block; font-size:21px; margin:4px 0 2px; color:#0f172a; font-weight:800; }}
  .kpi small {{ font-size:11.5px; color:#64748b; }}

  /* Deep Review Toolbar */
  .reviews-toolbar {{ background:#ffffff; border:1px solid #e2e8f0; border-radius:14px; padding:12px 18px; margin-bottom:16px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; box-shadow:0 1px 2px rgba(15,23,42,0.02); }}
  .toolbar-hint {{ font-size:13px; color:#475569; }}
  .toolbar-hint strong {{ color:#0f172a; }}
  .toolbar-actions {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
  .filter-chip {{ background:#f8fafc; border:1px solid #cbd5e1; color:#475569; padding:5px 12px; border-radius:999px; font-size:12px; font-weight:600; cursor:pointer; }}
  .filter-chip.active, .filter-chip:hover {{ background:#eff6ff; border-color:#2563eb; color:#1d4ed8; }}
  .util-btn {{ background:#ffffff; border:1px solid #cbd5e1; color:#1e293b; padding:5px 12px; border-radius:8px; font-size:12px; font-weight:700; cursor:pointer; }}
  .util-btn:hover {{ background:#f1f5f9; border-color:#94a3b8; }}

  /* Grids for Tabs 2/3/4 */
  .grid-2 {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; margin-bottom:16px; }}
  .grid-radar {{ display:grid; grid-template-columns:390px 1fr; gap:16px; margin-bottom:16px; }}
  .bh-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(520px, 1fr)); gap:16px; }}
  .goals-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(280px, 1fr)); gap:14px; }}
  .goal-card {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:12px; padding:15px; }}
  .goal-card h4 {{ margin:8px 0 6px; font-size:14px; color:#0f172a; }}
  .goal-top {{ display:flex; justify-content:space-between; align-items:center; }}
  .bh-stats {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; background:#f8fafc; border:1px solid #e2e8f0; padding:11px; border-radius:10px; font-size:12.5px; margin-bottom:10px; }}
  .bh-stats span {{ display:block; color:#64748b; font-size:11px; }}
  .bh-stats strong {{ color:#0f172a; }}
  .bh-findings {{ margin:6px 0 12px; padding-left:18px; font-size:12.5px; color:#b45309; }}
  .bh-guide {{ border-top:1px dashed #cbd5e1; padding-top:10px; font-size:12.5px; color:#334155; display:flex; flex-direction:column; gap:6px; }}
  .chart-box {{ background:#ffffff; border:1px solid #e2e8f0; border-radius:14px; padding:16px; box-shadow:0 1px 3px rgba(15,23,42,0.02); }}
  @media (max-width:920px) {{ .grid-2, .grid-radar, .bh-grid {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="container">
  <header class="hero-header">
    <div>
      <h1>Dota 2 个人长期追踪与 4 号位深度战术复盘系统</h1>
      <div class="sub">
        玩家：<strong>{_esc(player_meta.get('persona_name'))}</strong> (ID: <code>{profile_cfg.get('account_id')}</code>) ·
        {_esc(profile_cfg.get('rank_name'))} → 目标：<strong>{_esc(profile_cfg.get('target_rank_name'))}</strong> ·
        快照：<code>{_esc(snapshot_tag)}</code> · 版本 <b>{_esc(player_meta.get('latest_patch'))}</b>
      </div>
    </div>
    <nav class="pill-bar" aria-label="主视图切换">
      <button type="button" class="tab-btn active" onclick="switchTab('reviews', this)">重点场次深度复盘 ({len(review_html_cards)}场)</button>
      <button type="button" class="tab-btn" onclick="switchTab('overview', this)">双向优缺点与局势总览</button>
      <button type="button" class="tab-btn" onclick="switchTab('benchmarks', this)">四大标杆英雄对标</button>
      <button type="button" class="tab-btn" onclick="switchTab('trends', this)">长期趋势与成长账本</button>
    </nav>
  </header>

  <div class="kpi-grid">
    <div class="kpi" style="--kpi-accent:#10b981;"><span>总胜率 / 4号位胜率</span><strong>{analysis['win_rate']}% / {analysis['pos4_win_rate']}%</strong><small>有效 {analysis['match_count']} 场 · 4号位 {analysis['pos4_count']} 场</small></div>
    <div class="kpi" style="--kpi-accent:#2563eb;"><span>顺 / 均 / 逆风决策均分</span><strong>{tsum.get('avg_ahead_score') or '-'} / {tsum.get('avg_even_score') or '-'} / {tsum.get('avg_deficit_score') or '-'}</strong><small>录像深度评估 {tsum.get('deep_evaluated_count', 0)} 场</small></div>
    <div class="kpi" style="--kpi-accent:#f59e0b;"><span>假眼平均存活寿命</span><strong>{tsum.get('avg_obs_lifespan_sec') or '-'} s</strong><small>满分 360s · 暗图视野分 {tsum.get('avg_dark_vision_score') or '-'}</small></div>
    <div class="kpi" style="--kpi-accent:#6366f1;"><span>7m智慧符 / 灯台占领</span><strong>{tsum.get('wisdom_7m_rate_pct') or '-'}% / {tsum.get('avg_watcher_captures') or '-'}次</strong><small>场均夺取莲花 {tsum.get('avg_lotus_count') or '-'} 颗</small></div>
    <div class="kpi" style="--kpi-accent:#8b5cf6;"><span>10-25m 抠钱 vs 闲逛</span><strong>{tsum.get('avg_farm_wave_minutes') or '-'}m / {tsum.get('avg_idle_wander_minutes') or '-'}m</strong><small>首件核心装 {m.get('avg_first_core_min') or '-'} min</small></div>
    <div class="kpi" style="--kpi-accent:#f43f5e;"><span>场均死亡 (胜 / 败)</span><strong>{m.get('avg_deaths')}</strong><small>胜局 {m.get('avg_deaths_win')} vs 败局 {m.get('avg_deaths_loss')}</small></div>
  </div>

  <!-- TAB 1 (DEFAULT): COLLAPSIBLE DEEP MATCH DOSSIERS -->
  <div id="tab-reviews" class="tab-pane active">
    <div class="reviews-toolbar">
      <div class="toolbar-hint">
        💡 <strong>三级渐进式复盘</strong>：当前展示 <strong>{len(review_html_cards)} 场</strong> L3 帧级典型对局核心概要；点击卡片可<strong>展开地形图与核心诊断</strong>，点击<strong>「完整复盘 ↗」</strong>查看全量逐波团战/死亡/眼位表。
      </div>
      <div class="toolbar-actions">
        <button type="button" class="filter-chip active" onclick="filterMatches('all', this)">全部 ({len(review_html_cards)})</button>
        <button type="button" class="filter-chip" onclick="filterMatches('loss', this)">败局痛点复盘</button>
        <button type="button" class="filter-chip" onclick="filterMatches('win', this)">胜局压制范本</button>
        <button type="button" class="util-btn" onclick="setAllMatchCards(true)">全部展开 ▾</button>
        <button type="button" class="util-btn" onclick="setAllMatchCards(false)">全部收起 ▴</button>
      </div>
    </div>
    {''.join(review_html_cards)}
  </div>

  <!-- TAB 2: SYMMETRIC OVERVIEW -->
  <div id="tab-overview" class="tab-pane">
    <div class="grid-2">
      <div class="card">
        <h3>✅ 你做得很好、必须继续保持的优势高光</h3>
        {strengths_cards}
      </div>
      <div class="card">
        <h3>🔧 最高优先级提分短板 (按胜率影响排序)</h3>
        {bottleneck_cards}
      </div>
    </div>
    <div class="grid-radar">
      <div class="card">
        <h3>五维能力雷达 (万古65 / 超凡80)</h3>
        {radar_svg}
      </div>
      <div class="card">
        <h3>队列拆解与高频英雄矩阵</h3>
        <div class="table-scroll">
          <table><thead><tr><th>场景</th><th>场次</th><th>胜-负</th><th>胜率</th><th>场均死</th><th>参战率</th><th>KDA</th></tr></thead><tbody>{queue_rows}</tbody></table>
        </div>
        <div style="height:12px;"></div>
        <div class="table-scroll">
          <table><thead><tr><th>英雄</th><th>位置</th><th>场次</th><th>胜-负</th><th>胜率</th><th>KDA</th><th>场均死</th><th>参战率</th><th>GPM</th></tr></thead><tbody>{hero_rows}</tbody></table>
        </div>
      </div>
    </div>
  </div>

  <!-- TAB 3: BENCHMARK HEROES -->
  <div id="tab-benchmarks" class="tab-pane">
    <div class="bh-grid">{''.join(bench_cards)}</div>
  </div>

  <!-- TAB 4: LONG-TERM TRENDS -->
  <div id="tab-trends" class="tab-pane">
    <div class="card"><h3>🎯 阶段量化训练目标看板</h3><div class="goals-grid">{goal_cards}</div></div>
    <div class="grid-2">{chart_wr}{chart_deaths}{chart_kp}{chart_core}</div>
    <div class="card">
      <h3>历史周期快照归档</h3>
      <div class="table-scroll">
        <table><thead><tr><th>快照标识</th><th>记录时间</th><th>样本数</th><th>总胜率</th><th>4号位胜率</th><th>场均死</th><th>参战率</th><th>首件核心装</th></tr></thead><tbody>{snap_rows}</tbody></table>
      </div>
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

function toggleMatchCard(summaryEl) {{
  const card = summaryEl.closest('.match-dossier-card');
  if (!card) return;
  const isExp = card.classList.toggle('expanded');
  const btn = card.querySelector('.btn-expand-toggle');
  if (btn) btn.textContent = isExp ? '收起详情 ▴' : '展开详情 ▾';
}}

function setAllMatchCards(expand) {{
  document.querySelectorAll('.match-dossier-card').forEach(card => {{
    if (card.style.display === 'none') return;
    card.classList.toggle('expanded', expand);
    const btn = card.querySelector('.btn-expand-toggle');
    if (btn) btn.textContent = expand ? '收起详情 ▴' : '展开详情 ▾';
  }});
}}

function filterMatches(mode, chipBtn) {{
  document.querySelectorAll('.filter-chip').forEach(c => c.classList.remove('active'));
  chipBtn.classList.add('active');
  document.querySelectorAll('.match-dossier-card').forEach(card => {{
    const res = card.getAttribute('data-result');
    card.style.display = (mode === 'all' || res === mode) ? 'block' : 'none';
  }});
}}
</script>
</body></html>"""
