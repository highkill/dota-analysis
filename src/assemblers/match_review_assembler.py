"""Single-Match Deep Tactical Review Assembler (Module 4 `src/assemblers/match_review_assembler.py`).
V3 Four-Chapter Narrative Edition (Editorial Daylight Studio):
  - Chapter 1: Draft Matchup, 6-Axis Capability Comparison & Team/Pos-4 Win Conditions
  - Chapter 2: Full-Match Chronological Timeline (Should-Do vs Actually-Did vs Rationality Critique)
  - Chapter 3: Second-by-Second (`MM:SS`) Micro-Operation Microscope (Laning Exchanges & Top 3 Teamfights)
  - Chapter 4: Executive Closing Summary, Grade & Next-Game Commandments
  - Appendix: Complete Strengths/Weaknesses Archive & Frame-Level Statistical Audit Tables
"""

from __future__ import annotations

import html
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from src.assemblers.asset_manager import AssetManager, MASTER_ASSETS_DIR
from src.assemblers.combat_player import (
    COMBAT_PLAYER_CSS,
    COMBAT_PLAYER_JS,
    render_combat_replay_widget,
)
from src.assemblers.svg_minimap import (
    render_chapter_minimap_svg,
    render_gold_macro_curve_svg,
    render_tactical_minimap_svg,
)
from src.assemblers.verifier import ReviewFactVerifier
from src.constants_zh import get_item_cn
from src.features.entities import MacroState, MatchFeatureBundle, MicroSequenceWindow
from src.strategies.base import MatchStrategyReport, MicroCoachEvaluation, fmt_clock

TIER_BADGE_CN = {
    "L3_DEM": "L3 原生.dem帧级解析 (含全场秒级技能目标/物品/受控/破雾/血蓝坐标)",
    "L2_PARSED": "L2 录像事件级解析 (含0-10m热区/逐波团战/眼位寿命/神符莲花)",
    "L1_BASIC": "L1 基础结算面板 (超过14天未解析老局，不强编过程细节)",
}

AXIS_LABELS = [
    ("initiation", "先手开团"),
    ("counter_save", "反手救人"),
    ("aoe_waveclear", "AOE清场"),
    ("tower_push", "推塔控盾"),
    ("pickoff_mobility", "抓单机动"),
    ("late_scaling", "后期上限"),
]


def ensure_minimap_asset(reports_root: Path) -> Optional[Path]:
    src = MASTER_ASSETS_DIR / "dota_map_740.webp"
    if not src.exists():
        return None
    assets_dir = reports_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    dst = assets_dir / "dota_map_740.webp"
    if not dst.exists() or dst.stat().st_size != src.stat().st_size:
        shutil.copy2(src, dst)
    return dst


def _esc(v: object) -> str:
    return html.escape(str(v if v is not None else ""))


def _short_phase(raw_phase: str) -> str:
    if "对线" in raw_phase:
        return "对线博弈"
    if "游走" in raw_phase:
        return "游走节点"
    if "顺风" in raw_phase:
        return "顺风压制"
    if "均势" in raw_phase:
        return "均势破局"
    if "逆风" in raw_phase:
        return "逆风运营"
    if "视野" in raw_phase or "暗图" in raw_phase:
        return "暗图视野"
    if "团战" in raw_phase or "死亡" in raw_phase:
        return "团战生存"
    return raw_phase[:6]


def _clean_title(raw_title: str) -> str:
    return re.sub(r"^【[^】]{2,10}】\s*", "", raw_title).strip()


def _score_bar_cls(val: Optional[int]) -> str:
    if val is None:
        return "sb-na"
    if val >= 80:
        return "sb-hi"
    if val >= 68:
        return "sb-mid"
    return "sb-lo"


def _tier_pill_cls(tier: str) -> str:
    if tier == "EFFECTIVE":
        return "verdict-pill vp-good"
    if tier == "DEVIATED":
        return "verdict-pill vp-bad"
    return "verdict-pill vp-mid"


def _grade_cls(grade: str) -> str:
    if grade.startswith("S") or grade.startswith("A"):
        return "grade-crest gc-high"
    if grade.startswith("B"):
        return "grade-crest gc-mid"
    return "grade-crest gc-low"


def _render_phase_mini_bars(phase_scores: Dict[str, Optional[int]]) -> str:
    specs = [
        ("对线", phase_scores.get("laning")),
        ("游走", phase_scores.get("rotation")),
        ("顺风", phase_scores.get("ahead")),
        ("均势", phase_scores.get("even")),
        ("逆风", phase_scores.get("deficit")),
        ("视野", phase_scores.get("dark_vision")),
        ("团战", phase_scores.get("teamfight")),
    ]
    cols = []
    for label, val in specs:
        cls = _score_bar_cls(val)
        v_txt = str(val) if val is not None else "—"
        pct = max(12, min(100, int(val))) if val is not None else 0
        cols.append(
            f'<div class="pbar-item {cls}">'
            f'<div class="pbar-top"><span>{label}</span><strong>{v_txt}</strong></div>'
            f'<div class="pbar-track"><div class="pbar-fill" style="width:{pct}%"></div></div>'
            f'</div>'
        )
    return f'<div class="pbar-grid">{"".join(cols)}</div>'


class DeepMatchReviewAssembler:
    def __init__(self, verifier: Optional[ReviewFactVerifier] = None) -> None:
        self.verifier = verifier or ReviewFactVerifier()

    def assemble_markdown(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        archetype_tag: str = "深度战术复盘",
    ) -> str:
        ok, errs = self.verifier.verify_report(fb, report)
        if not ok:
            raise ValueError(f"Match {fb.match_id} 防幻觉事实校验未通过: {errs}")

        res_cn = "胜利" if fb.win else "失利"
        dur_min = round(fb.duration_sec / 60.0, 1)
        tier_desc = TIER_BADGE_CN.get(fb.data_tier, fb.data_tier)
        cs = report.closing_summary
        grade_str = f" | **综合战术评级**: `{cs.overall_grade} ({cs.grade_score}分)`" if cs else ""

        lines: List[str] = [
            f"# [{archetype_tag}] Match `{fb.match_id}` — {fb.hero_cn} ({res_cn}, {dur_min}分钟, {fb.queue_label})",
            "",
            f"- **数据解析等级**: `{tier_desc}` | **时间**: `{fb.match_date}` | **版本**: `{fb.patch_name}`"
            + (f" | **联赛**: `{fb.league_name}`" if fb.league_name else "")
            + grade_str,
            f"- **双方阵容**: 己方（{'、'.join(fb.ally_lineup_cn)}） vs 敌方（{'、'.join(fb.enemy_lineup_cn)}）",
            f"- **个人总览**: `{fb.detected_role}号位` | KDA `{fb.kills}/{fb.deaths}/{fb.assists}` (`{fb.kda_ratio}`) | 参战率 `{fb.kill_participation*100:.1f}%` | GPM/XPM `{fb.gold_per_min}/{fb.xp_per_min}` | 伤害占比 `{fb.damage_share*100:.1f}%`",
            f"- **分阶段战术评分**: 对线与弃线 `{report.phase_scores.get('laning') or '-'}` | 游走与节点 `{report.phase_scores.get('rotation') or '-'}` | 顺风压制 `{report.phase_scores.get('ahead') or '无顺风期'}` | 均势破局 `{report.phase_scores.get('even') or '-'}` | 逆风转型 `{report.phase_scores.get('deficit') or '无逆风期'}` | 视野与暗图 `{report.phase_scores.get('dark_vision') or '-'}` | 团战与生存 `{report.phase_scores.get('teamfight') or '-'}`",
            "",
            "---",
            "",
        ]

        # CHAPTER 1: DRAFT & WIN CONDITIONS
        dp_eval = report.draft_plan
        if dp_eval:
            lines.extend([
                "## 第一章：双方阵容博弈与我方制胜纲领",
                "",
                f"- **阵容优劣与强势期对比**: {dp_eval.draft_advantage_summary}",
                "",
                "### 1.1 我方阵容要赢的 3 条铁律",
            ])
            for idx, wc in enumerate(dp_eval.team_win_conditions, start=1):
                lines.append(f"{idx}. {wc}")
            lines.extend(["", f"### 1.2 你（{fb.detected_role}号位·{fb.hero_cn}）的本局专属考纲"])
            for idx, md in enumerate(dp_eval.pos4_match_mandates, start=1):
                lines.append(f"{idx}. {md}")
            lines.extend(["", f"- **本局剧本兑现度评判**: {dp_eval.script_execution_verdict}", "", "---", ""])

        if fb.data_tier == "L1_BASIC":
            lines.extend(["> 注：本局录像早于14天且未被OpenDota解析，按防幻觉原则不输出逐秒时间轴与操作显微镜。"])
            return "\n".join(lines)

        # CHAPTER 2: FULL CHRONOLOGICAL TIMELINE
        if report.chapter_evaluations:
            ch_by_idx = {ch.chapter_index: ch for ch in fb.timeline_chapters}
            lines.extend(["## 第二章：全时段「应做 vs 实做」时间轴复盘", ""])
            for cev in report.chapter_evaluations:
                icon = "🟢" if cev.rating_tier == "EFFECTIVE" else ("🔴" if cev.rating_tier == "DEVIATED" else "🟡")
                ch_obj = ch_by_idx.get(cev.chapter_index)
                lines.extend([
                    f"### 阶段 {cev.chapter_index} · {cev.label} (`{cev.time_range_str}` | 经济差 `{cev.gold_delta_str}` | {icon} {cev.rating_label})",
                    f"- **🎯 本段应该干什么**: {cev.should_do}",
                    f"- **📍 你实际在干什么**: {cev.actually_did_summary}",
                ])
                if ch_obj and (ch_obj.heatmap_cells or ch_obj.map_events):
                    ka_c = sum(1 for e in ch_obj.map_events if e.get("kind") in ("kill", "assist"))
                    d_c = sum(1 for e in ch_obj.map_events if e.get("kind") == "death")
                    obs_c = sum(1 for e in ch_obj.map_events if e.get("kind") == "obs")
                    sen_c = sum(1 for e in ch_obj.map_events if e.get("kind") == "sen")
                    act_c = sum(1 for e in ch_obj.map_events if e.get("kind") == "action")
                    lines.append(
                        f"  - *本段地图沙盘标注*: 活动热区网格 {len(ch_obj.heatmap_cells)} 处 | 击杀/助攻点位 {ka_c} 处 | 阵亡点位 {d_c} 处 | 视野落点 假眼{obs_c}/真眼{sen_c} | 雾/符/莲节点 {act_c} 处"
                    )
                if cev.key_actions:
                    lines.append("  - *关键行动轨迹*: " + " → ".join(cev.key_actions[:7]))
                if cev.objectives_summary:
                    lines.append("  - *地图目标事件*: " + "；".join(cev.objectives_summary))
                lines.extend([f"- **⚖️ 合理性与价值评判**: {cev.coach_critique}", ""])
            lines.extend(["---", ""])

        # CHAPTER 3: SECOND-BY-SECOND MICRO-OPERATION MICROSCOPE
        if fb.micro_windows and report.micro_evaluations:
            lines.extend(["## 第三章：重点时段逐秒（MM:SS）操作显微镜", ""])
            for mw, mev in zip(fb.micro_windows, report.micro_evaluations):
                icon = "🟢" if mev.verdict_tier == "EFFECTIVE" else ("🔴" if mev.verdict_tier == "DEVIATED" else "🟡")
                lines.extend([
                    f"### 🔍 {mev.title} — {mev.outcome_label} ({icon} {mev.verdict_badge})",
                    f"- **开战前站位与状态检查**: {mev.positioning_audit}",
                ])
                if mev.team_exchange_note:
                    lines.append(f"- **敌我关键技能/道具交换账单**: {mev.team_exchange_note}")
                if mw.steps:
                    lines.append("- **逐秒操作流还原**:")
                    for st in mw.steps[:18]:
                        actor_tag = "【你】" if st.actor_is_self else f"【{st.actor_cn}】"
                        vit_part = f" *({st.vitals_note})*" if st.vitals_note else ""
                        lines.append(f"  - `{fmt_clock(st.time_sec)}` `[{st.badge}]` {actor_tag} {st.description_cn}{vit_part}")
                if mev.operation_highlights:
                    lines.append("- **✅ 本波操作亮点**: " + "；".join(mev.operation_highlights))
                if mev.operation_flaws_and_fixes:
                    lines.append("- **🔧 微操败笔与正确解法**: " + "；".join(mev.operation_flaws_and_fixes))
                lines.append("")
            lines.extend(["---", ""])

        # CHAPTER 4: EXECUTIVE CLOSING SUMMARY
        if cs:
            lines.extend([
                f"## 第四章：本局终极复盘总结（综合评级：`{cs.overall_grade}`）",
                "",
                f"- **一句话胜负总定性**: {cs.one_line_verdict}",
                f"- **「剧本 vs 实况」最大偏差时段**: {cs.biggest_script_deviation}",
                "- **✅ 本局必须保留的 Top 2 高光肌肉记忆**:",
            ])
            for kh in cs.top_2_keep_highlights:
                lines.append(f"  - {kh}")
            lines.append("- **🎯 带入下一把的 Top 2 刚性执行指令**:")
            for nm in cs.top_2_next_game_mandates:
                lines.append(f"  - **{nm}**")
            lines.extend(["", "---", ""])

        # APPENDIX: COMPLETE STRENGTHS / WEAKNESSES & STATISTICAL TABLES (backwards-compatible)
        lines.extend([
            "## 附录一：本局全量优缺点双向清单",
            "",
            "### ✅ 做得好的地方（Strengths to Keep）",
        ])
        for idx, s in enumerate(report.strengths, start=1):
            lines.extend([
                f"{idx}. **[{s.phase}] {s.title}** *(归因: {s.attribution})*",
                f"   - **实锤证据**: {s.fact_evidence}",
                f"   - **战术价值**: {s.why_chain}",
            ])
        lines.extend(["", "### 🔧 需要重点改进的不足（Weaknesses & Counterfactual Drills）"])
        for idx, w in enumerate(report.weaknesses, start=1):
            lines.extend([
                f"{idx}. **[{w.phase}] {w.title}** *(归因: {w.attribution})*",
                f"   - **实锤证据**: {w.fact_evidence}",
                f"   - **两层因果链**: {w.why_chain}",
                f"   - **反事实推演与正确解法**: {w.counterfactual_or_advice}",
                f"   - **🎯 下把必练微习惯**: **{w.next_game_drill or '盯紧上述关键节点执行'}**",
            ])

        lines.extend([
            "",
            "---",
            "",
            "## 附录二：全量逐波统计审计表",
            "",
            f"### 1. 逐波大团战完整过程审计（共 {len(fb.teamfights)} 波）",
            "| 团战 | 时间窗 | 开团局势 | 参战人数(我:敌) | 你是否参战 | 己方首死? | 技能/物品释放 | 双方阵亡 | 经济得失 | 战后65s地图转化 |",
            "| :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: | :---: | :--- |",
        ])
        for tf in fb.teamfights:
            sp_cnt = sum(tf.player_spells_cast.values())
            it_used = "、".join(f"{get_item_cn(k)}×{v}" for k, v in list(tf.player_items_used.items())[:3]) or "无"
            conv_s = "、".join(tf.objectives_converted_65s) or "-"
            lines.append(
                f"| #{tf.index} | `{fmt_clock(tf.start_sec)}-{fmt_clock(tf.end_sec)}` | {tf.macro_state}({tf.our_gold_adv_before:+d}) | "
                f"**{tf.our_participants}v{tf.enemy_participants}** | {'✅' if tf.player_participated else '缺席'} | "
                f"{'⚠️首死' if tf.player_died_first_on_team else ('阵亡' if tf.player_died else '存活')} | "
                f"技能{sp_cnt}次 / 物品:{it_used} | {tf.our_deaths}:{tf.enemy_deaths} | `{tf.our_gold_swing:+d}` | {conv_s} |"
            )

        lines.extend([
            "",
            f"### 2. 每次阵亡五维环境审计（共 {len(fb.deaths_list)} 次）",
            "| 死亡时间 | 击杀者 | 当时局势 | 场景归类 | 死前20s在插排眼? | 未按出的已购保命装 | 1800码孤立? | ±12s换命? |",
            "| :---: | :---: | :---: | :--- | :---: | :--- | :---: | :---: |",
        ])
        for d in fb.deaths_list:
            scene = "团战己方首死" if d.first_allied_death_in_fight else ("大团战阵亡" if d.in_teamfight else "团战外单抓/小遭遇")
            iso_s = "孤立无队友" if d.isolated_no_ally_1800 is True else ("有队友" if d.isolated_no_ally_1800 is False else "-")
            lines.append(
                f"| `{fmt_clock(d.time_sec)}` | {d.killer_cn} | {d.macro_state}{'(外塔全掉)' if d.all_t1_fallen else ''} | {scene} | "
                f"{'⚠️是' if d.warding_within_20s_before else '否'} | {'、'.join(d.unused_owned_save_items_cn) or '-'} | "
                f"{iso_s} | {'✅有交换' if d.traded_within_12s else '❌白给'} |"
            )

        obs_w = [w for w in fb.wards if w.ward_type == "observer"]
        lines.extend([
            "",
            f"### 3. 视野全生命周期审计（假眼 {len(obs_w)} 颗 / 真眼 {fb.sen_placed or 0} 颗 / 反眼 {fb.obs_killed or 0} 颗）",
            "| 插眼时间 | 地图区域 | 点位属性 | 当时局势 | 借雾落眼? | 存活秒数(满360s) | 结局状态 |",
            "| :---: | :--- | :---: | :---: | :---: | :---: | :--- |",
        ])
        for w in obs_w:
            outcome = f"⚠️被【{w.destroyed_by_cn}】早反" if w.was_dewarded_early else "✅自然到期/高存活"
            lines.append(
                f"| `{fmt_clock(w.placed_sec)}` | {w.zone_cn} | {'固定高台' if w.is_cliff_pillar else '非标草丛/路灯'} | "
                f"{w.macro_state}{'(暗图)' if w.all_t1_fallen else ''} | {'✅是' if w.placed_near_smoke else '否'} | "
                f"`{w.lifespan_sec if w.lifespan_sec is not None else '-'}s` | {outcome} |"
            )

        return "\n".join(lines)

    def _render_findings_list_html(self, items: list, is_strength: bool, max_items: Optional[int] = None) -> str:
        subset = items[:max_items] if max_items is not None else items
        if not subset:
            empty_msg = "本局无深度过程高光记录" if is_strength else "本局各阶段执行均达标！"
            return f'<div class="muted-note">{empty_msg}</div>'
        blocks = []
        for it in subset:
            p_short = _short_phase(it.phase)
            clean_t = _clean_title(it.title)
            if is_strength:
                blocks.append(
                    f"""
                    <div class="finding-card is-strength">
                      <div class="fc-head">
                        <span class="fc-tag tag-emerald">{_esc(p_short)}</span>
                        <strong>{_esc(clean_t)}</strong>
                      </div>
                      <div class="fc-rows">
                        <div class="fc-row"><span class="fc-lbl">实证</span><div>{_esc(it.fact_evidence)}</div></div>
                        <div class="fc-row"><span class="fc-lbl">价值</span><div>{_esc(it.why_chain)}</div></div>
                        <div class="fc-row"><span class="fc-lbl">保持</span><div>{_esc(it.counterfactual_or_advice)}</div></div>
                      </div>
                    </div>
                    """
                )
            else:
                drill_html = (
                    f'<div class="fc-drill"><span>下把微习惯</span>{_esc(it.next_game_drill)}</div>'
                    if it.next_game_drill
                    else ""
                )
                blocks.append(
                    f"""
                    <div class="finding-card is-weakness">
                      <div class="fc-head">
                        <span class="fc-tag tag-amber">{_esc(p_short)}</span>
                        <strong>{_esc(clean_t)}</strong>
                      </div>
                      <div class="fc-rows">
                        <div class="fc-row"><span class="fc-lbl">实证</span><div>{_esc(it.fact_evidence)}</div></div>
                        <div class="fc-row"><span class="fc-lbl">归因</span><div>{_esc(it.why_chain)}</div></div>
                        <div class="fc-row"><span class="fc-lbl">解法</span><div>{_esc(it.counterfactual_or_advice)}</div></div>
                      </div>
                      {drill_html}
                    </div>
                    """
                )
        return "".join(blocks)

    def _render_lineup_mini_avatars(
        self,
        fb: MatchFeatureBundle,
        am: AssetManager,
        rel_prefix: str,
    ) -> str:
        def _icon(h_cn: str, is_me: bool = False) -> str:
            src = am.hero_icon_href(hero_cn=h_cn, rel_prefix=rel_prefix)
            me_cls = " is-me" if is_me else ""
            if src:
                return f'<img src="{_esc(src)}" alt="{_esc(h_cn)}" title="{_esc(h_cn)}" class="mini-hicon{me_cls}" loading="lazy"/>'
            return f'<span class="mini-hfallback{me_cls}" title="{_esc(h_cn)}">{_esc(h_cn[:1])}</span>'

        allies = "".join(_icon(cn, is_me=(cn == fb.hero_cn)) for cn in fb.ally_lineup_cn[:5])
        enemies = "".join(_icon(cn, is_me=False) for cn in fb.enemy_lineup_cn[:5])
        return f'<div class="lineup-avatars"><div class="la-team">{allies}</div><span class="la-vs">VS</span><div class="la-team">{enemies}</div></div>'

    def _render_visual_item_and_counters_box(
        self,
        fb: MatchFeatureBundle,
        am: AssetManager,
        rel_prefix: str,
    ) -> str:
        if fb.data_tier == "L1_BASIC":
            return ""
        ln = fb.laning
        rot = fb.rotation

        item_nodes = []
        for kt in fb.key_item_timings:
            ikey = str(kt.get("item", ""))
            icn = str(kt.get("item_cn", ikey))
            t_str = fmt_clock(int(kt.get("time_sec", 0)))
            isrc = am.item_icon_href(ikey, rel_prefix=rel_prefix)
            img_html = (
                f'<img src="{_esc(isrc)}" alt="{_esc(icn)}" loading="lazy"/>'
                if isrc
                else f'<span class="it-fb">{_esc(icn[:2])}</span>'
            )
            item_nodes.append(
                f'<div class="it-step" title="{_esc(icn)} ({t_str})">'
                f'<div class="it-thumb">{img_html}</div>'
                f'<span class="it-time">{t_str}</span>'
                f'<span class="it-name">{_esc(icn.split("(")[0])}</span>'
                f'</div>'
            )
        timeline_html = (
            '<span class="it-arrow">→</span>'.join(item_nodes)
            if item_nodes
            else '<span class="muted-note">无核心大件记录</span>'
        )

        wis_txt = "已控" if (rot and rot.team_secured_7m_wisdom) else "丢失"
        wis_cls = "good" if (rot and rot.team_secured_7m_wisdom) else "bad"
        watcher_cnt = rot.watcher_captures if rot else 0
        lotus_cnt = ln.lotus_used_count if ln else 0
        pull_drag = f"{ln.pull_events_count} / {ln.wave_drag_events_count}" if ln else "-"

        return f"""
        <div class="tactical-strip-card">
          <div class="ts-items-col">
            <div class="ts-label">关键装备成型轨迹</div>
            <div class="it-timeline">{timeline_html}</div>
          </div>
          <div class="ts-counters-col">
            <div class="ts-tile"><span>7m智慧符</span><strong class="{wis_cls}">{wis_txt}</strong></div>
            <div class="ts-tile"><span>占领灯台</span><strong>{watcher_cnt} 次</strong></div>
            <div class="ts-tile"><span>夺取莲花</span><strong>{lotus_cnt} 颗</strong></div>
            <div class="ts-tile"><span>拉野/勾兵</span><strong>{pull_drag}</strong></div>
            <div class="ts-tile"><span>个人开雾</span><strong>{fb.smoke_uses} 次</strong></div>
          </div>
        </div>
        """

    def assemble_html_card(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        archetype_tag: str = "深度战术复盘",
        standalone_link: Optional[str] = None,
        card_index: int = 1,
        default_expanded: bool = False,
        map_image_href: str = "./assets/dota_map_740.webp",
        asset_mgr: Optional[AssetManager] = None,
    ) -> str:
        """Render an editorial 4-column Swiss-grid collapsible Match Row for Dashboard Tab 1."""
        ok, errs = self.verifier.verify_report(fb, report)
        if not ok:
            raise ValueError(f"Match {fb.match_id} 防幻觉事实校验未通过: {errs}")

        am = asset_mgr or AssetManager(allow_download=False)
        res_cls = "is-win" if fb.win else "is-loss"
        badge_cls = "res-pill pill-win" if fb.win else "res-pill pill-loss"
        badge_txt = "胜利" if fb.win else "失利"
        dur_min = round(fb.duration_sec / 60.0, 1)
        tier_short = "L3 .dem" if fb.data_tier == "L3_DEM" else ("L2 录像" if fb.data_tier == "L2_PARSED" else "L1 面板")
        queue_disp = fb.league_name if fb.league_name else fb.queue_label
        short_date = fb.match_date[5:16] if len(fb.match_date) >= 16 else fb.match_date
        grade_str = report.closing_summary.overall_grade if report.closing_summary else ""
        grade_pill = f'<span class="tier-tag">评级 {_esc(grade_str)}</span>' if grade_str else ""

        hero_img = am.hero_portrait_href(hero_id=fb.hero_id, hero_cn=fb.hero_cn, rel_prefix="./assets")
        portrait_html = (
            f'<img src="{_esc(hero_img)}" alt="{_esc(fb.hero_cn)}" class="hero-portrait-img" loading="lazy"/>'
            if hero_img
            else f'<div class="hero-portrait-fb">{_esc(fb.hero_cn[:2])}</div>'
        )

        top_strength = _clean_title(report.strengths[0].title) if report.strengths else "稳健执行基础职责"
        top_weakness = _clean_title(report.weaknesses[0].title) if report.weaknesses else "无显著短板失误"
        phase_bars_html = _render_phase_mini_bars(report.phase_scores)
        lineup_avatars_html = self._render_lineup_mini_avatars(fb, am, rel_prefix="./assets")

        exec_digest_banner = ""
        if report.draft_plan and report.closing_summary:
            exec_digest_banner = f"""
            <div class="exec-narrative-preview">
              <div><span class="enp-lbl">阵容剧本兑现</span> {_esc(report.draft_plan.script_execution_verdict)}</div>
              <div><span class="enp-lbl">终局总结定性</span> {_esc(report.closing_summary.one_line_verdict)}</div>
            </div>
            """

        visuals_html = ""
        if fb.data_tier != "L1_BASIC":
            minimap_svg = render_tactical_minimap_svg(fb, map_image_href=map_image_href)
            macro_svg = render_gold_macro_curve_svg(fb)
            visuals_html = f"""
            <div class="bento-visual-grid">
              <div class="bento-panel map-bento">
                {minimap_svg}
              </div>
              <div class="bento-right-stack">
                <div class="bento-panel">
                  {macro_svg}
                </div>
                {self._render_visual_item_and_counters_box(fb, am, rel_prefix="./assets")}
              </div>
            </div>
            """

        strengths_digest = self._render_findings_list_html(report.strengths, is_strength=True, max_items=2)
        weaknesses_digest = self._render_findings_list_html(report.weaknesses, is_strength=False, max_items=2)

        jump_btn_top = (
            f'<a href="{_esc(standalone_link)}" class="btn-jump" onclick="event.stopPropagation()">完整复盘 ↗</a>'
            if standalone_link
            else ""
        )

        footer_cta = ""
        if standalone_link:
            footer_cta = f"""
            <div class="dossier-footer-bar">
              <span>独立精讲报告含：<b>① 双方阵容博弈与取胜纲领</b> · <b>② 全场 {len(report.chapter_evaluations)} 阶段「应做 vs 实做」时间轴</b> · <b>③ {len(report.micro_evaluations)} 段逐秒（MM:SS）操作显微镜</b> · <b>④ 终局总结面板</b></span>
              <a href="{_esc(standalone_link)}" class="footer-jump-link">进入四章完整深度复盘页 →</a>
            </div>
            """

        exp_cls = "expanded" if default_expanded else ""
        btn_label = "收起 ▴" if default_expanded else "展开 ▾"
        death_cls = " class='bad'" if fb.deaths >= 10 else ""

        return f"""
        <article class="match-dossier-card {res_cls} {exp_cls}" data-result="{'win' if fb.win else 'loss'}">
          <div class="md-summary-grid" onclick="toggleMatchCard(this)" role="button" tabindex="0">
            <div class="md-col-hero">
              <div class="portrait-wrap">
                {portrait_html}
                <span class="role-chip">Pos {fb.detected_role}</span>
              </div>
              <div class="hero-meta-stack">
                <div class="hm-row1">
                  <strong class="hm-name">{_esc(fb.hero_cn)}</strong>
                  <span class="{badge_cls}">{badge_txt}</span>
                  {grade_pill}
                  <span class="hm-dur">{dur_min}m</span>
                </div>
                <div class="hm-archetype">{_esc(archetype_tag)}</div>
                <div class="hm-sub">{_esc(queue_disp)} · {short_date} · <em>{tier_short}</em></div>
              </div>
            </div>

            <div class="md-col-kda">
              <div class="kda-numbers">
                <span>{fb.kills}</span><i>/</i><span{death_cls}>{fb.deaths}</span><i>/</i><span>{fb.assists}</span>
                <small>{fb.kda_ratio} KDA</small>
              </div>
              <div class="kda-metrics">参战 {fb.kill_participation*100:.0f}% · GPM {fb.gold_per_min}</div>
              {lineup_avatars_html}
            </div>

            <div class="md-col-scores">
              {phase_bars_html}
              <div class="digest-lines">
                <div class="dl-row"><i class="dot dot-emerald"></i><span>{_esc(top_strength)}</span></div>
                <div class="dl-row"><i class="dot dot-amber"></i><span>{_esc(top_weakness)}</span></div>
              </div>
            </div>

            <div class="md-col-actions">
              <button type="button" class="btn-expand-toggle">{btn_label}</button>
              {jump_btn_top}
            </div>
          </div>

          <div class="rv-expand-body">
            {exec_digest_banner}
            {visuals_html}
            <div class="dual-findings-grid">
              <div>
                <div class="col-section-head"><i class="dot dot-emerald"></i>核心亮点摘要 <span>Top {min(2, len(report.strengths))} / {len(report.strengths)}</span></div>
                {strengths_digest}
              </div>
              <div>
                <div class="col-section-head"><i class="dot dot-amber"></i>核心短板摘要 <span>Top {min(2, len(report.weaknesses))} / {len(report.weaknesses)}</span></div>
                {weaknesses_digest}
              </div>
            </div>
            {footer_cta}
          </div>
        </article>
        """

    def _render_chapter1_draft_html(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        am: AssetManager,
    ) -> str:
        dp = fb.draft_profile
        dp_eval = report.draft_plan
        if not dp or not dp_eval:
            return ""

        def _team_strip(heroes_meta: List[Dict[str, object]], is_ally: bool) -> str:
            cards = []
            for hm in heroes_meta:
                hcn = str(hm.get("hero_cn", ""))
                hid = int(hm.get("hero_id", 0))
                is_me = bool(hm.get("is_me"))
                src = am.hero_portrait_href(hero_id=hid, hero_cn=hcn, rel_prefix="../assets")
                img_t = f'<img src="{_esc(src)}" alt="{_esc(hcn)}"/>' if src else ""
                me_cls = " draft-hero-me" if is_me else ""
                cards.append(
                    f'<div class="draft-hero-tile{me_cls}">'
                    f'<div class="dht-img">{img_t}</div>'
                    f'<span>{_esc(hcn)}</span>'
                    f'</div>'
                )
            side_lbl = "我方阵容" if is_ally else "敌方阵容"
            side_cls = "ally-side" if is_ally else "enemy-side"
            return f'<div class="draft-team-row {side_cls}"><div class="dtr-lbl">{side_lbl}</div><div class="dtr-tiles">{"".join(cards)}</div></div>'

        axis_rows = []
        for ax_key, ax_cn in AXIS_LABELS:
            ov = int(dp.our_scores.get(ax_key, 50))
            ev = int(dp.enemy_scores.get(ax_key, 50))
            o_win = ov >= ev
            axis_rows.append(
                f"""
                <div class="axis-cmp-row">
                  <span class="ax-val {'ax-strong' if o_win else ''}">{ov}</span>
                  <div class="ax-bar-left"><div class="ax-fill-our" style="width:{ov}%"></div></div>
                  <span class="ax-name">{ax_cn}</span>
                  <div class="ax-bar-right"><div class="ax-fill-enemy" style="width:{ev}%"></div></div>
                  <span class="ax-val {'ax-enemy-strong' if not o_win else ''}">{ev}</span>
                </div>
                """
            )

        win_cond_html = "".join(
            f'<div class="mandate-item"><span class="mi-num">0{i}</span><div>{_esc(wc)}</div></div>'
            for i, wc in enumerate(dp_eval.team_win_conditions, start=1)
        )
        pos4_mandate_html = "".join(
            f'<div class="mandate-item pos4-mi"><span class="mi-num">P{i}</span><div>{_esc(md)}</div></div>'
            for i, md in enumerate(dp_eval.pos4_match_mandates, start=1)
        )

        return f"""
        <section id="ch1-draft" class="surface-card chapter-section">
          <div class="ch-eyebrow">CHAPTER 01 · DRAFT &amp; WIN CONDITION</div>
          <h2 class="ch-heading">双方阵容优劣与我方制胜纲领</h2>

          <div class="draft-grid-2">
            <div class="draft-left-col">
              {_team_strip(dp.ally_heroes_meta, True)}
              {_team_strip(dp.enemy_heroes_meta, False)}
              <div class="axis-cmp-box">
                <div class="acb-head"><span>我方战力</span><span>六维阵容曲线对比</span><span>敌方战力</span></div>
                {''.join(axis_rows)}
              </div>
              <div class="timing-window-box">
                <div><span>我方黄金时间窗</span><strong>{_esc(dp.our_peak_window)}</strong></div>
                <div><span>敌方发力时间窗</span><strong>{_esc(dp.enemy_peak_window)}</strong></div>
              </div>
            </div>

            <div class="draft-right-col">
              <div class="sub-panel">
                <h4>我方阵容要赢的 3 条铁律</h4>
                <div class="mandate-list">{win_cond_html}</div>
              </div>
              <div class="sub-panel" style="margin-top:14px;">
                <h4>你（{fb.detected_role}号位 · {_esc(fb.hero_cn)}）的本局专属考纲</h4>
                <div class="mandate-list">{pos4_mandate_html}</div>
              </div>
            </div>
          </div>

          <div class="script-verdict-banner">
            <span class="sv-tag">本局阵容剧本兑现度</span>
            <div>{_esc(dp_eval.script_execution_verdict)}</div>
          </div>
        </section>
        """

    def _render_chapter2_timeline_html(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
    ) -> str:
        if not report.chapter_evaluations:
            return ""
        ch_by_idx = {ch.chapter_index: ch for ch in fb.timeline_chapters}
        nodes = []
        for cev in report.chapter_evaluations:
            pill_cls = _tier_pill_cls(cev.rating_tier)
            dot_cls = (
                "tl-dot-good" if cev.rating_tier == "EFFECTIVE"
                else ("tl-dot-bad" if cev.rating_tier == "DEVIATED" else "tl-dot-mid")
            )
            actions_pills = "".join(
                f'<div class="tl-action-item">{_esc(ka)}</div>' for ka in cev.key_actions[:8]
            ) or '<div class="muted-note">常规对线/移动过渡</div>'
            objs_html = (
                f'<div class="tl-objs">地图塔盾变化：{_esc(" · ".join(cev.objectives_summary))}</div>'
                if cev.objectives_summary
                else ""
            )

            ch_obj = ch_by_idx.get(cev.chapter_index)
            chapter_map_html = ""
            if ch_obj is not None and fb.data_tier != "L1_BASIC":
                chapter_map_html = (
                    f'<div class="tl-map-col">'
                    f'{render_chapter_minimap_svg(fb, ch_obj, map_image_href="../assets/dota_map_740.webp")}'
                    f'</div>'
                )

            body_cls = "tl-body-with-map" if chapter_map_html else "tl-body-nomap"

            nodes.append(
                f"""
                <div class="tl-node">
                  <div class="tl-rail"><span class="tl-dot {dot_cls}"></span></div>
                  <div class="tl-card">
                    <div class="tl-card-head">
                      <div class="tl-head-left">
                        <span class="tl-clock">{_esc(cev.time_range_str)}</span>
                        <h4>阶段 0{cev.chapter_index} · {_esc(cev.label)}</h4>
                        <span class="state-pill state-{cev.macro_state.lower()}">{cev.macro_state} ({_esc(cev.gold_delta_str)})</span>
                      </div>
                      <span class="{pill_cls}">{_esc(cev.rating_label)}</span>
                    </div>

                    <div class="{body_cls}">
                      {chapter_map_html}
                      <div class="tl-narrative-col">
                        <div class="tl-top-pair">
                          <div class="tl-box tl-should">
                            <div class="tl-box-lbl">🎯 本时段应该干什么（标准剧本）</div>
                            <p>{_esc(cev.should_do)}</p>
                          </div>
                          <div class="tl-box tl-critique">
                            <div class="tl-box-lbl">⚖️ 是否合理有用（教练评判）</div>
                            <p>{_esc(cev.coach_critique)}</p>
                          </div>
                        </div>
                        <div class="tl-box tl-actual">
                          <div class="tl-box-lbl">📍 你实际在干什么（.dem 轨迹与地图事件还原）</div>
                          <p class="tl-act-sum">{_esc(cev.actually_did_summary)}</p>
                          <div class="tl-action-grid">{actions_pills}</div>
                          {objs_html}
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
                """
            )

        return f"""
        <section id="ch2-timeline" class="surface-card chapter-section">
          <div class="ch-eyebrow">CHAPTER 02 · CHRONOLOGICAL TIMELINE &amp; PHASE MAPS</div>
          <h2 class="ch-heading">全时段「应做 vs 实做」时间轴与分阶段地图复盘</h2>
          <p class="ch-lead">按比赛实际进程切分为 {len(report.chapter_evaluations)} 个战术时段，每段配备专属战术沙盘（直观呈现该时段你的活动热区、击杀/助攻、阵亡、假真眼视野及开雾控符坐标），对照标准剧本逐段审计：</p>
          <div class="timeline-stepper">
            {''.join(nodes)}
          </div>
        </section>
        """

    def _render_chapter3_micro_html(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        am: AssetManager,
    ) -> str:
        if not fb.micro_windows or not report.micro_evaluations:
            return ""
        cards = []
        for idx, (mw, mev) in enumerate(zip(fb.micro_windows, report.micro_evaluations), start=1):
            cards.append(self._render_single_micro_card(fb, mw, mev, idx, am))

        return f"""
        <section id="ch3-micro" class="surface-card chapter-section">
          <div class="ch-eyebrow">CHAPTER 03 · 2D TACTICAL REPLAY &amp; SECOND-BY-SECOND MICROSCOPE</div>
          <h2 class="ch-heading">重点团战/对线 2D 动态视频复盘与逐秒操作显微镜</h2>
          <p class="ch-lead">每段关键交锋配备 4Hz `.dem` 驱动的 2D 局部变焦动态回放器（支持点击放大全屏剧院模式、滚轮缩放、技能激光连线、BKB/保命光环及点击右侧任意秒级日志跳帧定格）：</p>
          <div class="micro-stack">
            {''.join(cards)}
          </div>
        </section>
        """

    def _render_single_micro_card(
        self,
        fb: MatchFeatureBundle,
        mw: MicroSequenceWindow,
        mev: MicroCoachEvaluation,
        window_idx: int,
        am: AssetManager,
    ) -> str:
        w_tag = "对线交锋回放" if mw.window_type == "LANING_EXCHANGE" else "关键胜负团回放"
        w_tag_cls = "tier-tag" if mw.window_type == "LANING_EXCHANGE" else "neutral-pill"
        v_cls = _tier_pill_cls(mev.verdict_tier)
        player_id = f"{fb.match_id}-mw{window_idx}"
        has_player = bool(mw.replay_payload and mw.replay_payload.get("frames"))

        step_rows = []
        for st in mw.steps:
            row_cls = "ms-row"
            team = getattr(st, "actor_team", "self")
            if st.is_warning:
                row_cls += " ms-warn"
            elif st.actor_is_self:
                row_cls += " ms-self"
            elif team == "ally":
                row_cls += " ms-ally"
            elif team == "enemy":
                row_cls += " ms-enemy"
            if st.actor_is_self:
                badge_cls = "msb-self"
            elif st.is_warning:
                badge_cls = "msb-warn"
            elif team == "ally":
                badge_cls = "msb-ally"
            elif team == "enemy":
                badge_cls = "msb-enemy"
            else:
                badge_cls = "msb-other"
            me_flag = "1" if (st.actor_is_self or getattr(st, "involves_me", True)) else "0"
            vit_html = f'<span class="ms-vit">{_esc(st.vitals_note)}</span>' if st.vitals_note else ""
            actor_prefix = "你" if st.actor_is_self else st.actor_cn
            seek_attrs = (
                f' data-sec="{st.time_sec}" onclick="seekCombatPlayer(\'{player_id}\',{st.time_sec},event)" title="点击跳至 {fmt_clock(st.time_sec)} 画面"'
                if has_player
                else ""
            )
            step_rows.append(
                f'<div class="{row_cls}" data-me="{me_flag}"{seek_attrs}>'
                f'<span class="ms-time">{fmt_clock(st.time_sec)}</span>'
                f'<span class="ms-badge {badge_cls}">{_esc(st.badge)}</span>'
                f'<div class="ms-desc"><b>{_esc(actor_prefix)}</b> {_esc(st.description_cn)} {vit_html}</div>'
                f'</div>'
            )

        kite_txt = (
            f"后撤拉开 ({mw.kite_delta_units:+d}码)" if mw.kited_after_first_rotation is True
            else (f"未拉开 ({mw.kite_delta_units or 0:+d}码)" if mw.kited_after_first_rotation is False else "常规")
        )
        kite_cls = "good" if mw.kited_after_first_rotation is True else ("bad" if mw.kited_after_first_rotation is False else "")
        unused_txt = "、".join(mw.unused_available_saves_cn) if mw.unused_available_saves_cn else "无遗漏"
        unused_cls = "bad" if mw.unused_available_saves_cn else "good"

        hl_html = "".join(f'<div class="mc-bullet"><i class="dot dot-emerald"></i><div>{_esc(h)}</div></div>' for h in mev.operation_highlights) or '<div class="muted-note">无显著正向高光</div>'
        fl_html = "".join(f'<div class="mc-bullet"><i class="dot dot-amber"></i><div>{_esc(f)}</div></div>' for f in mev.operation_flaws_and_fixes) or '<div class="mc-bullet"><i class="dot dot-emerald"></i><div>本波操作干净利落，无明显微操失误！</div></div>'

        exchange_html = ""
        if mw.ally_key_actions_summary or mw.enemy_key_actions_summary:
            ally_chips = "".join(f'<span class="ex-chip ex-ally">{_esc(a)}</span>' for a in mw.ally_key_actions_summary) or '<span class="ex-none">无关键大招/道具</span>'
            enemy_chips = "".join(f'<span class="ex-chip ex-enemy">{_esc(e)}</span>' for e in mw.enemy_key_actions_summary) or '<span class="ex-none">无关键大招/道具</span>'
            exchange_html = f"""
          <div class="mc-exchange-bar">
            <div class="ex-side"><span class="ex-lbl ex-lbl-ally">友军交出</span>{ally_chips}</div>
            <div class="ex-side"><span class="ex-lbl ex-lbl-enemy">敌方交出</span>{enemy_chips}</div>
          </div>
            """

        kpi_strip_html = f"""
              <div class="mc-kpi-strip">
                <div><span>放技能</span><strong>{len(mw.my_spells_cast_cn)} 次</strong></div>
                <div><span>按物品</span><strong>{len(mw.my_items_used_cn)} 次</strong></div>
                <div><span>输出/承伤</span><strong>{mw.damage_dealt} / {mw.damage_taken}</strong></div>
                <div><span>首轮后拉扯</span><strong class="{kite_cls}">{kite_txt}</strong></div>
                <div style="grid-column:span 2;"><span>未按出的保命/魔杖</span><strong class="{unused_cls}">{_esc(unused_txt)}</strong></div>
              </div>
        """

        if has_player:
            player_html = render_combat_replay_widget(
                mw,
                player_id=player_id,
                am=am,
                map_image_href="../assets/dota_map_740.webp",
                rel_assets_prefix="../assets",
            )
            split_inner = f"""
            <div class="mc-player-col">
              {player_html}
              <div style="margin-top:11px;">{kpi_strip_html}</div>
            </div>
            <div class="mc-coach-col">
              <div class="mc-feed-col" style="margin-bottom:11px;">
                <div class="mf-head">
                  <div class="mc-subhead" style="margin:0;">全员逐秒关键序列（{len(mw.steps)} 条 · 点击跳帧）</div>
                  <div class="mf-filter">
                    <button type="button" class="mf-filter-btn active" onclick="filterMicroFeed(this,'all')">全部</button>
                    <button type="button" class="mf-filter-btn" onclick="filterMicroFeed(this,'me')">与我相关</button>
                  </div>
                </div>
                <div class="ms-feed" style="max-height:295px;">{''.join(step_rows)}</div>
              </div>
              <div class="mc-critique-box">
                <h5>本波操作亮点</h5>
                {hl_html}
              </div>
              <div class="mc-critique-box" style="margin-top:10px;">
                <h5>微操败笔与正确操作推演</h5>
                {fl_html}
              </div>
            </div>
            """
            split_cls = "mc-split mc-with-player"
        else:
            split_inner = f"""
            <div class="mc-feed-col">
              <div class="mc-subhead">逐秒操作与交互序列（共 {len(mw.steps)} 帧关键事件）</div>
              <div class="ms-feed">{''.join(step_rows)}</div>
            </div>
            <div class="mc-coach-col">
              {kpi_strip_html}
              <div class="mc-critique-box">
                <h5>本波操作亮点</h5>
                {hl_html}
              </div>
              <div class="mc-critique-box" style="margin-top:10px;">
                <h5>微操败笔与正确操作推演</h5>
                {fl_html}
              </div>
            </div>
            """
            split_cls = "mc-split"

        return f"""
        <div class="micro-card">
          <div class="mc-header">
            <div class="mc-title-wrap">
              <span class="{w_tag_cls}">{w_tag}</span>
              <h4>{_esc(mev.title)}</h4>
              <span class="mc-outcome">{_esc(mev.outcome_label)}</span>
            </div>
            <span class="{v_cls}">{_esc(mev.verdict_badge)}</span>
          </div>

          <div class="mc-pos-bar">
            <span class="pos-lbl">开战前站位审计</span>
            <div>{_esc(mev.positioning_audit)}</div>
          </div>
          {exchange_html}

          <div class="{split_cls}">
            {split_inner}
          </div>
        </div>
        """

    def _render_chapter4_closing_html(self, report: MatchStrategyReport) -> str:
        cs = report.closing_summary
        if not cs:
            return ""
        g_cls = _grade_cls(cs.overall_grade)
        keeps = "".join(f'<li>{_esc(k)}</li>' for k in cs.top_2_keep_highlights)
        mandates = "".join(f'<li>{_esc(m)}</li>' for m in cs.top_2_next_game_mandates)

        return f"""
        <section id="ch4-summary" class="surface-card chapter-section closing-panel">
          <div class="ch-eyebrow">CHAPTER 04 · EXECUTIVE SUMMARY</div>
          <h2 class="ch-heading">本局终极复盘总结与下把指令</h2>

          <div class="closing-top-banner">
            <div class="{g_cls}">
              <span>综合评级</span>
              <strong>{_esc(cs.overall_grade)}</strong>
              <small>{cs.grade_score} / 100</small>
            </div>
            <div class="closing-verdict-body">
              <div class="cv-main">{_esc(cs.one_line_verdict)}</div>
              <div class="cv-dev"><b>全场「剧本 vs 实况」最大转折/偏差点：</b>{_esc(cs.biggest_script_deviation)}</div>
            </div>
          </div>

          <div class="dual-findings-grid" style="margin-top:16px;">
            <div class="closing-list-box keep-box">
              <h4>本局必须固化的 Top 2 正向肌肉记忆</h4>
              <ul>{keeps}</ul>
            </div>
            <div class="closing-list-box mandate-box">
              <h4>带入下一把的 Top 2 刚性执行指令</h4>
              <ul>{mandates}</ul>
            </div>
          </div>
        </section>
        """

    def assemble_standalone_html_page(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        archetype_tag: str = "单局深度战术复盘",
        asset_mgr: Optional[AssetManager] = None,
    ) -> str:
        """Render the complete Four-Chapter Narrative Match Dossier HTML (`reports/matches/match_<id>.html`)."""
        ok, errs = self.verifier.verify_report(fb, report)
        if not ok:
            raise ValueError(f"Match {fb.match_id} 防幻觉事实校验未通过: {errs}")

        am = asset_mgr or AssetManager(allow_download=False)
        badge_cls = "res-pill pill-win" if fb.win else "res-pill pill-loss"
        badge_txt = "胜利" if fb.win else "失利"
        dur_min = round(fb.duration_sec / 60.0, 1)
        tier_desc = TIER_BADGE_CN.get(fb.data_tier, fb.data_tier)
        league_txt = f" · {fb.league_name}" if fb.league_name else ""
        grade_str = report.closing_summary.overall_grade if report.closing_summary else "B+"

        hero_img = am.hero_portrait_href(hero_id=fb.hero_id, hero_cn=fb.hero_cn, rel_prefix="../assets")
        hero_portrait_html = (
            f'<img src="{_esc(hero_img)}" alt="{_esc(fb.hero_cn)}" class="sp-hero-img"/>'
            if hero_img
            else ""
        )
        lineup_html = self._render_lineup_mini_avatars(fb, am, rel_prefix="../assets")

        ch1_html = self._render_chapter1_draft_html(fb, report, am)
        ch2_html = self._render_chapter2_timeline_html(fb, report)
        ch3_html = self._render_chapter3_micro_html(fb, report, am)
        ch4_html = self._render_chapter4_closing_html(report)

        visual_bento_html = ""
        appendix_tables_html = ""
        if fb.data_tier != "L1_BASIC":
            minimap_svg = render_tactical_minimap_svg(fb, map_image_href="../assets/dota_map_740.webp")
            macro_svg = render_gold_macro_curve_svg(fb)
            visual_bento_html = f"""
            <div class="bento-visual-grid sp-visual-grid">
              <div class="bento-panel map-bento">
                {minimap_svg}
              </div>
              <div class="bento-right-stack">
                <div class="bento-panel">
                  {macro_svg}
                </div>
                {self._render_visual_item_and_counters_box(fb, am, rel_prefix="../assets")}
              </div>
            </div>
            """

            tf_rows = "".join(
                f"<tr><td><b>#{tf.index}</b></td><td>{fmt_clock(tf.start_sec)}–{fmt_clock(tf.end_sec)}</td>"
                f"<td><span class='state-pill state-{tf.macro_state.lower()}'>{tf.macro_state}</span> <small>{tf.our_gold_adv_before:+d}</small></td>"
                f"<td><b>{tf.our_participants}v{tf.enemy_participants}</b></td>"
                f"<td class='{'bad' if tf.player_died_first_on_team else ('good' if not tf.player_died else '')}'>"
                f"{'己方首死' if tf.player_died_first_on_team else ('阵亡' if tf.player_died else '存活')}</td>"
                f"<td>技能 {sum(tf.player_spells_cast.values())} 次 · {_esc('、'.join(f'{get_item_cn(k)}×{v}' for k, v in list(tf.player_items_used.items())[:3]) or '无主动装')} · 伤害 {tf.player_damage}</td>"
                f"<td class='{'good' if tf.won_fight else 'bad'}'>{tf.our_deaths}:{tf.enemy_deaths} ({tf.our_gold_swing:+d})</td>"
                f"<td>{_esc('、'.join(tf.objectives_converted_65s) or '—')}</td></tr>"
                for tf in fb.teamfights
            )

            death_rows = "".join(
                f"<tr><td><b>{fmt_clock(d.time_sec)}</b></td><td>{_esc(d.killer_cn)}</td>"
                f"<td><span class='state-pill state-{d.macro_state.lower()}'>{d.macro_state}</span>{' <small>暗图</small>' if d.all_t1_fallen else ''}</td>"
                f"<td>{'团战己方首死' if d.first_allied_death_in_fight else ('大团战阵亡' if d.in_teamfight else '团战外单抓')}</td>"
                f"<td class='{'bad' if d.warding_within_20s_before else ''}'>{'是 (≤20s刚插眼)' if d.warding_within_20s_before else '否'}</td>"
                f"<td class='{'bad' if d.unused_owned_save_items_cn else ''}'>{_esc('、'.join(d.unused_owned_save_items_cn) or '—')}</td>"
                f"<td class='{'bad' if d.isolated_no_ally_1800 is True else ''}'>{'1800码孤立' if d.isolated_no_ally_1800 is True else ('有友军' if d.isolated_no_ally_1800 is False else '—')}</td>"
                f"<td class='{'good' if d.traded_within_12s else 'bad'}'>{'有交换' if d.traded_within_12s else '白给'}</td></tr>"
                for d in fb.deaths_list
            )

            obs_wards = [w for w in fb.wards if w.ward_type == "observer"]
            obs_rows = "".join(
                f"<tr><td><b>{fmt_clock(w.placed_sec)}</b></td><td>{_esc(w.zone_cn)}</td>"
                f"<td>{'固定高台眼' if w.is_cliff_pillar else '非标草丛/路灯'}</td>"
                f"<td><span class='state-pill state-{w.macro_state.lower()}'>{w.macro_state}</span>{' <small>暗图</small>' if w.all_t1_fallen else ''}</td>"
                f"<td>{'借雾落眼' if w.placed_near_smoke else '—'}</td>"
                f"<td><b>{w.lifespan_sec if w.lifespan_sec is not None else '-'}s</b> / 360s</td>"
                f"<td class='{'bad' if w.was_dewarded_early else 'good'}'>{'被 ' + _esc(w.destroyed_by_cn) + ' 早反' if w.was_dewarded_early else '高存活/自然到期'}</td></tr>"
                for w in obs_wards
            )

            all_strengths_html = self._render_findings_list_html(report.strengths, is_strength=True, max_items=None)
            all_weaknesses_html = self._render_findings_list_html(report.weaknesses, is_strength=False, max_items=None)

            appendix_tables_html = f"""
            <section id="ch5-appendix" class="surface-card chapter-section">
              <div class="section-head-flex">
                <div>
                  <div class="ch-eyebrow">APPENDIX · RAW AUDIT ARCHIVE</div>
                  <h2 class="ch-heading" style="margin-bottom:2px;">附录：全量专项优缺点与逐波统计全表</h2>
                </div>
                <div class="seg-control">
                  <button type="button" class="seg-btn active" onclick="switchAuditTab('findings', this)">专项优缺点 ({len(report.strengths)}+{len(report.weaknesses)})</button>
                  <button type="button" class="seg-btn" onclick="switchAuditTab('tf', this)">大团战总表 ({len(fb.teamfights)})</button>
                  <button type="button" class="seg-btn" onclick="switchAuditTab('deaths', this)">阵亡五维表 ({len(fb.deaths_list)})</button>
                  <button type="button" class="seg-btn" onclick="switchAuditTab('wards', this)">假眼寿命表 ({len(obs_wards)})</button>
                  <button type="button" class="seg-btn" onclick="switchAuditTab('all', this)">全部展开</button>
                </div>
              </div>

              <div id="audit-findings" class="audit-pane">
                <div class="dual-findings-grid" style="margin-top:14px;">
                  <div>
                    <div class="col-section-head"><i class="dot dot-emerald"></i>全量高光保持项（{len(report.strengths)}）</div>
                    {all_strengths_html}
                  </div>
                  <div>
                    <div class="col-section-head"><i class="dot dot-amber"></i>全量因果改进项（{len(report.weaknesses)}）</div>
                    {all_weaknesses_html}
                  </div>
                </div>
              </div>

              <div id="audit-tf" class="audit-pane" style="display:none;">
                <h4 class="table-sec-title">逐波大团战完整过程审计（共 {len(fb.teamfights)} 波）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>波次</th><th>时间窗</th><th>开团局势</th><th>人数比</th><th>你的存活</th><th>技能 / 物品 / 输出</th><th>交换结果</th><th>战后65s拿塔控盾</th></tr></thead>
                    <tbody>{tf_rows}</tbody>
                  </table>
                </div>
              </div>

              <div id="audit-deaths" class="audit-pane" style="display:none;">
                <h4 class="table-sec-title">每次阵亡五维环境审计（共 {len(fb.deaths_list)} 次）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>时间</th><th>击杀者</th><th>局势</th><th>场景归类</th><th>死前20s做眼</th><th>未按出保命装</th><th>.dem友军距离</th><th>±12s换命</th></tr></thead>
                    <tbody>{death_rows}</tbody>
                  </table>
                </div>
              </div>

              <div id="audit-wards" class="audit-pane" style="display:none;">
                <h4 class="table-sec-title">假眼全生命周期追踪（假眼 {len(obs_wards)} 颗 · 真眼 {fb.sen_placed or 0} 颗 · 反眼 {fb.obs_killed or 0} 颗）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>插眼时间</th><th>地图区域</th><th>点位类型</th><th>局势</th><th>开雾掩护</th><th>存活时长</th><th>结局</th></tr></thead>
                    <tbody>{obs_rows}</tbody>
                  </table>
                </div>
              </div>
            </section>
            """

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Match {fb.match_id} 四章深度战术复盘 — {_esc(fb.hero_cn)}</title>
<style>
  {SHARED_V2_REVIEW_CSS}
  {STANDALONE_V3_NARRATIVE_CSS}
  {COMBAT_PLAYER_CSS}
</style>
</head>
<body>
<div class="wrap">
  <nav class="sp-sticky-nav">
    <a href="../latest_dashboard.html" class="back-btn">← 返回总仪表盘</a>
    <div class="chapter-anchors">
      <a href="#ch1-draft">01 阵容与赢法</a>
      <a href="#ch2-timeline">02 全程时间轴</a>
      <a href="#ch3-micro">03 逐秒操作显微镜</a>
      <a href="#ch4-summary">04 终局总结</a>
      <a href="#ch5-appendix">05 附录全表</a>
    </div>
  </nav>

  <header class="sp-header-card">
    <div class="sp-header-top">
      <div class="sp-hero-box">
        {hero_portrait_html}
        <div>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px;">
            <h1 style="margin:0;font-size:22px;color:#0f172a;letter-spacing:-0.02em;">{_esc(fb.hero_cn)} · {fb.detected_role}号位</h1>
            <span class="{badge_cls}">{badge_txt}</span>
            <span class="tier-tag">综合评级 {_esc(grade_str)}</span>
            <span class="neutral-pill">{_esc(archetype_tag)}</span>
          </div>
          <div style="font-size:12.5px;color:#64748b;">
            Match #{fb.match_id} · {_esc(fb.match_date)} · {dur_min} 分钟 · {_esc(fb.queue_label)}{_esc(league_txt)} · {_esc(tier_desc)}
          </div>
        </div>
      </div>
      <div style="display:flex;flex-direction:column;align-items:flex-end;gap:6px;">
        <div class="kda-numbers" style="font-size:20px;">
          <span>{fb.kills}</span><i>/</i><span>{fb.deaths}</span><i>/</i><span>{fb.assists}</span>
          <small>{fb.kda_ratio} KDA · 参战 {fb.kill_participation*100:.1f}%</small>
        </div>
        {lineup_html}
      </div>
    </div>
    <div style="padding-top:14px;">
      {_render_phase_mini_bars(report.phase_scores)}
    </div>
  </header>

  {ch1_html}
  {visual_bento_html}
  {ch2_html}
  {ch3_html}
  {ch4_html}
  {appendix_tables_html}
</div>
<script>
{SHARED_MAP_JS}
{COMBAT_PLAYER_JS}
function switchAuditTab(mode, btn) {{
  btn.parentElement.querySelectorAll('.seg-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  const panes = {{
    findings: document.getElementById('audit-findings'),
    tf: document.getElementById('audit-tf'),
    deaths: document.getElementById('audit-deaths'),
    wards: document.getElementById('audit-wards')
  }};
  Object.keys(panes).forEach(k => {{
    if (panes[k]) panes[k].style.display = (mode === 'all' || mode === k) ? 'block' : 'none';
  }});
}}
</script>
</body></html>"""

    def save_standalone_match_files(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        out_dir: Path | str = "reports/matches",
        archetype_tag: str = "单局深度战术复盘",
        asset_mgr: Optional[AssetManager] = None,
    ) -> Dict[str, str]:
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        ensure_minimap_asset(od.parent)
        am = asset_mgr or AssetManager(reports_root=od.parent, allow_download=True)
        am.prewarm_batch(hero_ids=[fb.hero_id], hero_cns=fb.ally_lineup_cn + fb.enemy_lineup_cn)

        md_txt = self.assemble_markdown(fb, report, archetype_tag=archetype_tag)
        standalone_html = self.assemble_standalone_html_page(fb, report, archetype_tag=archetype_tag, asset_mgr=am)

        md_path = od / f"match_{fb.match_id}.md"
        html_path = od / f"match_{fb.match_id}.html"
        md_path.write_text(md_txt, encoding="utf-8")
        html_path.write_text(standalone_html, encoding="utf-8")
        return {"md": str(md_path), "html": str(html_path)}


SHARED_MAP_JS = """
function filterMapLayer(matchId, layer, btn) {
  const widget = document.querySelector('.minimap-widget[data-map-id="' + matchId + '"]');
  if (!widget) return;
  widget.querySelectorAll('.lp-btn:not(.lp-zoom-btn)').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  widget.querySelectorAll('.mlayer').forEach(g => {
    if (layer === 'all') {
      g.style.display = '';
    } else {
      g.style.display = g.classList.contains('mlayer-' + layer) ? '' : 'none';
    }
  });
}

(function() {
  let mlbZoom = 1.0, mlbPanX = 0, mlbPanY = 0;
  let mlbDragging = false, mlbLastX = 0, mlbLastY = 0;

  function applyMlbTransform() {
    const inner = document.getElementById('mlb-svg-inner');
    const readout = document.getElementById('mlb-zoom-readout');
    if (inner) {
      inner.style.transform = 'translate(' + mlbPanX.toFixed(1) + 'px,' + mlbPanY.toFixed(1) + 'px) scale(' + mlbZoom.toFixed(2) + ')';
    }
    if (readout) {
      readout.textContent = Math.round(mlbZoom * 100) + '%';
    }
  }

  function ensureMapLightbox() {
    let lb = document.getElementById('universal-map-lightbox');
    if (lb) return lb;
    lb = document.createElement('div');
    lb.id = 'universal-map-lightbox';
    lb.className = 'map-lb-backdrop';
    lb.innerHTML = `
      <div class="map-lb-dialog" onclick="event.stopPropagation()">
        <div class="map-lb-header">
          <strong class="map-lb-title" id="mlb-title">战术地形沙盘 · 高清放大检视</strong>
          <div class="layer-pills" id="mlb-layer-pills"></div>
          <div class="map-lb-zoom-bar">
            <button type="button" class="mlb-zbtn" id="mlb-zout" title="缩小">➖</button>
            <span id="mlb-zoom-readout">100%</span>
            <button type="button" class="mlb-zbtn" id="mlb-zin" title="放大">➕</button>
            <button type="button" class="mlb-zbtn" id="mlb-zreset" title="重置缩放位置">重置</button>
            <button type="button" class="mlb-close-btn" onclick="closeMapLightbox()">✕ 关闭 (ESC)</button>
          </div>
        </div>
        <div class="map-lb-viewport" id="mlb-viewport">
          <div class="map-lb-svg-inner" id="mlb-svg-inner"></div>
        </div>
        <div class="map-lb-tip-bar" id="mlb-tip-bar">💡 滚轮自由缩放（最高 450%）· 按住拖拽平移地图 · 鼠标悬停任意图标查看秒级事件详情</div>
        <div class="minimap-legend-html" id="mlb-legend"></div>
      </div>
    `;
    lb.addEventListener('click', () => window.closeMapLightbox());
    document.body.appendChild(lb);

    const vp = document.getElementById('mlb-viewport');
    vp.addEventListener('wheel', (e) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.22 : (1 / 1.22);
      mlbZoom = Math.max(1.0, Math.min(4.5, mlbZoom * factor));
      if (mlbZoom <= 1.02) { mlbPanX = 0; mlbPanY = 0; }
      applyMlbTransform();
    }, { passive: false });

    vp.addEventListener('mousedown', (e) => {
      mlbDragging = true;
      mlbLastX = e.clientX;
      mlbLastY = e.clientY;
    });
    window.addEventListener('mousemove', (e) => {
      if (!mlbDragging) return;
      mlbPanX += (e.clientX - mlbLastX);
      mlbPanY += (e.clientY - mlbLastY);
      mlbLastX = e.clientX;
      mlbLastY = e.clientY;
      applyMlbTransform();
    });
    window.addEventListener('mouseup', () => { mlbDragging = false; });

    document.getElementById('mlb-zin').onclick = () => { mlbZoom = Math.min(4.5, mlbZoom * 1.32); applyMlbTransform(); };
    document.getElementById('mlb-zout').onclick = () => {
      mlbZoom = Math.max(1.0, mlbZoom / 1.32);
      if (mlbZoom <= 1.02) { mlbPanX = 0; mlbPanY = 0; }
      applyMlbTransform();
    };
    document.getElementById('mlb-zreset').onclick = () => { mlbZoom = 1.0; mlbPanX = 0; mlbPanY = 0; applyMlbTransform(); };

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && lb.classList.contains('open')) {
        window.closeMapLightbox();
      }
    });
    return lb;
  }

  window.openMapLightbox = function(mapId, ev) {
    if (ev) ev.stopPropagation();
    const widget = document.querySelector('.minimap-widget[data-map-id="' + mapId + '"]');
    if (!widget) return;
    const svgOrig = widget.querySelector('svg.minimap-svg');
    if (!svgOrig) return;

    const lb = ensureMapLightbox();
    mlbZoom = 1.0;
    mlbPanX = 0;
    mlbPanY = 0;
    applyMlbTransform();

    const cap = widget.querySelector('.minimap-caption');
    document.getElementById('mlb-title').textContent = (cap ? cap.textContent : '7.42 战术地形沙盘') + ' · 高清放大检视';

    // Clone SVG and rewrite internal defs IDs to prevent duplicate ID conflicts with inline SVG
    const svgClone = svgOrig.cloneNode(true);
    let rawHtml = svgClone.innerHTML;
    rawHtml = rawHtml.replace(/id="([^"]+)"/g, 'id="$1-mlb"');
    rawHtml = rawHtml.replace(/url\\(#([^)]+)\\)/g, 'url(#$1-mlb)');
    svgClone.innerHTML = rawHtml;
    svgClone.querySelectorAll('.mlayer').forEach(g => { g.style.display = ''; });

    const stage = document.getElementById('mlb-svg-inner');
    stage.innerHTML = '';
    stage.appendChild(svgClone);

    // Clone interactive layer filter buttons into modal header
    const pillsBox = document.getElementById('mlb-layer-pills');
    pillsBox.innerHTML = '';
    widget.querySelectorAll('.lp-btn:not(.lp-zoom-btn)').forEach((b, idx) => {
      const mAttr = b.getAttribute('onclick') || '';
      const matchLayer = mAttr.match(/filterMapLayer\\([^,]+,\\s*'([^']+)'/);
      const layerName = matchLayer ? matchLayer[1] : 'all';
      const nb = document.createElement('button');
      nb.type = 'button';
      nb.className = 'lp-btn' + (idx === 0 ? ' active' : '');
      nb.textContent = b.textContent;
      nb.onclick = () => {
        pillsBox.querySelectorAll('.lp-btn').forEach(x => x.classList.remove('active'));
        nb.classList.add('active');
        svgClone.querySelectorAll('.mlayer').forEach(g => {
          g.style.display = (layerName === 'all' || g.classList.contains('mlayer-' + layerName)) ? '' : 'none';
        });
      };
      pillsBox.appendChild(nb);
    });

    // Wire hover tooltip banner for every pin with data-tip or <title>
    const tipBar = document.getElementById('mlb-tip-bar');
    const defaultTip = '💡 滚轮自由缩放（最高 450%）· 按住拖拽平移地图 · 鼠标悬停任意图标查看秒级事件详情';
    tipBar.textContent = defaultTip;
    tipBar.classList.remove('is-active');

    svgClone.querySelectorAll('[data-tip], g, circle, rect').forEach(el => {
      let tipTxt = el.getAttribute('data-tip');
      if (!tipTxt) {
        const directTitle = Array.from(el.children || []).find(c => c.tagName && c.tagName.toLowerCase() === 'title');
        if (directTitle) tipTxt = directTitle.textContent;
      }
      if (tipTxt) {
        el.style.cursor = 'pointer';
        el.addEventListener('mouseenter', () => {
          tipBar.textContent = '📍 ' + tipTxt;
          tipBar.classList.add('is-active');
        });
        el.addEventListener('mouseleave', () => {
          tipBar.textContent = defaultTip;
          tipBar.classList.remove('is-active');
        });
      }
    });

    const legOrig = widget.querySelector('.minimap-legend-html');
    document.getElementById('mlb-legend').innerHTML = legOrig ? legOrig.innerHTML : '';

    lb.classList.add('open');
  };

  window.closeMapLightbox = function() {
    const lb = document.getElementById('universal-map-lightbox');
    if (lb) lb.classList.remove('open');
  };

  document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('.minimap-widget').forEach(function(widget) {
      const tipBox = widget.querySelector('.ch-map-live-tip');
      if (!tipBox) return;
      const defaultTxt = tipBox.textContent;
      widget.querySelectorAll('[data-tip]').forEach(function(pin) {
        pin.style.cursor = 'pointer';
        pin.addEventListener('mouseenter', function() {
          tipBox.textContent = '📍 ' + pin.getAttribute('data-tip');
          tipBox.classList.add('is-active');
        });
        pin.addEventListener('mouseleave', function() {
          tipBox.textContent = defaultTxt;
          tipBox.classList.remove('is-active');
        });
      });
    });
  });
})();
"""


STANDALONE_V3_NARRATIVE_CSS = """
  html { scroll-behavior:smooth; }
  .sp-sticky-nav {
    position:sticky; top:12px; z-index:40;
    background:rgba(255,255,255,0.92); backdrop-filter:blur(10px);
    border:1px solid #e5e9f0; border-radius:14px;
    padding:9px 14px; margin-bottom:16px;
    display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;
    box-shadow:0 4px 16px -6px rgba(15,23,42,0.08);
  }
  .back-btn { display:inline-flex; align-items:center; gap:6px; color:#0f172a; font-size:13px; font-weight:700; padding:5px 10px; border-radius:8px; }
  .back-btn:hover { background:#f1f5f9; color:#4f46e5; }
  .chapter-anchors { display:flex; gap:4px; flex-wrap:wrap; }
  .chapter-anchors a { font-size:12.5px; font-weight:600; color:#475569; padding:6px 11px; border-radius:8px; transition:all 0.14s; }
  .chapter-anchors a:hover { background:#eef2ff; color:#4f46e5; }

  .sp-header-card { background:#ffffff; border:1px solid #e5e9f0; border-radius:18px; padding:22px 26px; margin-bottom:18px; box-shadow:0 1px 2px rgba(15,23,42,0.03), 0 12px 32px -12px rgba(15,23,42,0.06); }
  .sp-header-top { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:18px; padding-bottom:16px; border-bottom:1px solid #f1f5f9; }
  .sp-hero-box { display:flex; align-items:center; gap:16px; }
  .sp-hero-img { width:96px; height:54px; object-fit:cover; border-radius:12px; box-shadow:0 4px 12px rgba(15,23,42,0.12); }
  .sp-visual-grid { margin-bottom:18px; }

  .chapter-section { scroll-margin-top:76px; }
  .ch-eyebrow { font-size:11px; font-weight:800; letter-spacing:0.08em; color:#6366f1; margin-bottom:4px; }
  .ch-heading { margin:0 0 14px; font-size:19px; font-weight:800; color:#0f172a; letter-spacing:-0.015em; }
  .ch-lead { margin:-6px 0 18px; font-size:13px; color:#64748b; }

  /* Verdict Pills */
  .verdict-pill { display:inline-flex; align-items:center; padding:3px 10px; border-radius:99px; font-size:11.5px; font-weight:700; flex-shrink:0; }
  .vp-good { background:#ecfdf5; color:#059669; border:1px solid #a7f3d0; }
  .vp-mid { background:#fffbeb; color:#d97706; border:1px solid #fde68a; }
  .vp-bad { background:#fff1f2; color:#e11d48; border:1px solid #fecdd3; }

  /* Chapter 1: Draft Grid */
  .draft-grid-2 { display:grid; grid-template-columns:1.02fr 1.15fr; gap:20px; align-items:start; }
  .draft-team-row { display:flex; align-items:center; gap:12px; margin-bottom:10px; background:#f8fafc; border:1px solid #eef2f6; padding:10px 12px; border-radius:12px; }
  .dtr-lbl { font-size:11.5px; font-weight:700; width:56px; flex-shrink:0; color:#475569; }
  .ally-side .dtr-lbl { color:#059669; }
  .enemy-side .dtr-lbl { color:#e11d48; }
  .dtr-tiles { display:grid; grid-template-columns:repeat(5, 1fr); gap:8px; flex:1; }
  .draft-hero-tile { display:flex; flex-direction:column; align-items:center; gap:3px; text-align:center; }
  .dht-img { width:100%; max-width:66px; aspect-ratio:16/9; border-radius:7px; overflow:hidden; background:#1e293b; border:1px solid rgba(15,23,42,0.1); }
  .draft-hero-me .dht-img { border:2px solid #4f46e5; box-shadow:0 0 0 2px rgba(79,70,229,0.18); }
  .dht-img img { width:100%; height:100%; object-fit:cover; display:block; }
  .draft-hero-tile span { font-size:11px; color:#334155; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:70px; }

  .axis-cmp-box { background:#f8fafc; border:1px solid #eef2f6; border-radius:12px; padding:12px 14px; margin-top:12px; }
  .acb-head { display:flex; justify-content:space-between; font-size:11px; font-weight:700; color:#64748b; margin-bottom:8px; }
  .axis-cmp-row { display:grid; grid-template-columns:28px 1fr 74px 1fr 28px; align-items:center; gap:8px; padding:4px 0; font-size:12px; }
  .ax-name { text-align:center; font-size:11.5px; color:#475569; font-weight:600; }
  .ax-val { font-size:12px; font-weight:700; color:#94a3b8; text-align:center; }
  .ax-strong { color:#059669; }
  .ax-enemy-strong { color:#e11d48; }
  .ax-bar-left, .ax-bar-right { height:6px; background:#e2e8f0; border-radius:99px; overflow:hidden; display:flex; }
  .ax-bar-left { justify-content:flex-end; }
  .ax-fill-our { height:100%; background:#10b981; border-radius:99px; }
  .ax-fill-enemy { height:100%; background:#f43f5e; border-radius:99px; }

  .timing-window-box { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:12px; }
  .timing-window-box > div { background:#f8fafc; border:1px solid #eef2f6; border-radius:11px; padding:10px 12px; }
  .timing-window-box span { display:block; font-size:11px; font-weight:700; color:#64748b; margin-bottom:3px; }
  .timing-window-box strong { font-size:12.3px; color:#0f172a; line-height:1.45; display:block; }

  .sub-panel { background:#f8fafc; border:1px solid #e5e9f0; border-radius:14px; padding:15px 17px; }
  .sub-panel h4 { margin:0 0 11px; font-size:14.5px; color:#0f172a; }
  .mandate-list { display:flex; flex-direction:column; gap:9px; }
  .mandate-item { display:grid; grid-template-columns:28px 1fr; gap:10px; align-items:start; font-size:12.8px; color:#334155; background:#ffffff; border:1px solid #eef2f6; border-radius:10px; padding:10px 12px; }
  .mi-num { width:24px; height:24px; border-radius:7px; background:#eef2ff; color:#4f46e5; font-size:11px; font-weight:800; display:flex; align-items:center; justify-content:center; margin-top:1px; }
  .pos4-mi .mi-num { background:#ecfdf5; color:#059669; }

  .script-verdict-banner { margin-top:16px; padding:12px 16px; background:#f8fafc; border-left:4px solid #4f46e5; border-radius:0 12px 12px 0; display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; font-size:13px; color:#0f172a; }
  .sv-tag { font-size:11.5px; font-weight:800; color:#4f46e5; background:#eef2ff; padding:2px 9px; border-radius:6px; flex-shrink:0; }

  /* Chapter 2: Vertical Chronological Timeline */
  .timeline-stepper { display:flex; flex-direction:column; gap:14px; }
  .tl-node { display:grid; grid-template-columns:24px 1fr; gap:12px; position:relative; }
  .tl-rail { display:flex; flex-direction:column; align-items:center; position:relative; }
  .tl-rail::after { content:""; position:absolute; top:22px; bottom:-18px; width:2px; background:#e2e8f0; }
  .tl-node:last-child .tl-rail::after { display:none; }
  .tl-dot { width:13px; height:13px; border-radius:50%; margin-top:16px; border:3px solid #ffffff; box-shadow:0 0 0 2px #cbd5e1; z-index:2; }
  .tl-dot-good { background:#10b981; box-shadow:0 0 0 2px #a7f3d0; }
  .tl-dot-mid { background:#f59e0b; box-shadow:0 0 0 2px #fde68a; }
  .tl-dot-bad { background:#f43f5e; box-shadow:0 0 0 2px #fecdd3; }

  .tl-card { background:#ffffff; border:1px solid #e5e9f0; border-radius:14px; padding:15px 18px; }
  .tl-card-head { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; padding-bottom:11px; border-bottom:1px solid #f1f5f9; margin-bottom:12px; }
  .tl-head-left { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
  .tl-clock { font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:12.5px; font-weight:700; background:#0f172a; color:#f8fafc; padding:2px 9px; border-radius:6px; }
  .tl-head-left h4 { margin:0; font-size:15px; color:#0f172a; }

  .tl-body-with-map { display:grid; grid-template-columns:296px 1fr; gap:16px; align-items:start; }
  .tl-body-nomap { display:block; }
  .tl-map-col { background:#f8fafc; border:1px solid #e5e9f0; border-radius:12px; padding:10px 11px; }
  .ch-minimap-widget { gap:7px; }
  .ch-map-toolbar { gap:4px; }
  .ch-map-toolbar .minimap-caption { font-size:11.5px; }
  .ch-map-toolbar .lp-btn { padding:2px 5.5px; font-size:10.5px; }
  .ch-minimap-frame { max-width:274px; border-radius:11px; }
  .ch-map-live-tip {
    font-size:11.2px; color:#64748b; background:#ffffff; border:1px solid #e2e8f0;
    border-radius:7px; padding:4px 8px; text-align:center;
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis; transition:all 0.14s;
  }
  .ch-map-live-tip.is-active { color:#0f172a; border-color:#a5b4fc; background:#eef2ff; font-weight:600; }
  .ch-map-legend { gap:7px; font-size:10.5px; }
  .lg-kill { background:#10b981; border:1px solid #ffffff; box-shadow:0 0 0 1px #10b981; }
  .lg-node { background:#8b5cf6; border-radius:2px; }

  .tl-narrative-col { display:flex; flex-direction:column; gap:12px; min-width:0; }
  .tl-top-pair { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
  .tl-box { background:#f8fafc; border:1px solid #eef2f6; border-radius:11px; padding:12px 14px; font-size:12.7px; color:#334155; }
  .tl-box p { margin:0; line-height:1.56; }
  .tl-box-lbl { font-size:11px; font-weight:800; color:#64748b; margin-bottom:6px; text-transform:uppercase; }
  .tl-should .tl-box-lbl { color:#4f46e5; }
  .tl-critique .tl-box-lbl { color:#0f172a; }
  .tl-act-sum { margin-bottom:9px !important; font-weight:500; color:#0f172a; }
  .tl-action-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(230px, 1fr)); gap:6px; }
  .tl-action-item { font-size:12px; color:#475569; background:#ffffff; border:1px solid #e2e8f0; border-radius:7px; padding:5px 9px; }
  .tl-objs { margin-top:8px; font-size:11.5px; color:#6366f1; font-weight:600; }

  /* Chapter 3: Second-by-Second Micro Microscope */
  .micro-stack { display:flex; flex-direction:column; gap:18px; }
  .micro-card { background:#f8fafc; border:1px solid #e2e8f0; border-radius:16px; padding:18px 20px; }
  .mc-header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:11px; }
  .mc-title-wrap { display:flex; align-items:center; gap:9px; flex-wrap:wrap; }
  .mc-title-wrap h4 { margin:0; font-size:15.5px; color:#0f172a; }
  .mc-outcome { font-size:12px; color:#64748b; font-weight:600; }

  .mc-pos-bar { background:#ffffff; border:1px solid #e5e9f0; border-radius:10px; padding:9px 13px; margin-bottom:14px; display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; font-size:12.6px; color:#334155; }
  .pos-lbl { font-size:11px; font-weight:800; color:#4f46e5; background:#eef2ff; padding:2px 8px; border-radius:5px; flex-shrink:0; }

  .mc-split { display:grid; grid-template-columns:1.28fr 1fr; gap:16px; align-items:start; }
  .mc-split.mc-with-player { grid-template-columns:minmax(360px, 1.12fr) 1fr; }
  .mc-player-col { min-width:0; }
  .mc-feed-col { background:#ffffff; border:1px solid #e5e9f0; border-radius:12px; padding:12px 14px; }
  .mc-subhead { font-size:11.5px; font-weight:700; color:#64748b; margin-bottom:8px; }
  .ms-feed { display:flex; flex-direction:column; gap:5px; max-height:430px; overflow-y:auto; padding-right:4px; }
  .ms-row { display:grid; grid-template-columns:46px 58px 1fr; align-items:baseline; gap:8px; font-size:12.3px; padding:5px 8px; border-radius:7px; background:#fafbfd; border-left:3px solid transparent; }
  .ms-self { background:#f5f7ff; border-left-color:#4f46e5; }
  .ms-warn { background:#fff1f2; border-left-color:#f43f5e; }
  .ms-time { font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:11.5px; font-weight:700; color:#475569; }
  .ms-badge { font-size:10.5px; font-weight:700; text-align:center; padding:1px 5px; border-radius:4px; }
  .msb-self { background:#e0e7ff; color:#3730a3; }
  .msb-warn { background:#ffe4e6; color:#be123c; }
  .msb-other { background:#e2e8f0; color:#475569; }
  .msb-ally { background:#ccfbf1; color:#0f766e; }
  .msb-enemy { background:#ffedd5; color:#c2410c; }
  .ms-ally { border-left-color:#2dd4bf; }
  .ms-enemy { border-left-color:#fb923c; }
  .ms-desc { color:#1e293b; line-height:1.45; }
  .mf-head { display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px; flex-wrap:wrap; }
  .mf-filter { display:flex; background:#f1f5f9; padding:2px; border-radius:7px; gap:2px; }
  .mf-filter-btn { border:none; background:transparent; color:#64748b; font-size:11px; font-weight:600; padding:3px 8px; border-radius:5px; cursor:pointer; }
  .mf-filter-btn.active { background:#ffffff; color:#0f172a; box-shadow:0 1px 2px rgba(15,23,42,0.08); }
  .mc-exchange-bar { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin:-4px 0 14px; }
  .ex-side { background:#ffffff; border:1px solid #e5e9f0; border-radius:10px; padding:8px 11px; display:flex; flex-wrap:wrap; gap:5px; align-items:center; font-size:11.8px; }
  .ex-lbl { font-size:10.5px; font-weight:800; padding:2px 7px; border-radius:5px; margin-right:2px; }
  .ex-lbl-ally { background:#ccfbf1; color:#0f766e; }
  .ex-lbl-enemy { background:#ffedd5; color:#c2410c; }
  .ex-chip { padding:2px 7px; border-radius:5px; font-weight:600; }
  .ex-ally { background:#f0fdfa; color:#115e59; border:1px solid #99f6e4; }
  .ex-enemy { background:#fff7ed; color:#9a3412; border:1px solid #fed7aa; }
  .ex-none { color:#94a3b8; }
  .ms-vit { font-size:11px; color:#64748b; margin-left:4px; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; }

  .mc-kpi-strip { display:grid; grid-template-columns:repeat(3, 1fr); gap:8px; margin-bottom:12px; }
  .mc-kpi-strip > div { background:#ffffff; border:1px solid #e5e9f0; border-radius:10px; padding:8px 10px; }
  .mc-kpi-strip span { display:block; font-size:10.5px; color:#64748b; }
  .mc-kpi-strip strong { font-size:12.8px; color:#0f172a; }

  .mc-critique-box { background:#ffffff; border:1px solid #e5e9f0; border-radius:12px; padding:12px 14px; }
  .mc-critique-box h5 { margin:0 0 8px; font-size:13px; color:#0f172a; }
  .mc-bullet { display:flex; align-items:baseline; gap:8px; font-size:12.6px; color:#334155; margin-bottom:6px; line-height:1.52; }

  /* Chapter 4: Executive Closing Summary */
  .closing-top-banner { display:grid; grid-template-columns:116px 1fr; gap:18px; align-items:center; background:#f8fafc; border:1px solid #e5e9f0; border-radius:14px; padding:16px 20px; }
  .grade-crest { width:116px; height:104px; border-radius:14px; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; }
  .gc-high { background:#ecfdf5; border:2px solid #6ee7b7; color:#065f46; }
  .gc-mid { background:#eef2ff; border:2px solid #a5b4fc; color:#312e81; }
  .gc-low { background:#fff1f2; border:2px solid #fda4af; color:#9f1239; }
  .grade-crest span { font-size:10.5px; font-weight:700; opacity:0.8; }
  .grade-crest strong { font-size:34px; font-weight:900; line-height:1.1; margin:2px 0; }
  .grade-crest small { font-size:11px; font-weight:700; opacity:0.75; }

  .cv-main { font-size:14.5px; font-weight:700; color:#0f172a; margin-bottom:8px; line-height:1.55; }
  .cv-dev { font-size:13px; color:#475569; line-height:1.55; }
  .closing-list-box { background:#f8fafc; border:1px solid #e5e9f0; border-radius:14px; padding:15px 18px; }
  .keep-box { border-top:3px solid #10b981; }
  .mandate-box { border-top:3px solid #4f46e5; }
  .closing-list-box h4 { margin:0 0 10px; font-size:14px; color:#0f172a; }
  .closing-list-box ul { margin:0; padding-left:18px; font-size:13px; color:#334155; display:flex; flex-direction:column; gap:8px; }

  .section-head-flex { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:12px; }
  .table-sec-title { margin:16px 0 10px; font-size:14px; color:#0f172a; }

  @media (max-width:980px) {
    .draft-grid-2, .tl-body-with-map, .tl-top-pair, .mc-split, .mc-exchange-bar, .closing-top-banner { grid-template-columns:1fr; }
    .grade-crest { width:100%; height:auto; padding:12px; flex-direction:row; gap:14px; }
  }
"""


SHARED_V2_REVIEW_CSS = """
  * { box-sizing:border-box; }
  body {
    margin:0;
    font-family:-apple-system,BlinkMacSystemFont,"Inter","SF Pro Text","Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
    background:#f6f8fb;
    color:#0f172a;
    line-height:1.58;
    font-variant-numeric:tabular-nums;
    -webkit-font-smoothing:antialiased;
  }
  .wrap, .container { max-width:1280px; margin:0 auto; padding:24px 20px 72px; }
  a { color:#4f46e5; text-decoration:none; }
  code { background:#f1f5f9; padding:2px 6px; border-radius:5px; font-size:12px; color:#334155; font-family:ui-monospace,SFMono-Regular,Consolas,monospace; }

  .surface-card, .card {
    background:#ffffff;
    border:1px solid #e5e9f0;
    border-radius:18px;
    padding:22px 24px;
    margin-bottom:18px;
    box-shadow:0 1px 2px rgba(15,23,42,0.02), 0 10px 28px -12px rgba(15,23,42,0.05);
  }
  .card h3, .surface-card h3 { margin:0 0 14px; font-size:16px; font-weight:700; color:#0f172a; letter-spacing:-0.01em; }

  .res-pill { display:inline-flex; align-items:center; padding:2px 8px; border-radius:6px; font-size:11.5px; font-weight:700; letter-spacing:0.02em; }
  .pill-win { background:#ecfdf5; color:#059669; }
  .pill-loss { background:#fff1f2; color:#e11d48; }
  .neutral-pill, .tag { display:inline-flex; align-items:center; background:#f1f5f9; color:#475569; padding:2px 9px; border-radius:6px; font-size:11.5px; font-weight:600; }
  .tier-tag { display:inline-flex; align-items:center; background:#eef2ff; color:#4f46e5; padding:2px 8px; border-radius:6px; font-size:11px; font-weight:600; }

  .seg-control { display:inline-flex; background:#f1f5f9; padding:3px; border-radius:10px; gap:2px; flex-wrap:wrap; }
  .seg-btn { border:none; background:transparent; color:#64748b; padding:6px 13px; border-radius:8px; font-size:12.5px; font-weight:600; cursor:pointer; transition:all 0.15s; }
  .seg-btn:hover { color:#0f172a; }
  .seg-btn.active { background:#ffffff; color:#0f172a; box-shadow:0 1px 3px rgba(15,23,42,0.08); }

  .match-dossier-card {
    background:#ffffff;
    border:1px solid #e5e9f0;
    border-radius:16px;
    margin-bottom:14px;
    overflow:hidden;
    box-shadow:0 1px 2px rgba(15,23,42,0.02), 0 8px 24px -12px rgba(15,23,42,0.05);
    transition:border-color 0.16s ease, box-shadow 0.16s ease;
    position:relative;
  }
  .match-dossier-card::before { content:""; position:absolute; top:0; bottom:0; left:0; width:4px; background:#cbd5e1; }
  .match-dossier-card.is-win::before { background:#10b981; }
  .match-dossier-card.is-loss::before { background:#f43f5e; }
  .match-dossier-card:hover { border-color:#cbd5e1; box-shadow:0 4px 16px -4px rgba(15,23,42,0.07); }

  .md-summary-grid {
    display:grid;
    grid-template-columns:285px 235px 1fr auto;
    align-items:center;
    gap:20px;
    padding:16px 20px 16px 22px;
    cursor:pointer;
    user-select:none;
    transition:background 0.14s ease;
  }
  .md-summary-grid:hover { background:#fafbfd; }

  .md-col-hero { display:flex; align-items:center; gap:13px; min-width:0; }
  .portrait-wrap { position:relative; width:78px; height:44px; flex-shrink:0; border-radius:10px; overflow:hidden; background:#1e293b; box-shadow:0 2px 8px rgba(15,23,42,0.12); }
  .hero-portrait-img { width:100%; height:100%; object-fit:cover; display:block; }
  .hero-portrait-fb { width:100%; height:100%; display:flex; align-items:center; justify-content:center; color:#fff; font-weight:700; font-size:13px; }
  .role-chip { position:absolute; right:4px; bottom:3px; background:rgba(15,23,42,0.82); color:#f8fafc; font-size:9.5px; font-weight:700; padding:1px 5px; border-radius:4px; line-height:1.3; }

  .hero-meta-stack { min-width:0; }
  .hm-row1 { display:flex; align-items:center; gap:6px; margin-bottom:2px; flex-wrap:wrap; }
  .hm-name { font-size:15.5px; font-weight:700; color:#0f172a; white-space:nowrap; }
  .hm-dur { font-size:12px; color:#64748b; font-weight:500; }
  .hm-archetype { font-size:12.5px; font-weight:600; color:#334155; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .hm-sub { font-size:11.5px; color:#94a3b8; margin-top:1px; }
  .hm-sub em { font-style:normal; color:#6366f1; font-weight:600; }

  .md-col-kda { display:flex; flex-direction:column; gap:3px; }
  .kda-numbers { font-size:16px; font-weight:800; color:#0f172a; display:flex; align-items:baseline; gap:3px; }
  .kda-numbers i { font-style:normal; color:#cbd5e1; font-weight:400; font-size:14px; }
  .kda-numbers small { margin-left:7px; font-size:12px; font-weight:600; color:#64748b; }
  .kda-metrics { font-size:11.5px; color:#64748b; margin-bottom:3px; }

  .lineup-avatars { display:flex; align-items:center; gap:6px; }
  .la-team { display:flex; align-items:center; gap:3px; }
  .la-vs { font-size:9.5px; font-weight:800; color:#94a3b8; letter-spacing:0.04em; }
  .mini-hicon { width:21px; height:21px; border-radius:5px; object-fit:cover; background:#f1f5f9; border:1px solid rgba(15,23,42,0.08); display:block; }
  .mini-hicon.is-me { border:2px solid #4f46e5; box-shadow:0 0 0 1px rgba(79,70,229,0.2); }
  .mini-hfallback { width:21px; height:21px; border-radius:5px; background:#e2e8f0; color:#475569; font-size:10px; font-weight:700; display:inline-flex; align-items:center; justify-content:center; }

  .md-col-scores { display:flex; flex-direction:column; gap:8px; min-width:0; }
  .pbar-grid { display:grid; grid-template-columns:repeat(7, minmax(46px, 1fr)); gap:10px; max-width:480px; }
  .pbar-top { display:flex; justify-content:space-between; align-items:baseline; font-size:11.5px; margin-bottom:3px; }
  .pbar-top span { color:#64748b; }
  .pbar-top strong { color:#0f172a; font-weight:700; }
  .pbar-track { height:3.5px; background:#f1f5f9; border-radius:99px; overflow:hidden; }
  .pbar-fill { height:100%; border-radius:99px; background:#cbd5e1; }
  .sb-hi .pbar-fill { background:#10b981; }
  .sb-hi .pbar-top strong { color:#059669; }
  .sb-mid .pbar-fill { background:#3b82f6; }
  .sb-lo .pbar-fill { background:#f43f5e; }
  .sb-lo .pbar-top strong { color:#e11d48; }

  .digest-lines { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
  .dl-row { display:flex; align-items:center; gap:7px; font-size:12.5px; color:#475569; min-width:0; }
  .dl-row span { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .dot { width:6.5px; height:6.5px; border-radius:50%; flex-shrink:0; display:inline-block; }
  .dot-emerald { background:#10b981; }
  .dot-amber { background:#f59e0b; }

  .md-col-actions { display:flex; align-items:center; gap:8px; flex-shrink:0; }
  .btn-expand-toggle { background:#f8fafc; border:1px solid #e2e8f0; color:#334155; padding:7px 12px; border-radius:9px; font-size:12.5px; font-weight:600; cursor:pointer; transition:all 0.14s; }
  .btn-expand-toggle:hover, .match-dossier-card.expanded .btn-expand-toggle { background:#f1f5f9; border-color:#cbd5e1; color:#0f172a; }
  .btn-jump { display:inline-flex; align-items:center; background:#4f46e5; color:#ffffff !important; padding:7px 13px; border-radius:9px; font-size:12.5px; font-weight:600; transition:background 0.15s; box-shadow:0 1px 2px rgba(79,70,229,0.22); }
  .btn-jump:hover { background:#4338ca; }

  .rv-expand-body { display:none; padding:18px 22px 22px; border-top:1px solid #eef2f6; background:#fafbfd; }
  .match-dossier-card.expanded .rv-expand-body { display:block; }

  .exec-narrative-preview { background:#ffffff; border:1px solid #e5e9f0; border-left:3px solid #4f46e5; border-radius:12px; padding:12px 16px; margin-bottom:16px; display:flex; flex-direction:column; gap:6px; font-size:12.8px; color:#334155; }
  .enp-lbl { display:inline-block; font-size:11px; font-weight:700; color:#4f46e5; background:#eef2ff; padding:1px 7px; border-radius:5px; margin-right:6px; }

  .bento-visual-grid { display:grid; grid-template-columns:356px 1fr; gap:16px; align-items:stretch; margin-bottom:18px; }
  .bento-panel { background:#ffffff; border:1px solid #e5e9f0; border-radius:14px; padding:14px 16px; }
  .bento-right-stack { display:flex; flex-direction:column; gap:14px; justify-content:space-between; }

  .minimap-widget { display:flex; flex-direction:column; gap:10px; }
  .minimap-toolbar { display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap; }
  .minimap-caption { font-size:12.5px; font-weight:700; color:#0f172a; }
  .layer-pills { display:flex; gap:3px; background:#f1f5f9; padding:2px; border-radius:8px; }
  .lp-btn { border:none; background:transparent; color:#64748b; font-size:11px; font-weight:600; padding:3px 7px; border-radius:6px; cursor:pointer; }
  .lp-btn.active { background:#ffffff; color:#0f172a; box-shadow:0 1px 2px rgba(15,23,42,0.08); }
  .lp-zoom-btn { color:#4f46e5 !important; font-weight:700 !important; background:#eef2ff !important; }
  .lp-zoom-btn:hover { background:#e0e7ff !important; }
  .minimap-frame { position:relative; width:100%; max-width:324px; margin:0 auto; border-radius:14px; overflow:hidden; box-shadow:0 4px 14px rgba(15,23,42,0.1); }
  .minimap-zoomable { cursor:zoom-in; }
  .map-zoom-fab {
    position:absolute; right:8px; bottom:8px; pointer-events:none;
    background:rgba(15,23,42,0.78); color:#f8fafc; font-size:10.5px; font-weight:700;
    padding:3px 8px; border-radius:6px; border:1px solid rgba(255,255,255,0.2);
    opacity:0; transition:opacity 0.15s;
  }
  .minimap-zoomable:hover .map-zoom-fab { opacity:1; }

  /* Universal Tactical Map Enlargement & Zoom/Pan Lightbox */
  .map-lb-backdrop {
    position:fixed; inset:0; z-index:9998;
    background:rgba(15,23,42,0.82); backdrop-filter:blur(7px);
    display:none; align-items:center; justify-content:center; padding:18px;
  }
  .map-lb-backdrop.open { display:flex; }
  .map-lb-dialog {
    width:min(94vw, 900px); max-height:94vh;
    background:#ffffff; border:1px solid #e2e8f0; border-radius:18px;
    padding:16px 20px; display:flex; flex-direction:column; gap:11px;
    box-shadow:0 25px 60px -15px rgba(0,0,0,0.6);
  }
  .map-lb-header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; padding-bottom:8px; border-bottom:1px solid #f1f5f9; }
  .map-lb-title { font-size:15.5px; color:#0f172a; }
  .map-lb-zoom-bar { display:flex; align-items:center; gap:6px; }
  .map-lb-zoom-bar span { font-size:12px; font-weight:700; color:#475569; min-width:42px; text-align:center; }
  .mlb-zbtn {
    border:1px solid #cbd5e1; background:#f8fafc; color:#0f172a;
    font-size:12px; font-weight:700; padding:4px 9px; border-radius:7px; cursor:pointer;
  }
  .mlb-zbtn:hover { background:#eef2ff; border-color:#818cf8; color:#4f46e5; }
  .mlb-close-btn {
    border:1px solid #fecdd3; background:#fff1f2; color:#e11d48;
    font-size:12px; font-weight:700; padding:5px 12px; border-radius:8px; cursor:pointer;
  }
  .mlb-close-btn:hover { background:#e11d48; color:#ffffff; }
  .map-lb-viewport {
    width:min(74vh, 720px); height:min(74vh, 720px); max-width:100%;
    margin:0 auto; border-radius:14px; overflow:hidden; background:#0f172a;
    border:1px solid #cbd5e1; cursor:grab; position:relative;
  }
  .map-lb-viewport:active { cursor:grabbing; }
  .map-lb-svg-inner { width:100%; height:100%; transform-origin:center center; will-change:transform; }
  .map-lb-svg-inner svg { width:100%; height:100%; display:block; }
  .map-lb-tip-bar {
    font-size:12.5px; color:#475569; background:#f8fafc; border:1px solid #e2e8f0;
    border-radius:9px; padding:7px 12px; text-align:center; transition:all 0.14s;
  }
  .map-lb-tip-bar.is-active { background:#eef2ff; border-color:#818cf8; color:#1e1b4b; font-weight:700; }
  .minimap-svg { width:100%; height:auto; display:block; }
  .minimap-legend-html { display:flex; justify-content:center; flex-wrap:wrap; gap:10px; font-size:11px; color:#64748b; }
  .minimap-legend-html span { display:inline-flex; align-items:center; gap:4px; }
  .lg-dot { width:8px; height:8px; border-radius:50%; display:inline-block; }
  .lg-heat { background:#22d3ee; }
  .lg-obs { background:#facc15; border:1px solid #0f172a; }
  .lg-deward { background:#f43f5e; }
  .lg-sen { background:#38bdf8; border-radius:2px; transform:rotate(45deg); width:7px; height:7px; }
  .lg-death { background:#0f172a; border:1.5px solid #fb7185; }
  .lg-tw-alive { background:#10b981; border:1px solid #ffffff; border-radius:2px; box-shadow:0 0 0 1px #f43f5e; }
  .lg-tw-burst { background:#f97316; border:1.5px solid #fbbf24; border-radius:2px; }
  .lg-tw-dead { background:#1e293b; border:1px dashed #94a3b8; border-radius:2px; }

  .line-svg { width:100%; height:auto; display:block; }
  .chart-header { display:flex; justify-content:space-between; align-items:center; margin-bottom:6px; flex-wrap:wrap; gap:8px; }
  .chart-title { font-size:13px; font-weight:700; color:#0f172a; }
  .macro-state-pills { display:flex; gap:6px; font-size:11.5px; font-weight:600; }
  .ms-pill { padding:2px 8px; border-radius:6px; }
  .ms-ahead { background:#ecfdf5; color:#059669; }
  .ms-even { background:#f1f5f9; color:#475569; }
  .ms-def { background:#fff1f2; color:#e11d48; }

  .tactical-strip-card { background:#ffffff; border:1px solid #e5e9f0; border-radius:14px; padding:13px 16px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:16px; }
  .ts-label { font-size:11.5px; font-weight:600; color:#64748b; margin-bottom:8px; }
  .it-timeline { display:flex; align-items:center; flex-wrap:wrap; gap:6px; }
  .it-arrow { color:#cbd5e1; font-size:12px; font-weight:600; }
  .it-step { display:flex; flex-direction:column; align-items:center; gap:2px; min-width:52px; }
  .it-thumb { width:42px; height:31px; border-radius:7px; overflow:hidden; background:#1e293b; box-shadow:0 2px 5px rgba(15,23,42,0.12); display:flex; align-items:center; justify-content:center; }
  .it-thumb img { width:100%; height:100%; object-fit:cover; display:block; }
  .it-fb { color:#fff; font-size:10px; font-weight:700; }
  .it-time { font-size:11px; font-weight:700; color:#0f172a; line-height:1.1; margin-top:2px; }
  .it-name { font-size:10.5px; color:#64748b; max-width:64px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }

  .ts-counters-col { display:grid; grid-template-columns:repeat(5, minmax(64px, auto)); gap:8px; }
  .ts-tile { background:#f8fafc; border:1px solid #eef2f6; border-radius:10px; padding:8px 10px; text-align:center; }
  .ts-tile span { display:block; font-size:11px; color:#64748b; margin-bottom:2px; }
  .ts-tile strong { font-size:13px; color:#0f172a; font-weight:700; }

  .dual-findings-grid { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
  .col-section-head { display:flex; align-items:center; gap:8px; font-size:13.5px; font-weight:700; color:#0f172a; margin-bottom:10px; }
  .col-section-head span { margin-left:auto; font-size:11.5px; font-weight:600; color:#94a3b8; }

  .finding-card { background:#ffffff; border:1px solid #e5e9f0; border-radius:13px; padding:14px 16px; margin-bottom:10px; }
  .fc-head { display:flex; align-items:baseline; gap:8px; margin-bottom:10px; line-height:1.45; }
  .fc-head strong { font-size:13.5px; color:#0f172a; }
  .fc-tag { flex-shrink:0; font-size:11px; font-weight:700; padding:1px 7px; border-radius:5px; }
  .tag-emerald { background:#ecfdf5; color:#059669; }
  .tag-amber { background:#fffbeb; color:#d97706; }

  .fc-rows { display:flex; flex-direction:column; gap:6px; font-size:12.6px; color:#334155; }
  .fc-row { display:grid; grid-template-columns:36px 1fr; gap:8px; align-items:baseline; }
  .fc-lbl { font-size:11px; font-weight:600; color:#94a3b8; text-transform:uppercase; }
  .fc-drill { margin-top:10px; padding:8px 11px; background:#f8fafc; border-left:3px solid #4f46e5; border-radius:0 8px 8px 0; font-size:12.5px; color:#0f172a; font-weight:500; }
  .fc-drill span { display:inline-block; font-size:11px; font-weight:700; color:#4f46e5; margin-right:7px; }

  .dossier-footer-bar { margin-top:12px; padding:12px 16px; background:#ffffff; border:1px solid #e5e9f0; border-radius:12px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; font-size:12.5px; color:#64748b; }
  .dossier-footer-bar b { color:#0f172a; }
  .footer-jump-link { font-weight:700; color:#4f46e5; }
  .footer-jump-link:hover { text-decoration:underline; }

  .table-scroll { overflow-x:auto; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; }
  th, td { padding:10px 12px; text-align:left; border-bottom:1px solid #f1f5f9; }
  th { color:#64748b; font-weight:600; font-size:11.5px; background:#fafbfd; white-space:nowrap; }
  tbody tr:hover { background:#fafbfd; }
  .good { color:#059669 !important; font-weight:700; }
  .bad { color:#e11d48 !important; font-weight:700; }
  .state-pill { display:inline-block; padding:1px 6px; border-radius:4px; font-size:10.5px; font-weight:700; }
  .state-ahead { background:#ecfdf5; color:#059669; }
  .state-even { background:#f1f5f9; color:#475569; }
  .state-deficit { background:#fff1f2; color:#e11d48; }
  .muted-note { color:#94a3b8; font-size:12.5px; padding:8px 0; }

  @media (max-width:1060px) {
    .md-summary-grid { grid-template-columns:1fr 1fr; gap:14px; }
    .md-col-scores { grid-column:1 / -1; }
    .bento-visual-grid, .dual-findings-grid { grid-template-columns:1fr; }
  }
  @media (max-width:640px) {
    .md-summary-grid { grid-template-columns:1fr; }
    .digest-lines { grid-template-columns:1fr; }
    .ts-counters-col { grid-template-columns:repeat(3, 1fr); }
  }
"""
