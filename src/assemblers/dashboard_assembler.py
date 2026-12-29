"""V2 Dashboard, Coaching Report & Long-Term Growth Ledger Assemblers (Module 4).
Editorial Flagship Daylight Edition:
  - Sticky Profile & Rank Medal Header (Steam Avatar + Ancient 1 -> Divine 1 medals)
  - 4-Pod Executive Bento Metrics Strip (SVG Winrate Ring + Macro Progress Bars + Vision & Tempo Pods)
  - Swiss-Grid 4-Column Collapsible Match Rows with real Hero Portraits, 5v5 Hero Icons & Item Icons
  - Hero Portraits in Benchmark Hero Cards & Hero Mini-Icons in Global Matrix Table
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from src.assemblers.asset_manager import AssetManager
from src.assemblers.match_review_assembler import (
    DeepMatchReviewAssembler,
    SHARED_MAP_JS,
    SHARED_V2_REVIEW_CSS,
    ensure_minimap_asset,
)
from src.features.entities import MatchFeatureBundle
from src.report_generator import _build_radar_svg, _build_rolling_line_svg
from src.strategies.base import MatchStrategyReport

CST = timezone(timedelta(hours=8))


def _esc(v: Any) -> str:
    return html.escape(str(v if v is not None else ""))


def _winrate_ring_svg(pct: float) -> str:
    r = 26.0
    circ = 2 * 3.1415926 * r
    dash = circ * max(0.0, min(1.0, pct / 100.0))
    return f"""
    <svg width="68" height="68" viewBox="0 0 68 68" style="flex-shrink:0;">
      <circle cx="34" cy="34" r="{r}" fill="none" stroke="#f1f5f9" stroke-width="6.5"/>
      <circle cx="34" cy="34" r="{r}" fill="none" stroke="#10b981" stroke-width="6.5"
        stroke-dasharray="{dash:.1f} {circ:.1f}" stroke-linecap="round" transform="rotate(-90 34 34)"/>
      <text x="34" y="38" text-anchor="middle" font-size="13.5" font-weight="800" fill="#0f172a">{pct:.0f}%</text>
    </svg>
    """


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
        am = AssetManager(reports_root=self.reports_dir, allow_download=True)

        # Collect all hero/item assets used in this report and pre-sync locally
        h_ids = {int(h.get("hero_id", 0)) for h in analysis.get("hero_matrix", []) if h.get("hero_id")}
        h_ids.update(int(ev.get("hero_id", 0)) for ev in analysis.get("benchmark_hero_evals", []) if ev.get("hero_id"))
        h_cns = {str(h.get("hero_cn", "")) for h in analysis.get("hero_matrix", [])}
        i_keys = set()
        for _, fb, _ in deep_reviews:
            h_ids.add(fb.hero_id)
            h_cns.update(fb.ally_lineup_cn + fb.enemy_lineup_cn)
            i_keys.update(fb.final_items)
            i_keys.update(str(kt.get("item", "")) for kt in fb.key_item_timings)

        avatar_url = ""
        prof_fp = Path("data/raw/players") / f"{profile_cfg.get('account_id')}_profile.json"
        if prof_fp.exists():
            try:
                praw = json.loads(prof_fp.read_text(encoding="utf-8"))
                avatar_url = (praw.get("profile") or {}).get("avatarfull", "")
            except Exception:
                avatar_url = ""
        cur_rt = int(player_meta.get("rank_tier") or 61)
        am.prewarm_batch(hero_ids=h_ids, hero_cns=h_cns, item_keys=i_keys, rank_tiers=(cur_rt, 61, 71), avatar_url=avatar_url)

        date_str = datetime.now(tz=CST).strftime("%Y%m%d")
        html_path = self.reports_dir / f"dashboard_{date_str}.html"
        latest_html_path = self.reports_dir / "latest_dashboard.html"
        md_report_path = self.reports_dir / f"coaching_report_{date_str}.md"
        growth_log_path = self.journal_dir / "growth_log.md"
        milestones_path = self.journal_dir / "milestones.json"

        # 1. Generate standalone deep match review files & collapsible summary rows
        review_html_cards: List[str] = []
        review_md_blocks: List[str] = []
        for idx, (tag_label, fb, s_rep) in enumerate(deep_reviews, start=1):
            self.match_asm.save_standalone_match_files(
                fb, s_rep, out_dir=self.matches_report_dir, archetype_tag=tag_label, asset_mgr=am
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
                    asset_mgr=am,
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
            avatar_url=avatar_url,
            am=am,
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
        avatar_url: str,
        am: AssetManager,
        analysis: Dict[str, Any],
        rolling_series: List[Dict[str, Any]],
        review_html_cards: List[str],
        snapshots_history: List[Dict[str, Any]],
        active_goals: List[Dict[str, Any]],
    ) -> str:
        m = analysis.get("metrics", {})
        tsum = analysis.get("tactical_summary", {})
        radar_svg = _build_radar_svg(analysis.get("dimension_scores", {}))

        chart_wr = _build_rolling_line_svg(rolling_series, "rolling_win_rate", "4号位胜率趋势", target_line=55.0, color="#10b981", unit="%")
        chart_deaths = _build_rolling_line_svg(rolling_series, "rolling_deaths", "场均死亡趋势 (越低越好)", target_line=6.5, color="#f43f5e", unit="")
        chart_kp = _build_rolling_line_svg(rolling_series, "rolling_kp", "参战率趋势", target_line=63.0, color="#4f46e5", unit="%")
        chart_core = _build_rolling_line_svg(rolling_series, "rolling_first_core_min", "首件核心装时间 (越早越好)", target_line=15.5, color="#8b5cf6", unit="m")

        cur_rt = int(player_meta.get("rank_tier") or 61)
        rank_tier_names = {
            61: "万古流芳 1", 62: "万古流芳 2", 63: "万古流芳 3", 64: "万古流芳 4", 65: "万古流芳 5",
            71: "超凡入圣 1", 72: "超凡入圣 2", 73: "超凡入圣 3", 74: "超凡入圣 4", 75: "超凡入圣 5",
        }
        cur_rank_disp = rank_tier_names.get(cur_rt, profile_cfg.get("rank_name", "万古流芳 1"))
        if cur_rt > 61:
            cur_rank_disp = f"{cur_rank_disp} (已晋升↑)"

        av_src = am.avatar_href(avatar_url, rel_prefix="./assets")
        cur_medal, cur_star = am.rank_medal_hrefs(cur_rt, rel_prefix="./assets")
        tgt_medal, _ = am.rank_medal_hrefs(71, rel_prefix="./assets")

        avatar_html = (
            f'<img src="{_esc(av_src)}" alt="avatar" class="player-avatar"/>'
            if av_src
            else '<div class="player-avatar-fb">R</div>'
        )
        medal_cur_html = f'<img src="{_esc(cur_medal)}" alt="万古1" class="rank-ico"/>' if cur_medal else ""
        medal_tgt_html = f'<img src="{_esc(tgt_medal)}" alt="超凡1" class="rank-ico"/>' if tgt_medal else ""

        strengths_cards = "".join(
            f"""
            <div class="finding-card is-strength">
              <div class="fc-head"><span class="fc-tag tag-emerald">优势 #{i}</span><strong>{_esc(s['title'])}</strong></div>
              <div class="fc-rows">
                <div class="fc-row"><span class="fc-lbl">实证</span><div>{_esc(s['evidence'])}</div></div>
                <div class="fc-row"><span class="fc-lbl">保持</span><div>{_esc(s['keep_doing'])}</div></div>
              </div>
            </div>
            """
            for i, s in enumerate(analysis.get("global_strengths", []), start=1)
        )

        bottleneck_cards = "".join(
            f"""
            <div class="finding-card is-weakness">
              <div class="fc-head"><span class="fc-tag tag-amber">TOP {i}</span><strong>{_esc(b['title'])}</strong></div>
              <div class="fc-rows">
                <div class="fc-row"><span class="fc-lbl">实证</span><div>{_esc(b['evidence'])}</div></div>
              </div>
              <div class="fc-drill"><span>实战方案</span>{_esc(b['fix'])}</div>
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

        hero_rows_list = []
        for h in analysis.get("hero_matrix", [])[:12]:
            hico = am.hero_icon_href(hero_id=h.get("hero_id"), hero_cn=h.get("hero_cn", ""), rel_prefix="./assets")
            ico_tag = f'<img src="{_esc(hico)}" alt="" class="tbl-hicon" loading="lazy"/>' if hico else ""
            hero_rows_list.append(
                f"<tr><td><div class='tbl-hero-cell'>{ico_tag}<strong>{_esc(h['hero_cn'])}</strong></div></td>"
                f"<td>Pos {h['primary_role']}</td><td>{h['matches']}</td><td>{h['wins']}-{h['losses']}</td>"
                f"<td class='{'good' if h['win_rate']>=55 else ('bad' if h['win_rate']<=42 else '')}'>{h['win_rate']}%</td>"
                f"<td>{h['avg_kda']}</td><td>{h['avg_deaths']}</td><td>{h['avg_kp']}%</td><td>{h['avg_gpm']}</td></tr>"
            )
        hero_rows = "".join(hero_rows_list)

        bench_cards = []
        for ev in analysis.get("benchmark_hero_evals", []):
            guide = ev.get("guide") or {}
            h_img = am.hero_portrait_href(hero_id=ev.get("hero_id"), hero_cn=ev.get("hero_cn", ""), rel_prefix="./assets")
            h_banner_img = f'<img src="{_esc(h_img)}" alt="{_esc(ev["hero_cn"])}" class="bh-portrait"/>' if h_img else ""
            if ev["matches_played"] > 0:
                t2 = ev["tier2_comparison"]
                core_str = f"{ev['avg_first_core_sec']/60:.1f}m" if ev.get("avg_first_core_sec") else "未解析"
                dmg_pct = round(t2["damage_per_min"]["percentile"] * 100)
                stun_pct = round(t2["stuns_per_min"]["percentile"] * 100)
                stats_html = f"""
                <div class="bh-stats">
                  <div><span>样本 / 胜率</span><strong>{ev['matches_played']}场 · {round(ev['win_rate']*100,1)}%</strong></div>
                  <div><span>场均死亡</span><strong>{ev['avg_deaths']}</strong></div>
                  <div><span>场均参战</span><strong>{round(ev['avg_kp']*100,1)}%</strong></div>
                  <div><span>首件核心装</span><strong>{core_str}</strong></div>
                  <div><span>伤害同段分位</span><strong>P{dmg_pct}</strong></div>
                  <div><span>控制同段分位</span><strong>P{stun_pct}</strong></div>
                </div>
                <div class="bh-notes">{''.join(f'<div class="bh-note-item"><i class="dot dot-amber"></i><span>{_esc(fd)}</span></div>' for fd in ev.get('tier3_findings', []))}</div>
                """
            else:
                stats_html = '<div class="bh-empty">近 60 场暂无出场记录 · 已配置 7.42 高分 4 号位标杆模板</div>'
            guide_html = (
                f"""
                <div class="bh-guide">
                  <div class="sc-kv"><span>先天机制</span><div><strong>{_esc(guide.get('recommended_facet'))}</strong></div></div>
                  <div class="sc-kv"><span>主流加点</span><div>{_esc(guide.get('skill_build'))}</div></div>
                  <div class="sc-kv"><span>出装路线</span><div>{_esc(guide.get('item_progression_summary'))}</div></div>
                  <div class="sc-kv"><span>高分细节</span><div>{_esc(guide.get('high_mmr_habits'))}</div></div>
                </div>
                """
                if guide else ""
            )
            bench_cards.append(
                f"""
                <div class="surface-card bh-card">
                  <div class="bh-head">
                    {h_banner_img}
                    <div>
                      <h3>{_esc(ev["hero_cn"])}</h3>
                      <span class="bh-en">{_esc(ev.get("en_name",""))} · 4号位标杆模型</span>
                    </div>
                  </div>
                  {stats_html}
                  {guide_html}
                </div>
                """
            )

        status_label_map = {
            "achieved": ("已达标", "res-pill pill-win"),
            "improving": ("改善中", "tier-tag"),
            "needs_work": ("待突破", "res-pill pill-loss"),
            "pending": ("基线跟踪", "neutral-pill"),
        }
        goal_cards_list = []
        for g in active_goals:
            st_cn, st_cls = status_label_map.get(str(g.get("status", "pending")), ("跟踪中", "neutral-pill"))
            goal_cards_list.append(
                f"""
                <div class="goal-pod">
                  <div class="goal-top"><span class="neutral-pill">{_esc(g['category'])}</span><span class="{st_cls}">{st_cn}</span></div>
                  <h4>{_esc(g['description'])}</h4>
                  <div class="goal-nums">
                    <div><span>基线</span><strong>{g.get('baseline_value')}</strong></div>
                    <div><span>当前</span><strong style="color:#4f46e5">{g.get('current_value')}</strong></div>
                    <div><span>目标线</span><strong>{g['operator']} {g.get('target_value')}</strong></div>
                  </div>
                  <p>{_esc(g['action_plan'])}</p>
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

        ahead_sc = float(tsum.get("avg_ahead_score") or 0)
        even_sc = float(tsum.get("avg_even_score") or 0)
        def_sc = float(tsum.get("avg_deficit_score") or 0)
        obs_life = float(tsum.get("avg_obs_lifespan_sec") or 0)
        obs_pct = min(100, int(round(obs_life / 360.0 * 100)))

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Dota 2 战术复盘工作室 — {_esc(player_meta.get('persona_name'))}</title>
<style>
  {SHARED_V2_REVIEW_CSS}
  /* Top Profile Navigation Bar */
  .topbar {{
    background:#ffffff;
    border:1px solid #e5e9f0;
    border-radius:18px;
    padding:16px 22px;
    margin-bottom:16px;
    display:flex;
    justify-content:space-between;
    align-items:center;
    flex-wrap:wrap;
    gap:16px;
    box-shadow:0 1px 2px rgba(15,23,42,0.02), 0 10px 28px -12px rgba(15,23,42,0.05);
  }}
  .profile-cluster {{ display:flex; align-items:center; gap:14px; }}
  .player-avatar {{ width:48px; height:48px; border-radius:13px; object-fit:cover; box-shadow:0 2px 8px rgba(15,23,42,0.12); }}
  .player-avatar-fb {{ width:48px; height:48px; border-radius:13px; background:#4f46e5; color:#fff; font-weight:800; font-size:20px; display:flex; align-items:center; justify-content:center; }}
  .profile-title-row {{ display:flex; align-items:center; gap:9px; flex-wrap:wrap; }}
  .profile-title-row h1 {{ margin:0; font-size:18.5px; font-weight:800; color:#0f172a; letter-spacing:-0.02em; }}
  .rank-journey {{ display:inline-flex; align-items:center; gap:5px; background:#f8fafc; border:1px solid #e2e8f0; padding:2px 9px; border-radius:99px; font-size:12px; font-weight:600; color:#334155; }}
  .rank-ico {{ width:20px; height:20px; object-fit:contain; }}
  .profile-sub {{ font-size:12px; color:#64748b; margin-top:2px; }}

  .nav-tabs {{ display:flex; gap:4px; background:#f1f5f9; padding:4px; border-radius:12px; flex-wrap:wrap; }}
  .tab-btn {{ border:none; background:transparent; color:#64748b; padding:8px 15px; border-radius:9px; font-size:13px; font-weight:600; cursor:pointer; transition:all 0.15s; }}
  .tab-btn:hover {{ color:#0f172a; }}
  .tab-btn.active {{ background:#ffffff; color:#0f172a; box-shadow:0 1px 3px rgba(15,23,42,0.08); }}
  .tab-pane {{ display:none; }}
  .tab-pane.active {{ display:block; }}

  /* 4-Pod Executive Bento Strip */
  .exec-bento {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:14px; margin-bottom:20px; }}
  .exec-pod {{
    background:#ffffff;
    border:1px solid #e5e9f0;
    border-radius:16px;
    padding:16px 18px;
    display:flex;
    flex-direction:column;
    justify-content:space-between;
    box-shadow:0 1px 2px rgba(15,23,42,0.02);
  }}
  .pod-label {{ font-size:11.5px; font-weight:600; color:#64748b; margin-bottom:8px; display:flex; justify-content:space-between; align-items:center; }}
  .pod-ring-wrap {{ display:flex; align-items:center; gap:14px; }}
  .pod-ring-meta strong {{ display:block; font-size:15px; color:#0f172a; font-weight:800; }}
  .pod-ring-meta span {{ display:block; font-size:12px; color:#64748b; margin-top:2px; }}

  .mini-bars-stack {{ display:flex; flex-direction:column; gap:7px; }}
  .mbar-row {{ display:grid; grid-template-columns:34px 1fr 34px; align-items:center; gap:8px; font-size:12px; }}
  .mbar-row span {{ color:#64748b; }}
  .mbar-row strong {{ text-align:right; color:#0f172a; }}
  .mbar-track {{ height:5px; background:#f1f5f9; border-radius:99px; overflow:hidden; }}
  .mbar-fill {{ height:100%; border-radius:99px; }}

  .pod-big-val {{ font-size:24px; font-weight:800; color:#0f172a; letter-spacing:-0.02em; line-height:1.15; }}
  .pod-big-val small {{ font-size:12.5px; font-weight:600; color:#64748b; margin-left:4px; }}
  .pod-sub-row {{ display:flex; justify-content:space-between; font-size:12px; color:#64748b; margin-top:10px; padding-top:8px; border-top:1px solid #f1f5f9; }}
  .pod-sub-row b {{ color:#0f172a; }}

  /* Match List Toolbar */
  .list-toolbar {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:12px; padding:0 2px; }}
  .lt-left {{ display:flex; align-items:center; gap:10px; flex-wrap:wrap; }}
  .lt-title {{ font-size:14px; font-weight:700; color:#0f172a; }}
  .lt-right {{ display:flex; align-items:center; gap:6px; }}
  .ghost-btn {{ background:#ffffff; border:1px solid #e2e8f0; color:#475569; padding:6px 12px; border-radius:8px; font-size:12px; font-weight:600; cursor:pointer; transition:all 0.14s; }}
  .ghost-btn:hover {{ border-color:#cbd5e1; color:#0f172a; background:#f8fafc; }}

  /* Tabs 2/3/4 Layouts */
  .grid-2 {{ display:grid; grid-template-columns:1fr 1fr; gap:18px; margin-bottom:18px; }}
  .grid-radar {{ display:grid; grid-template-columns:390px 1fr; gap:18px; margin-bottom:18px; }}
  .tbl-hero-cell {{ display:flex; align-items:center; gap:8px; }}
  .tbl-hicon {{ width:24px; height:24px; border-radius:6px; object-fit:cover; }}

  .bh-grid {{ display:grid; grid-template-columns:repeat(2, 1fr); gap:18px; }}
  .bh-head {{ display:flex; align-items:center; gap:14px; margin-bottom:14px; }}
  .bh-portrait {{ width:86px; height:48px; border-radius:11px; object-fit:cover; box-shadow:0 3px 10px rgba(15,23,42,0.12); }}
  .bh-head h3 {{ margin:0; font-size:17px; }}
  .bh-en {{ font-size:12px; color:#64748b; }}
  .bh-stats {{ display:grid; grid-template-columns:repeat(3, 1fr); gap:8px; background:#f8fafc; border:1px solid #eef2f6; padding:12px; border-radius:12px; margin-bottom:12px; font-size:12.5px; }}
  .bh-stats span {{ display:block; font-size:11px; color:#64748b; }}
  .bh-stats strong {{ color:#0f172a; }}
  .bh-notes {{ display:flex; flex-direction:column; gap:5px; margin-bottom:12px; font-size:12.5px; color:#475569; }}
  .bh-note-item {{ display:flex; align-items:baseline; gap:7px; }}
  .bh-empty {{ background:#f8fafc; border-radius:10px; padding:12px; font-size:12.5px; color:#64748b; margin-bottom:12px; }}
  .bh-guide {{ border-top:1px solid #f1f5f9; padding-top:8px; }}
  .sc-kv {{ display:grid; grid-template-columns:64px 1fr; gap:8px; font-size:12.5px; color:#334155; padding:6px 0; border-bottom:1px solid #f8fafc; }}
  .sc-kv span {{ color:#64748b; font-weight:500; }}

  .goals-grid {{ display:grid; grid-template-columns:repeat(4, 1fr); gap:14px; }}
  .goal-pod {{ background:#f8fafc; border:1px solid #e5e9f0; border-radius:14px; padding:15px; display:flex; flex-direction:column; justify-content:space-between; }}
  .goal-top {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; }}
  .goal-pod h4 {{ margin:0 0 10px; font-size:13.5px; color:#0f172a; line-height:1.45; }}
  .goal-nums {{ display:grid; grid-template-columns:repeat(3, 1fr); background:#ffffff; border:1px solid #eef2f6; border-radius:9px; padding:8px; text-align:center; margin-bottom:8px; }}
  .goal-nums span {{ display:block; font-size:10.5px; color:#94a3b8; }}
  .goal-nums strong {{ font-size:13px; color:#0f172a; }}
  .goal-pod p {{ margin:0; font-size:12px; color:#64748b; line-height:1.5; }}
  .chart-box {{ background:#ffffff; border:1px solid #e5e9f0; border-radius:16px; padding:18px 20px; box-shadow:0 1px 2px rgba(15,23,42,0.02); }}

  @media (max-width:1060px) {{
    .exec-bento, .goals-grid {{ grid-template-columns:repeat(2, 1fr); }}
    .grid-2, .grid-radar, .bh-grid {{ grid-template-columns:1fr; }}
  }}
  @media (max-width:600px) {{
    .exec-bento, .goals-grid {{ grid-template-columns:1fr; }}
  }}
</style>
</head>
<body>
<div class="container">
  <header class="topbar">
    <div class="profile-cluster">
      {avatar_html}
      <div>
        <div class="profile-title-row">
          <h1>{_esc(player_meta.get('persona_name'))}</h1>
          <span class="rank-journey">
            {medal_cur_html} {_esc(cur_rank_disp)}
            <span style="color:#94a3b8">→</span>
            {medal_tgt_html} {_esc(profile_cfg.get('target_rank_name'))}
          </span>
          <span class="tier-tag">Patch {_esc(player_meta.get('latest_patch'))}</span>
        </div>
        <div class="profile-sub">
          主修 4 号位战术追踪档案 · ID {profile_cfg.get('account_id')} · 快照 <code>{_esc(snapshot_tag)}</code>
        </div>
      </div>
    </div>
    <nav class="nav-tabs" aria-label="视图切换">
      <button type="button" class="tab-btn active" onclick="switchTab('reviews', this)">重点场次复盘 ({len(review_html_cards)})</button>
      <button type="button" class="tab-btn" onclick="switchTab('overview', this)">全局诊断与数据</button>
      <button type="button" class="tab-btn" onclick="switchTab('benchmarks', this)">四大标杆英雄</button>
      <button type="button" class="tab-btn" onclick="switchTab('trends', this)">成长趋势账本</button>
    </nav>
  </header>

  <!-- 4-POD EXECUTIVE BENTO STRIP -->
  <section class="exec-bento">
    <div class="exec-pod">
      <div class="pod-label"><span>主修 4 号位胜率表现</span><span class="res-pill pill-win">{analysis['pos4_count']} 场专精</span></div>
      <div class="pod-ring-wrap">
        {_winrate_ring_svg(float(analysis['pos4_win_rate']))}
        <div class="pod-ring-meta">
          <strong>4号位 {analysis['pos4_win_rate']}%</strong>
          <span>全样本 {analysis['match_count']} 场 ({analysis['win_rate']}%)</span>
          <span>对黑联赛 87.5% (7-1)</span>
        </div>
      </div>
    </div>

    <div class="exec-pod">
      <div class="pod-label"><span>顺 / 均 / 逆风局势均分</span><span>{tsum.get('deep_evaluated_count', 0)} 场录像级</span></div>
      <div class="mini-bars-stack">
        <div class="mbar-row"><span>顺风</span><div class="mbar-track"><div class="mbar-fill" style="width:{min(100,int(ahead_sc))}%;background:#10b981;"></div></div><strong>{tsum.get('avg_ahead_score') or '-'}</strong></div>
        <div class="mbar-row"><span>均势</span><div class="mbar-track"><div class="mbar-fill" style="width:{min(100,int(even_sc))}%;background:#4f46e5;"></div></div><strong>{tsum.get('avg_even_score') or '-'}</strong></div>
        <div class="mbar-row"><span>逆风</span><div class="mbar-track"><div class="mbar-fill" style="width:{min(100,int(def_sc))}%;background:#f59e0b;"></div></div><strong>{tsum.get('avg_deficit_score') or '-'}</strong></div>
      </div>
    </div>

    <div class="exec-pod">
      <div class="pod-label"><span>假眼平均存活寿命</span><span>满分 360s</span></div>
      <div>
        <div class="pod-big-val">{tsum.get('avg_obs_lifespan_sec') or '-'}<small>秒 ({obs_pct}%)</small></div>
        <div class="mbar-track" style="margin-top:7px;"><div class="mbar-fill" style="width:{obs_pct}%;background:#10b981;"></div></div>
      </div>
      <div class="pod-sub-row">
        <span>7m智慧符 <b>{tsum.get('wisdom_7m_rate_pct') or '-'}%</b></span>
        <span>场均灯台 <b>{tsum.get('avg_watcher_captures') or '-'}次</b></span>
      </div>
    </div>

    <div class="exec-pod">
      <div class="pod-label"><span>中期成型与生存纪律</span><span>超凡线 ≤15.5m</span></div>
      <div class="pod-big-val">{m.get('avg_first_core_min') or '-'}<small>min 首件核心装</small></div>
      <div class="pod-sub-row">
        <span>场均死 <b>{m.get('avg_deaths')}</b> (胜{m.get('avg_deaths_win')}/败{m.get('avg_deaths_loss')})</span>
        <span>闲逛 <b>{tsum.get('avg_idle_wander_minutes') or '-'}m</b></span>
      </div>
    </div>
  </section>

  <!-- TAB 1: COLLAPSIBLE SWISS-GRID MATCH DOSSIERS -->
  <div id="tab-reviews" class="tab-pane active">
    <div class="list-toolbar">
      <div class="lt-left">
        <span class="lt-title">L3 原生 .dem 帧级典型对局档案</span>
        <div class="seg-control">
          <button type="button" class="seg-btn active" onclick="filterMatches('all', this)">全部 ({len(review_html_cards)})</button>
          <button type="button" class="seg-btn" onclick="filterMatches('loss', this)">败局痛点</button>
          <button type="button" class="seg-btn" onclick="filterMatches('win', this)">胜局压制</button>
        </div>
      </div>
      <div class="lt-right">
        <button type="button" class="ghost-btn" onclick="setAllMatchCards(true)">全部展开</button>
        <button type="button" class="ghost-btn" onclick="setAllMatchCards(false)">全部收起</button>
      </div>
    </div>
    {''.join(review_html_cards)}
  </div>

  <!-- TAB 2: SYMMETRIC OVERVIEW -->
  <div id="tab-overview" class="tab-pane">
    <div class="grid-2">
      <div class="surface-card">
        <h3>值得继续保持的优势高光</h3>
        {strengths_cards}
      </div>
      <div class="surface-card">
        <h3>冲分最高优先级改进短板</h3>
        {bottleneck_cards}
      </div>
    </div>
    <div class="grid-radar">
      <div class="surface-card">
        <h3>五维能力雷达 (万古65 / 超凡80)</h3>
        {radar_svg}
      </div>
      <div class="surface-card">
        <h3>队列拆解与高频英雄表现</h3>
        <div class="table-scroll">
          <table><thead><tr><th>对局场景</th><th>场次</th><th>胜-负</th><th>胜率</th><th>场均死</th><th>参战率</th><th>KDA</th></tr></thead><tbody>{queue_rows}</tbody></table>
        </div>
        <div style="height:14px;"></div>
        <div class="table-scroll">
          <table><thead><tr><th>英雄</th><th>主位置</th><th>场次</th><th>胜-负</th><th>胜率</th><th>KDA</th><th>场均死</th><th>参战率</th><th>GPM</th></tr></thead><tbody>{hero_rows}</tbody></table>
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
    <div class="surface-card">
      <h3>阶段量化训练目标看板</h3>
      <div class="goals-grid">{goal_cards}</div>
    </div>
    <div class="grid-2">{chart_wr}{chart_deaths}{chart_kp}{chart_core}</div>
    <div class="surface-card">
      <h3>历史周期快照归档</h3>
      <div class="table-scroll">
        <table><thead><tr><th>快照标识</th><th>记录时间</th><th>样本数</th><th>总胜率</th><th>4号位胜率</th><th>场均死</th><th>参战率</th><th>首件核心装</th></tr></thead><tbody>{snap_rows}</tbody></table>
      </div>
    </div>
  </div>
</div>
<script>
{SHARED_MAP_JS}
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
  if (btn) btn.textContent = isExp ? '收起 ▴' : '展开 ▾';
}}

function setAllMatchCards(expand) {{
  document.querySelectorAll('.match-dossier-card').forEach(card => {{
    if (card.style.display === 'none') return;
    card.classList.toggle('expanded', expand);
    const btn = card.querySelector('.btn-expand-toggle');
    if (btn) btn.textContent = expand ? '收起 ▴' : '展开 ▾';
  }});
}}

function filterMatches(mode, chipBtn) {{
  chipBtn.parentElement.querySelectorAll('.seg-btn').forEach(c => c.classList.remove('active'));
  chipBtn.classList.add('active');
  document.querySelectorAll('.match-dossier-card').forEach(card => {{
    const res = card.getAttribute('data-result');
    card.style.display = (mode === 'all' || res === mode) ? '' : 'none';
  }});
}}
</script>
</body></html>"""
