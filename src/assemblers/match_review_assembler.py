"""Single-Match Deep Tactical Review Assembler (Module 4 `src/assemblers/match_review_assembler.py`).
Renders:
  1) Markdown deep review (`assemble_markdown`)
  2) Progressive-disclosure Dashboard summary/collapsible card (`assemble_html_card`)
  3) Full standalone Match Tactical Dossier HTML (`save_standalone_match_files`)
in a crisp, bright Daylight Tactical Studio theme with real Dota 2 7.40+ terrain minimap basemap.
"""

from __future__ import annotations

import html
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from src.assemblers.svg_minimap import render_gold_macro_curve_svg, render_tactical_minimap_svg
from src.assemblers.verifier import ReviewFactVerifier
from src.constants_zh import get_item_cn
from src.features.entities import MacroState, MatchFeatureBundle
from src.strategies.base import MatchStrategyReport, fmt_clock

TIER_BADGE_CN = {
    "L3_DEM": "L3 原生.dem帧级解析 (含逐秒坐标/拉野勾兵/蹲核距离)",
    "L2_PARSED": "L2 录像事件级解析 (含0-10m热区/逐波团战/眼位寿命/神符莲花)",
    "L1_BASIC": "L1 基础结算面板 (超过14天未解析老局，不强编过程细节)",
}

MASTER_MAP_ASSET = Path(__file__).resolve().parent / "assets" / "dota_map_740.webp"


def ensure_minimap_asset(reports_root: Path) -> Optional[Path]:
    """Copy `dota_map_740.webp` into `<reports_root>/assets/dota_map_740.webp` so relative `<image href>` always works offline & on GitHub Pages."""
    if not MASTER_MAP_ASSET.exists():
        return None
    assets_dir = reports_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    dst = assets_dir / "dota_map_740.webp"
    if not dst.exists() or dst.stat().st_size != MASTER_MAP_ASSET.stat().st_size:
        shutil.copy2(MASTER_MAP_ASSET, dst)
    return dst


def _esc(v: object) -> str:
    return html.escape(str(v if v is not None else ""))


def _score_chip_cls(val: Optional[int]) -> str:
    if val is None:
        return "sc-neutral"
    if val >= 80:
        return "sc-good"
    if val >= 68:
        return "sc-mid"
    return "sc-warn"


def _render_phase_chips(phase_scores: Dict[str, Optional[int]]) -> str:
    specs = [
        ("对线", phase_scores.get("laning")),
        ("游走", phase_scores.get("rotation")),
        ("顺风", phase_scores.get("ahead")),
        ("均势", phase_scores.get("even")),
        ("逆风", phase_scores.get("deficit")),
        ("视野", phase_scores.get("dark_vision")),
        ("团战", phase_scores.get("teamfight")),
    ]
    chips = []
    for label, val in specs:
        cls = _score_chip_cls(val)
        v_txt = str(val) if val is not None else "—"
        chips.append(f'<span class="score-chip {cls}">{label} <b>{v_txt}</b></span>')
    return "".join(chips)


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

        lines: List[str] = [
            f"# [{archetype_tag}] Match `{fb.match_id}` — {fb.hero_cn} ({res_cn}, {dur_min}分钟, {fb.queue_label})",
            "",
            f"- **数据解析等级**: `{tier_desc}` | **时间**: `{fb.match_date}` | **版本**: `{fb.patch_name}`"
            + (f" | **联赛**: `{fb.league_name}`" if fb.league_name else ""),
            f"- **双方阵容**: 己方（{'、'.join(fb.ally_lineup_cn)}） vs 敌方（{'、'.join(fb.enemy_lineup_cn)}）",
            f"- **个人总览**: `{fb.detected_role}号位` | KDA `{fb.kills}/{fb.deaths}/{fb.assists}` (`{fb.kda_ratio}`) | 参战率 `{fb.kill_participation*100:.1f}%` | GPM/XPM `{fb.gold_per_min}/{fb.xp_per_min}` | 伤害占比 `{fb.damage_share*100:.1f}%`",
            f"- **分阶段战术评分**: 对线与弃线 `{report.phase_scores.get('laning') or '-'}` | 游走与节点 `{report.phase_scores.get('rotation') or '-'}` | 顺风压制 `{report.phase_scores.get('ahead') or '无顺风期'}` | 均势破局 `{report.phase_scores.get('even') or '-'}` | 逆风转型 `{report.phase_scores.get('deficit') or '无逆风期'}` | 视野与暗图 `{report.phase_scores.get('dark_vision') or '-'}` | 团战与生存 `{report.phase_scores.get('teamfight') or '-'}`",
            "",
            "---",
            "",
            "## 一、 本局高光优势（继续保持） vs 核心改进项（两层因果 + 下把微习惯）",
            "",
            "### ✅ 做得好的地方（Strengths to Keep）",
        ]
        if report.strengths:
            for idx, s in enumerate(report.strengths, start=1):
                lines.extend([
                    f"{idx}. **[{s.phase}] {s.title}** *(归因: {s.attribution})*",
                    f"   - **实锤证据**: {s.fact_evidence}",
                    f"   - **战术价值**: {s.why_chain}",
                    f"   - **巩固要点**: {s.counterfactual_or_advice}",
                ])
        else:
            lines.append("- 本局为未深度解析或高压全面受制局，详见下方过程数据。")

        lines.extend(["", "### 🔧 需要重点改进的不足（Weaknesses & Counterfactual Drills）"])
        if report.weaknesses:
            for idx, w in enumerate(report.weaknesses, start=1):
                lines.extend([
                    f"{idx}. **[{w.phase}] {w.title}** *(归因: {w.attribution})*",
                    f"   - **实锤证据**: {w.fact_evidence}",
                    f"   - **两层因果链**: {w.why_chain}",
                    f"   - **反事实推演与正确解法**: {w.counterfactual_or_advice}",
                    f"   - **🎯 下把必练微习惯**: **{w.next_game_drill or '盯紧上述关键节点执行'}**",
                ])
        else:
            lines.append("- 本局各阶段执行均在标杆线以上，无明显失误项！")

        if fb.data_tier == "L1_BASIC":
            lines.extend(["", "> 注：本局录像早于14天且未被OpenDota解析，按防幻觉原则不输出逐秒团战/眼位过程表。"])
            return "\n".join(lines)

        ln = fb.laning
        rot = fb.rotation
        lines.extend(["", "---", "", "## 二、 六大阶段完整过程还原"])

        if ln:
            dwell_s = "、".join(f"{k} `{v}%`" for k, v in list(ln.zone_dwell_pct.items())[:4])
            dmg_out = "、".join(f"{k}: `{v}`" for k, v in ln.damage_dealt_to_lane_enemies.items()) or "无细分"
            dmg_in = "、".join(f"{k}: `{v}`" for k, v in ln.damage_taken_from_lane_enemies.items()) or "无细分"
            lines.extend([
                "### 1. 对线期全细节 (00:00–10:00)",
                f"- **2v2 对线组合**: `{fb.hero_cn} + {'/'.join(ln.ally_heroes_cn)}` vs `{'/'.join(ln.enemy_heroes_cn)}`",
                f"- **出门装与前8分钟补给**: {'、'.join(ln.starting_items_cn) or '常规'} | 前8分钟补给品 `{ln.regen_items_bought_8m}` 件 | 草鞋 `{fmt_clock(ln.boots_time_sec) if ln.boots_time_sec else '-'}` | 升级鞋 `{ln.upgraded_boots_cn}({fmt_clock(ln.upgraded_boots_sec)})`" if ln.upgraded_boots_sec else f"- **出门装与前8分钟补给**: {'、'.join(ln.starting_items_cn) or '常规'} | 前8分钟补给品 `{ln.regen_items_bought_8m}` 件",
                f"- **控线/封拉野/莲花**: 前3分半野区封反真眼 `{'有' if ln.camp_block_or_unblock_sentry_3m else '无'}` | 拉野交互 `{ln.pull_events_count}` 次 | 断兵/勾兵 `{ln.wave_drag_events_count}` 次 | 夺取使用疗伤莲花 `{ln.lotus_used_count}` 颗",
                f"- **走位热区分布**: {dwell_s}",
                f"- **换血与双方核心发育结果**: 对敌方英雄总伤害（{dmg_out}）| 承受伤害（{dmg_in}）| 6分钟核心经济差 `{ln.core_gold_diff_6m}` / 10分钟核心经济差 `{ln.core_gold_diff_10m}` | 你10分钟等级 `{ln.level_at_10m}` 级（正反补 `{ln.lh_at_10}/{ln.dn_at_10}`，前10分钟死 `{ln.deaths_before_10m}` 次）",
                "",
            ])

        if rot:
            runes_s = "、".join(f"`{fmt_clock(r['time_sec'])}`{r['rune_cn']}" for r in rot.river_runes_12m) or "无河道符拾取"
            wis_s = "、".join(f"`{fmt_clock(t)}`" for t in rot.wisdom_runes_claimed_sec) or ("队友已控下" if rot.team_secured_7m_wisdom else "7分钟未控下")
            lines.extend([
                "### 2. 游走期节点明细 (04:00–14:00)",
                f"- **河道控符 (≤12m)**: {runes_s}",
                f"- **智慧神符 (7m/14m)**: 个人拾取 {wis_s} | 团队7m经验符 `{'✅拿下' if rot.team_secured_7m_wisdom else '❌丢失'}` | 团队14m经验符 `{'✅拿下' if rot.team_secured_14m_wisdom else '❌未记录'}`",
                f"- **跨路机动与地图控制**: 双生门传送 `{rot.twin_gate_uses}` 次 | 占领侦查灯台 `{rot.watcher_captures}` 次 | 全场 TP `{rot.tp_uses_total}` 次 | 顺路囤野 `{rot.total_stacks}` 组（分钟：{rot.stack_minutes or '无'}）",
                "",
            ])

        mid_s = [s for s in fb.minute_slices if 10 <= s.minute <= 25]
        ahead_m = sum(1 for s in fb.minute_slices if s.minute >= 10 and s.macro_state == MacroState.AHEAD)
        even_m = sum(1 for s in fb.minute_slices if s.minute >= 10 and s.macro_state == MacroState.EVEN)
        def_m = sum(1 for s in fb.minute_slices if s.minute >= 10 and s.macro_state == MacroState.DEFICIT)
        fight_m = sum(1 for s in mid_s if s.activity == "FIGHT")
        farm_m = sum(1 for s in mid_s if s.activity == "FARM_WAVE")
        idle_m = sum(1 for s in mid_s if s.activity == "IDLE_WANDER")
        timings_s = " → ".join(f"{kt['item_cn']}(`{fmt_clock(kt['time_sec'])}`)" for kt in fb.key_item_timings) or "无核心大件记录"

        lines.extend([
            "### 3. 中期局势切片（顺风 / 均势 / 逆风）与装备节奏",
            f"- **10分钟后局势时长分布**: 顺风期(≥+3k) `{ahead_m}` 分钟 | 均势僵持期 `{even_m}` 分钟 | 逆风抗压期(≤-3k) `{def_m}` 分钟",
            f"- **10–25分钟个人时间分配**: 团战交火 `{fight_m}` 分钟 | 安全收线抠钱 `{farm_m}` 分钟 | 无效闲逛空窗 `{idle_m}` 分钟 | 个人开雾 `{fb.smoke_uses}` 次",
            f"- **关键装备成型时间轴**: {timings_s}",
            "",
        ])

        lines.extend([
            f"### 4. 逐波大团战完整过程审计（共 {len(fb.teamfights)} 波）",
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
            f"### 5. 每次阵亡五维环境审计（共 {len(fb.deaths_list)} 次）",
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
            f"### 6. 视野全生命周期审计（假眼 {len(obs_w)} 颗 / 真眼 {fb.sen_placed or 0} 颗 / 反眼 {fb.obs_killed or 0} 颗）",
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
            if is_strength:
                blocks.append(
                    f"""
                    <div class="finding-box strength-box">
                      <div class="fb-title"><span class="fb-phase">{_esc(it.phase)}</span> <strong>{_esc(it.title)}</strong> <small>({_esc(it.attribution)})</small></div>
                      <div class="fb-ev"><b>实锤证据：</b>{_esc(it.fact_evidence)}</div>
                      <div class="fb-why"><b>战术价值：</b>{_esc(it.why_chain)}</div>
                      <div class="fb-keep"><b>巩固建议：</b>{_esc(it.counterfactual_or_advice)}</div>
                    </div>
                    """
                )
            else:
                drill_html = (
                    f'<div class="fb-drill">🎯 <b>下把必练微习惯：</b>{_esc(it.next_game_drill)}</div>'
                    if it.next_game_drill
                    else ""
                )
                blocks.append(
                    f"""
                    <div class="finding-box weakness-box">
                      <div class="fb-title"><span class="fb-phase">{_esc(it.phase)}</span> <strong>{_esc(it.title)}</strong> <small>({_esc(it.attribution)})</small></div>
                      <div class="fb-ev"><b>实锤证据：</b>{_esc(it.fact_evidence)}</div>
                      <div class="fb-why"><b>两层因果：</b>{_esc(it.why_chain)}</div>
                      <div class="fb-adv"><b>反事实与正确解法：</b>{_esc(it.counterfactual_or_advice)}</div>
                      {drill_html}
                    </div>
                    """
                )
        return "".join(blocks)

    def _render_quick_metrics_strip(self, fb: MatchFeatureBundle) -> str:
        if fb.data_tier == "L1_BASIC":
            return ""
        ln = fb.laning
        rot = fb.rotation
        timings_pills = "".join(
            f'<span class="item-pill">{_esc(kt["item_cn"])} <b>{fmt_clock(kt["time_sec"])}</b></span>'
            for kt in fb.key_item_timings
        ) or '<span class="muted-note">无核心大件记录</span>'

        wis_txt = "✅ 已拿下" if (rot and rot.team_secured_7m_wisdom) else "❌ 未控下"
        watcher_cnt = rot.watcher_captures if rot else 0
        lotus_cnt = ln.lotus_used_count if ln else 0
        pull_drag = f"{ln.pull_events_count}/{ln.wave_drag_events_count}次" if ln else "-"

        return f"""
        <div class="match-ribbon-box">
          <div class="lineup-row">
            <div><span class="side-pill ally-pill">己方阵容</span> {_esc(' · '.join(fb.ally_lineup_cn))}</div>
            <div><span class="side-pill enemy-pill">敌方阵容</span> {_esc(' · '.join(fb.enemy_lineup_cn))}</div>
          </div>
          <div class="timings-row">
            <span class="ribbon-label">关键装时间轴：</span>{timings_pills}
            <span class="ribbon-sep">|</span>
            <span class="micro-stat">7m智慧符 <b>{wis_txt}</b></span>
            <span class="micro-stat">占领灯台 <b>{watcher_cnt}次</b></span>
            <span class="micro-stat">夺取莲花 <b>{lotus_cnt}颗</b></span>
            <span class="micro-stat">拉野/勾兵 <b>{pull_drag}</b></span>
            <span class="micro-stat">个人开雾 <b>{fb.smoke_uses}次</b></span>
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
    ) -> str:
        """Render a clean, visually separated, collapsible Match Summary Card for the Dashboard."""
        ok, errs = self.verifier.verify_report(fb, report)
        if not ok:
            raise ValueError(f"Match {fb.match_id} 防幻觉事实校验未通过: {errs}")

        res_cls = "is-win" if fb.win else "is-loss"
        badge_cls = "win-badge" if fb.win else "loss-badge"
        badge_txt = "胜利" if fb.win else "失利"
        dur_min = round(fb.duration_sec / 60.0, 1)
        tier_short = "L3 .dem帧级" if fb.data_tier == "L3_DEM" else ("L2 录像级" if fb.data_tier == "L2_PARSED" else "L1 面板级")
        league_txt = f" · {fb.league_name}" if fb.league_name else ""

        top_strength = report.strengths[0].title if report.strengths else "稳健执行基础职责"
        top_weakness = report.weaknesses[0].title if report.weaknesses else "无显著短板失误"
        phase_chips_html = _render_phase_chips(report.phase_scores)

        visuals_html = ""
        if fb.data_tier != "L1_BASIC":
            minimap_svg = render_tactical_minimap_svg(fb, map_image_href=map_image_href)
            macro_svg = render_gold_macro_curve_svg(fb)
            visuals_html = f"""
            <div class="rv-visuals">
              <div class="rv-map-col">
                <div class="map-card-title">战术地形复盘图（热区 · 眼位 · 阵亡）</div>
                {minimap_svg}
              </div>
              <div class="rv-curve-col">
                {macro_svg}
                {self._render_quick_metrics_strip(fb)}
              </div>
            </div>
            """

        strengths_digest = self._render_findings_list_html(report.strengths, is_strength=True, max_items=3)
        weaknesses_digest = self._render_findings_list_html(report.weaknesses, is_strength=False, max_items=3)

        jump_btn_top = (
            f'<a href="{_esc(standalone_link)}" class="btn-standalone" onclick="event.stopPropagation()">完整复盘 ↗</a>'
            if standalone_link
            else ""
        )

        obs_cnt = sum(1 for w in fb.wards if w.ward_type == "observer")
        footer_cta = ""
        if standalone_link:
            footer_cta = f"""
            <div class="rv-card-footer">
              <div class="footer-meta">
                📋 本局完整战术档案共含：<strong>{len(report.strengths)}</strong> 项优势高光 ·
                <strong>{len(report.weaknesses)}</strong> 项因果改进项 ·
                <strong>{len(fb.teamfights)}</strong> 波逐波团战表 ·
                <strong>{len(fb.deaths_list)}</strong> 次阵亡五维审计 ·
                <strong>{obs_cnt}</strong> 颗假眼寿命追踪
              </div>
              <a href="{_esc(standalone_link)}" class="btn-standalone-primary">进入本局完整独立复盘页 ↗</a>
            </div>
            """

        exp_cls = "expanded" if default_expanded else ""
        btn_label = "收起详情 ▴" if default_expanded else "展开详情 ▾"

        return f"""
        <article class="match-dossier-card {res_cls} {exp_cls}" data-result="{'win' if fb.win else 'loss'}">
          <div class="rv-summary-clickable" onclick="toggleMatchCard(this)" role="button" tabindex="0">
            <div class="rv-top-row">
              <div class="rv-identity">
                <div class="case-num">#{card_index:02d}</div>
                <div class="rv-title-group">
                  <div class="rv-title-line">
                    <span class="{badge_cls}">{badge_txt}</span>
                    <strong class="hero-title">{_esc(fb.hero_cn)} · {fb.detected_role}号位</strong>
                    <span class="tag">{_esc(archetype_tag)}</span>
                    <span class="tier-tag">{_esc(tier_short)}</span>
                  </div>
                  <div class="rv-meta-line">
                    Match #{fb.match_id} · {_esc(fb.match_date)} · {dur_min} 分钟 · {_esc(fb.queue_label)}{_esc(league_txt)}
                  </div>
                </div>
              </div>
              <div class="rv-right-controls">
                <div class="kda-cluster">
                  <span class="kda-main">KDA <b>{fb.kills}/{fb.deaths}/{fb.assists}</b></span>
                  <span class="kda-sub">参战 {fb.kill_participation*100:.1f}% · GPM {fb.gold_per_min}</span>
                </div>
                <div class="action-cluster">
                  <button type="button" class="btn-expand-toggle">{btn_label}</button>
                  {jump_btn_top}
                </div>
              </div>
            </div>

            <div class="rv-digest-strip">
              <div class="phase-chips-wrap">{phase_chips_html}</div>
              <div class="one-line-takeaways">
                <span class="tk-item tk-good" title="{_esc(top_strength)}">✅ <b>头号亮点：</b>{_esc(top_strength)}</span>
                <span class="tk-item tk-bad" title="{_esc(top_weakness)}">🔧 <b>核心病灶：</b>{_esc(top_weakness)}</span>
              </div>
            </div>
          </div>

          <div class="rv-expand-body">
            {visuals_html}
            <div class="dual-findings-grid">
              <div>
                <h4 class="col-heading good-heading">✅ 核心高光优势（精选 Top {min(3, len(report.strengths))} / 共 {len(report.strengths)} 项）</h4>
                {strengths_digest}
              </div>
              <div>
                <h4 class="col-heading warn-heading">🔧 核心短板与反事实推演（精选 Top {min(3, len(report.weaknesses))} / 共 {len(report.weaknesses)} 项）</h4>
                {weaknesses_digest}
              </div>
            </div>
            {footer_cta}
          </div>
        </article>
        """

    def assemble_standalone_html_page(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        archetype_tag: str = "单局深度战术复盘",
    ) -> str:
        """Render the complete, spacious standalone Match Tactical Dossier HTML (`reports/matches/match_<id>.html`)."""
        ok, errs = self.verifier.verify_report(fb, report)
        if not ok:
            raise ValueError(f"Match {fb.match_id} 防幻觉事实校验未通过: {errs}")

        badge_cls = "win-badge" if fb.win else "loss-badge"
        badge_txt = "胜利" if fb.win else "失利"
        dur_min = round(fb.duration_sec / 60.0, 1)
        tier_desc = TIER_BADGE_CN.get(fb.data_tier, fb.data_tier)
        league_txt = f" · 联赛：{fb.league_name}" if fb.league_name else ""

        all_strengths_html = self._render_findings_list_html(report.strengths, is_strength=True, max_items=None)
        all_weaknesses_html = self._render_findings_list_html(report.weaknesses, is_strength=False, max_items=None)

        process_sections_html = ""
        if fb.data_tier != "L1_BASIC":
            minimap_svg = render_tactical_minimap_svg(fb, map_image_href="../assets/dota_map_740.webp")
            macro_svg = render_gold_macro_curve_svg(fb)

            ln = fb.laning
            rot = fb.rotation
            laning_card = ""
            if ln:
                dwell_s = " · ".join(f"{k} <b>{v}%</b>" for k, v in list(ln.zone_dwell_pct.items())[:4]) or "-"
                dmg_out = "、".join(f"{k} <b>{v}</b>" for k, v in ln.damage_dealt_to_lane_enemies.items()) or "无细分"
                dmg_in = "、".join(f"{k} <b>{v}</b>" for k, v in ln.damage_taken_from_lane_enemies.items()) or "无细分"
                boots_s = fmt_clock(ln.boots_time_sec) if ln.boots_time_sec else "-"
                up_boots_s = f"{ln.upgraded_boots_cn} ({fmt_clock(ln.upgraded_boots_sec)})" if ln.upgraded_boots_sec else "未升级"
                laning_card = f"""
                <div class="stage-box">
                  <h4>01 · 对线期全细节 (00:00–10:00)</h4>
                  <ul class="stage-list">
                    <li><span>2v2 组合：</span><strong>{_esc(fb.hero_cn)} + {_esc('/'.join(ln.ally_heroes_cn))}</strong> vs <strong>{_esc('/'.join(ln.enemy_heroes_cn))}</strong></li>
                    <li><span>出门与鞋子：</span>{_esc('、'.join(ln.starting_items_cn) or '常规')}（前8m补给 <b>{ln.regen_items_bought_8m}</b> 件 · 草鞋 <b>{boots_s}</b> · 升级鞋 <b>{_esc(up_boots_s)}</b>）</li>
                    <li><span>控线与资源：</span>前3m30s封/反野真眼 <b>{'有' if ln.camp_block_or_unblock_sentry_3m else '无'}</b> · 拉野 <b>{ln.pull_events_count}次</b> · 勾兵/断兵 <b>{ln.wave_drag_events_count}次</b> · 控莲花 <b>{ln.lotus_used_count}颗</b></li>
                    <li><span>走位热区：</span>{dwell_s}</li>
                    <li><span>换血与经济差：</span>输出（{dmg_out}）| 承伤（{dmg_in}）| 6m/10m核心经济差 <b>{ln.core_gold_diff_6m} / {ln.core_gold_diff_10m}</b> | 10m等级 <b>Lv.{ln.level_at_10m}</b>（正反补 {ln.lh_at_10}/{ln.dn_at_10}，死 {ln.deaths_before_10m} 次）</li>
                  </ul>
                </div>
                """

            rot_card = ""
            if rot:
                runes_s = "、".join(f"{fmt_clock(r['time_sec'])} {_esc(r['rune_cn'])}" for r in rot.river_runes_12m) or "无河道符拾取"
                wis_s = "、".join(fmt_clock(t) for t in rot.wisdom_runes_claimed_sec) or ("队友已控下" if rot.team_secured_7m_wisdom else "7m未控下")
                rot_card = f"""
                <div class="stage-box">
                  <h4>02 · 游走期与资源节点 (04:00–14:00)</h4>
                  <ul class="stage-list">
                    <li><span>河道神符 (≤12m)：</span>{runes_s}</li>
                    <li><span>智慧神符 (7m/14m)：</span>个人拾取 <b>{wis_s}</b> · 团队7m <b>{'✅拿下' if rot.team_secured_7m_wisdom else '❌丢失'}</b> · 团队14m <b>{'✅拿下' if rot.team_secured_14m_wisdom else '未记录'}</b></li>
                    <li><span>跨路与视野机关：</span>双生门传送 <b>{rot.twin_gate_uses}次</b> · 占领侦查灯台 <b>{rot.watcher_captures}次</b> · 全场TP <b>{rot.tp_uses_total}次</b></li>
                    <li><span>顺路囤野：</span>共囤野 <b>{rot.total_stacks}组</b>（触发分钟：{_esc(rot.stack_minutes or '无')}）</li>
                  </ul>
                </div>
                """

            mid_s = [s for s in fb.minute_slices if 10 <= s.minute <= 25]
            fight_m = sum(1 for s in mid_s if s.activity == "FIGHT")
            farm_m = sum(1 for s in mid_s if s.activity == "FARM_WAVE")
            idle_m = sum(1 for s in mid_s if s.activity == "IDLE_WANDER")
            mid_card = f"""
            <div class="stage-box">
              <h4>03 · 中期 10–25 分钟时间分配与节奏</h4>
              <ul class="stage-list">
                <li><span>活跃交火时长：</span><b>{fight_m} 分钟</b>（参战率 {fb.kill_participation*100:.1f}% · 伤害占比 {fb.damage_share*100:.1f}%）</li>
                <li><span>安全收线抠钱：</span><b>{farm_m} 分钟</b>（全场 GPM/XPM <b>{fb.gold_per_min}/{fb.xp_per_min}</b>）</li>
                <li><span>无效闲逛空窗：</span><b class="{'bad' if idle_m >= 4 else 'good'}">{idle_m} 分钟</b> · 个人主动开雾 <b>{fb.smoke_uses} 次</b></li>
                <li><span>关键装备节奏：</span>{' → '.join(f"<b>{_esc(kt['item_cn'])}</b>({fmt_clock(kt['time_sec'])})" for kt in fb.key_item_timings) or '无核心大件记录'}</li>
              </ul>
            </div>
            """

            tf_rows = "".join(
                f"<tr><td><b>#{tf.index}</b></td><td>{fmt_clock(tf.start_sec)}–{fmt_clock(tf.end_sec)}</td>"
                f"<td><span class='state-pill state-{tf.macro_state.lower()}'>{tf.macro_state}</span> ({tf.our_gold_adv_before:+d})</td>"
                f"<td><b>{tf.our_participants}v{tf.enemy_participants}</b></td>"
                f"<td class='{'bad' if tf.player_died_first_on_team else ('good' if not tf.player_died else '')}'>"
                f"{'⚠️ 己方首死' if tf.player_died_first_on_team else ('阵亡' if tf.player_died else '✅ 存活')}</td>"
                f"<td>技能 {sum(tf.player_spells_cast.values())} 次 · 物品: {_esc('、'.join(f'{get_item_cn(k)}×{v}' for k, v in list(tf.player_items_used.items())[:3]) or '无')} · 伤害 {tf.player_damage}</td>"
                f"<td class='{'good' if tf.won_fight else 'bad'}'>{tf.our_deaths}:{tf.enemy_deaths} ({tf.our_gold_swing:+d})</td>"
                f"<td>{_esc('、'.join(tf.objectives_converted_65s) or '—')}</td></tr>"
                for tf in fb.teamfights
            )

            death_rows = "".join(
                f"<tr><td><b>{fmt_clock(d.time_sec)}</b></td><td>{_esc(d.killer_cn)}</td>"
                f"<td>{d.macro_state}{' · 外塔全掉' if d.all_t1_fallen else ''}</td>"
                f"<td>{'⚠️ 团战己方首死' if d.first_allied_death_in_fight else ('大团战阵亡' if d.in_teamfight else '团战外单抓/遭遇')}</td>"
                f"<td class='{'bad' if d.warding_within_20s_before else ''}'>{'⚠️ 是 (≤20s刚做眼)' if d.warding_within_20s_before else '否'}</td>"
                f"<td class='{'bad' if d.unused_owned_save_items_cn else ''}'>{_esc('、'.join(d.unused_owned_save_items_cn) or '—')}</td>"
                f"<td class='{'bad' if d.isolated_no_ally_1800 is True else ''}'>{'⚠️ 1800码孤立' if d.isolated_no_ally_1800 is True else ('有友军掩护' if d.isolated_no_ally_1800 is False else '—')}</td>"
                f"<td class='{'good' if d.traded_within_12s else 'bad'}'>{'✅ 有交换' if d.traded_within_12s else '❌ 白给'}</td></tr>"
                for d in fb.deaths_list
            )

            obs_wards = [w for w in fb.wards if w.ward_type == "observer"]
            obs_rows = "".join(
                f"<tr><td><b>{fmt_clock(w.placed_sec)}</b></td><td>{_esc(w.zone_cn)}</td>"
                f"<td>{'固定高台眼' if w.is_cliff_pillar else '非标草丛/路灯眼'}</td>"
                f"<td>{w.macro_state}{' (暗图)' if w.all_t1_fallen else ''}</td>"
                f"<td>{'✅ 借雾落眼' if w.placed_near_smoke else '—'}</td>"
                f"<td><b>{w.lifespan_sec if w.lifespan_sec is not None else '-'} s</b> / 360s</td>"
                f"<td class='{'bad' if w.was_dewarded_early else 'good'}'>{'⚠️ 被【' + _esc(w.destroyed_by_cn) + '】早反' if w.was_dewarded_early else '✅ 自然到期/高存活'}</td></tr>"
                for w in obs_wards
            )

            process_sections_html = f"""
            <section class="card">
              <div class="rv-visuals standalone-visuals">
                <div class="rv-map-col">
                  <div class="map-card-title">Dota 2 真实地形战术标注图</div>
                  {minimap_svg}
                </div>
                <div class="rv-curve-col">
                  {macro_svg}
                  {self._render_quick_metrics_strip(fb)}
                </div>
              </div>
              <div class="stage-grid-3">
                {laning_card}
                {rot_card}
                {mid_card}
              </div>
            </section>

            <section class="card">
              <div class="section-head-flex">
                <h3>二、 六阶段逐帧审计明细表</h3>
                <div class="subtab-bar">
                  <button type="button" class="subtab-btn active" onclick="switchAuditTab('all', this)">全部展开</button>
                  <button type="button" class="subtab-btn" onclick="switchAuditTab('tf', this)">逐波大团战 ({len(fb.teamfights)}波)</button>
                  <button type="button" class="subtab-btn" onclick="switchAuditTab('deaths', this)">阵亡五维审计 ({len(fb.deaths_list)}次)</button>
                  <button type="button" class="subtab-btn" onclick="switchAuditTab('wards', this)">假眼生命周期 ({len(obs_wards)}颗)</button>
                </div>
              </div>

              <div id="audit-tf" class="audit-pane">
                <h4 class="table-sec-title">04 · 逐波大团战完整过程审计（几打几 / 首死 / 技能物品 / 战后65s推塔拿盾）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>波次</th><th>时间窗</th><th>开团局势</th><th>参战人数</th><th>你的存活</th><th>技能/物品/输出</th><th>阵亡交换(经济)</th><th>战后65s地图转化</th></tr></thead>
                    <tbody>{tf_rows}</tbody>
                  </table>
                </div>
              </div>

              <div id="audit-deaths" class="audit-pane">
                <h4 class="table-sec-title">05 · 每次阵亡五维环境审计（暗图做眼 · 未按保命装 · 1800码孤立度 · ±12s换命）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>时间</th><th>击杀者</th><th>当时局势</th><th>场景归类</th><th>死前20s做眼?</th><th>未按出保命装</th><th>.dem友军距离</th><th>±12s换命结果</th></tr></thead>
                    <tbody>{death_rows}</tbody>
                  </table>
                </div>
              </div>

              <div id="audit-wards" class="audit-pane">
                <h4 class="table-sec-title">06 · 假眼全生命周期审计（共插假眼 {len(obs_wards)} 颗 · 真眼 {fb.sen_placed or 0} 颗 · 反眼 {fb.obs_killed or 0} 颗）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>插眼时间</th><th>地图区域</th><th>点位类型</th><th>局势背景</th><th>开雾掩护</th><th>存活时长</th><th>结局状态</th></tr></thead>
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
<title>Match {fb.match_id} 深度战术复盘 — {_esc(fb.hero_cn)}</title>
<style>
  {SHARED_V2_REVIEW_CSS}
  .standalone-topbar {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:16px; }}
  .back-pill {{ display:inline-flex; align-items:center; gap:6px; background:#ffffff; border:1px solid #cbd5e1; color:#1e293b; padding:7px 14px; border-radius:999px; font-size:13px; font-weight:600; text-decoration:none; box-shadow:0 1px 2px rgba(15,23,42,0.04); }}
  .back-pill:hover {{ border-color:#2563eb; color:#2563eb; background:#eff6ff; }}
  .hero-banner-card {{ background:linear-gradient(135deg, {'#ecfdf5 0%, #ffffff 55%' if fb.win else '#fff1f2 0%, #ffffff 55%'}); border:1px solid {'#a7f3d0' if fb.win else '#fecdd3'}; border-left:6px solid {'#10b981' if fb.win else '#f43f5e'}; border-radius:16px; padding:20px 22px; margin-bottom:18px; box-shadow:0 4px 18px -4px rgba(15,23,42,0.05); }}
  .standalone-visuals {{ grid-template-columns:310px 1fr; }}
  .standalone-visuals .minimap-svg {{ max-width:305px; }}
  .stage-grid-3 {{ display:grid; grid-template-columns:repeat(3, 1fr); gap:14px; margin-top:16px; }}
  .stage-box {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:12px; padding:14px 16px; }}
  .stage-box h4 {{ margin:0 0 10px; font-size:14px; color:#0f172a; border-bottom:1px solid #e2e8f0; padding-bottom:7px; }}
  .stage-list {{ margin:0; padding-left:16px; font-size:12.5px; color:#334155; display:flex; flex-direction:column; gap:6px; }}
  .stage-list span {{ color:#64748b; }}
  .section-head-flex {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:12px; }}
  .section-head-flex h3 {{ margin:0; }}
  .subtab-bar {{ display:flex; gap:6px; flex-wrap:wrap; }}
  .subtab-btn {{ background:#f1f5f9; border:1px solid #cbd5e1; color:#475569; padding:6px 12px; border-radius:8px; font-size:12.5px; font-weight:600; cursor:pointer; }}
  .subtab-btn.active, .subtab-btn:hover {{ background:#2563eb; border-color:#2563eb; color:#ffffff; }}
  .table-sec-title {{ margin:18px 0 8px; font-size:14px; color:#0f172a; }}
  @media (max-width:960px) {{ .stage-grid-3, .standalone-visuals {{ grid-template-columns:1fr !important; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="standalone-topbar">
    <a href="../latest_dashboard.html" class="back-pill">← 返回个人长期总仪表盘</a>
    <span style="font-size:12.5px;color:#64748b;">数据等级：<strong>{_esc(tier_desc)}</strong></span>
  </div>

  <div class="hero-banner-card">
    <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px;align-items:center;">
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px;">
          <span class="{badge_cls}">{badge_txt}</span>
          <h1 style="margin:0;font-size:22px;color:#0f172a;">{_esc(fb.hero_cn)} · {fb.detected_role}号位</h1>
          <span class="tag">{_esc(archetype_tag)}</span>
        </div>
        <div style="font-size:13px;color:#475569;">
          Match <code>#{fb.match_id}</code> · {_esc(fb.match_date)} · 时长 <b>{dur_min} 分钟</b> · {_esc(fb.queue_label)}{_esc(league_txt)} · 版本 {_esc(fb.patch_name)}
        </div>
      </div>
      <div class="kda-cluster" style="text-align:right;">
        <div style="font-size:18px;font-weight:800;color:#0f172a;">KDA {fb.kills} / {fb.deaths} / {fb.assists} <span style="font-size:13px;font-weight:600;color:#2563eb;">({fb.kda_ratio})</span></div>
        <div style="font-size:12.5px;color:#475569;">参战率 <b>{fb.kill_participation*100:.1f}%</b> · GPM/XPM <b>{fb.gold_per_min}/{fb.xp_per_min}</b> · 伤害占比 <b>{fb.damage_share*100:.1f}%</b></div>
      </div>
    </div>
    <div style="margin-top:12px;padding-top:12px;border-top:1px dashed #cbd5e1;display:flex;flex-wrap:wrap;gap:8px;align-items:center;">
      <span style="font-size:12px;color:#64748b;font-weight:600;">七维过程评分：</span>
      {_render_phase_chips(report.phase_scores)}
    </div>
  </div>

  {process_sections_html}

  <section class="card">
    <h3 style="margin-top:0;">一、 本局全量优缺点双向诊断（共 {len(report.strengths)} 项高光 + {len(report.weaknesses)} 项改进）</h3>
    <div class="dual-findings-grid">
      <div>
        <h4 class="col-heading good-heading">✅ 做得好的地方（继续保持 · 共 {len(report.strengths)} 项）</h4>
        {all_strengths_html}
      </div>
      <div>
        <h4 class="col-heading warn-heading">🔧 需要重点改进的不足（因果链 + 下把微习惯 · 共 {len(report.weaknesses)} 项）</h4>
        {all_weaknesses_html}
      </div>
    </div>
  </section>
</div>
<script>
function switchAuditTab(mode, btn) {{
  document.querySelectorAll('.subtab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  const panes = {{ tf: document.getElementById('audit-tf'), deaths: document.getElementById('audit-deaths'), wards: document.getElementById('audit-wards') }};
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
    ) -> Dict[str, str]:
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        ensure_minimap_asset(od.parent)

        md_txt = self.assemble_markdown(fb, report, archetype_tag=archetype_tag)
        standalone_html = self.assemble_standalone_html_page(fb, report, archetype_tag=archetype_tag)

        md_path = od / f"match_{fb.match_id}.md"
        html_path = od / f"match_{fb.match_id}.html"
        md_path.write_text(md_txt, encoding="utf-8")
        html_path.write_text(standalone_html, encoding="utf-8")
        return {"md": str(md_path), "html": str(html_path)}


SHARED_V2_REVIEW_CSS = """
  * { box-sizing:border-box; }
  body { margin:0; font-family:-apple-system,BlinkMacSystemFont,"Inter","Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif; background:radial-gradient(1200px 420px at 12% -5%, rgba(37,99,235,0.07), transparent), radial-gradient(900px 360px at 88% 0%, rgba(16,185,129,0.06), transparent), #f4f7fb; color:#0f172a; line-height:1.58; font-variant-numeric:tabular-nums; }
  .wrap, .container { max-width:1300px; margin:0 auto; padding:24px 18px 64px; }
  a { color:#2563eb; text-decoration:none; }
  code { background:#f1f5f9; border:1px solid #e2e8f0; padding:1px 6px; border-radius:5px; font-size:12px; color:#334155; }

  /* Generic Light Studio Cards */
  .card { background:#ffffff; border:1px solid #e2e8f0; border-radius:16px; padding:20px 22px; margin-bottom:18px; box-shadow:0 1px 3px rgba(15,23,42,0.03), 0 8px 24px -6px rgba(15,23,42,0.05); }
  .card h3 { margin:0 0 14px; font-size:16.5px; color:#0f172a; letter-spacing:-0.01em; }

  /* Badges & Tags */
  .tag { display:inline-block; background:#eff6ff; color:#1d4ed8; border:1px solid #bfdbfe; padding:2px 9px; border-radius:999px; font-size:11.5px; font-weight:600; }
  .tier-tag { display:inline-block; background:#eef2ff; color:#4338ca; border:1px solid #c7d2fe; padding:2px 9px; border-radius:999px; font-size:11.5px; font-weight:600; }
  .win-badge { display:inline-block; background:#ecfdf5; color:#047857; border:1px solid #a7f3d0; padding:2px 9px; border-radius:6px; font-size:12px; font-weight:700; }
  .loss-badge { display:inline-block; background:#fff1f2; color:#be123c; border:1px solid #fecdd3; padding:2px 9px; border-radius:6px; font-size:12px; font-weight:700; }

  /* Collapsible Match Dossier Card (Dashboard Tab 1) */
  .match-dossier-card { background:#ffffff; border:1px solid #dce3ee; border-radius:16px; margin-bottom:18px; overflow:hidden; box-shadow:0 2px 6px rgba(15,23,42,0.03), 0 10px 26px -8px rgba(15,23,42,0.06); transition:box-shadow 0.18s ease, border-color 0.18s ease; }
  .match-dossier-card:hover { box-shadow:0 4px 12px rgba(15,23,42,0.06), 0 16px 32px -8px rgba(15,23,42,0.09); border-color:#cbd5e1; }
  .match-dossier-card.is-win { border-left:6px solid #10b981; }
  .match-dossier-card.is-loss { border-left:6px solid #f43f5e; }

  .rv-summary-clickable { padding:18px 22px; cursor:pointer; user-select:none; transition:background 0.15s ease; }
  .match-dossier-card.is-win .rv-summary-clickable { background:linear-gradient(90deg, rgba(236,253,245,0.65) 0%, #ffffff 38%); }
  .match-dossier-card.is-loss .rv-summary-clickable { background:linear-gradient(90deg, rgba(255,241,242,0.65) 0%, #ffffff 38%); }
  .rv-summary-clickable:hover { background:#f8fafc !important; }

  .rv-top-row { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:14px; }
  .rv-identity { display:flex; align-items:center; gap:14px; min-width:0; }
  .case-num { width:44px; height:44px; border-radius:12px; display:flex; align-items:center; justify-content:center; font-weight:800; font-size:15px; flex-shrink:0; }
  .is-win .case-num { background:#d1fae5; color:#065f46; border:1px solid #a7f3d0; }
  .is-loss .case-num { background:#ffe4e6; color:#9f1239; border:1px solid #fecdd3; }

  .rv-title-line { display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:4px; }
  .hero-title { font-size:17px; color:#0f172a; font-weight:800; }
  .rv-meta-line { font-size:12.5px; color:#64748b; }

  .rv-right-controls { display:flex; align-items:center; flex-wrap:wrap; gap:14px; }
  .kda-cluster { display:flex; flex-direction:column; align-items:flex-end; }
  .kda-main { font-size:14.5px; color:#0f172a; }
  .kda-main b { font-weight:800; color:#1e40af; }
  .kda-sub { font-size:12px; color:#64748b; }

  .action-cluster { display:flex; align-items:center; gap:8px; }
  .btn-expand-toggle { background:#f1f5f9; border:1px solid #cbd5e1; color:#1e293b; padding:7px 13px; border-radius:9px; font-size:12.5px; font-weight:700; cursor:pointer; transition:all 0.15s; }
  .match-dossier-card.expanded .btn-expand-toggle, .btn-expand-toggle:hover { background:#e0e7ff; border-color:#818cf8; color:#312e81; }
  .btn-standalone { display:inline-flex; align-items:center; background:#2563eb; color:#ffffff !important; padding:7px 13px; border-radius:9px; font-size:12.5px; font-weight:700; box-shadow:0 1px 2px rgba(37,99,235,0.25); transition:background 0.15s; }
  .btn-standalone:hover { background:#1d4ed8; }

  /* Always-Visible Executive Digest Strip */
  .rv-digest-strip { margin-top:13px; padding-top:12px; border-top:1px dashed #e2e8f0; display:flex; flex-direction:column; gap:9px; }
  .phase-chips-wrap { display:flex; flex-wrap:wrap; gap:6px; }
  .score-chip { display:inline-flex; align-items:center; gap:4px; padding:3px 9px; border-radius:7px; font-size:12px; font-weight:500; border:1px solid transparent; }
  .sc-good { background:#ecfdf5; color:#065f46; border-color:#a7f3d0; }
  .sc-good b { color:#047857; }
  .sc-mid { background:#eff6ff; color:#1e40af; border-color:#bfdbfe; }
  .sc-mid b { color:#1d4ed8; }
  .sc-warn { background:#fff1f2; color:#9f1239; border-color:#fecdd3; }
  .sc-warn b { color:#be123c; }
  .sc-neutral { background:#f8fafc; color:#64748b; border-color:#e2e8f0; }

  .one-line-takeaways { display:grid; grid-template-columns:1fr 1fr; gap:10px; font-size:12.5px; }
  .tk-item { white-space:nowrap; overflow:hidden; text-overflow:ellipsis; padding:5px 10px; border-radius:8px; }
  .tk-good { background:#f0fdf4; color:#166534; border:1px solid #dcfce7; }
  .tk-bad { background:#fffbeb; color:#92400e; border:1px solid #fef3c7; }

  /* Expandable Body */
  .rv-expand-body { display:none; padding:18px 22px 20px; border-top:1px solid #e2e8f0; background:#fafcff; }
  .match-dossier-card.expanded .rv-expand-body { display:block; }

  .rv-visuals { display:grid; grid-template-columns:280px 1fr; gap:18px; align-items:start; background:#ffffff; border:1px solid #e2e8f0; padding:15px; border-radius:14px; margin-bottom:16px; }
  .map-card-title { font-size:12px; font-weight:700; color:#475569; text-align:center; margin-bottom:6px; }
  .minimap-svg { width:100%; max-width:268px; display:block; margin:0 auto; }
  .line-svg { width:100%; height:auto; display:block; }
  .chart-header { display:flex; justify-content:space-between; align-items:center; font-size:13px; margin-bottom:6px; color:#334155; }
  .chart-header small { color:#64748b; font-size:12px; }

  .match-ribbon-box { margin-top:10px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:10px; padding:10px 12px; font-size:12.5px; display:flex; flex-direction:column; gap:8px; }
  .lineup-row { display:flex; flex-wrap:wrap; gap:14px; color:#334155; }
  .side-pill { display:inline-block; padding:1px 7px; border-radius:5px; font-size:11px; font-weight:700; margin-right:5px; }
  .ally-pill { background:#dcfce7; color:#166534; }
  .enemy-pill { background:#ffe4e6; color:#9f1239; }
  .timings-row { display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
  .ribbon-label { color:#64748b; font-weight:600; }
  .ribbon-sep { color:#cbd5e1; margin:0 3px; }
  .item-pill { background:#ffffff; border:1px solid #cbd5e1; color:#1e293b; padding:2px 8px; border-radius:6px; font-size:11.5px; }
  .item-pill b { color:#2563eb; }
  .micro-stat { background:#eef2ff; color:#3730a3; padding:2px 8px; border-radius:6px; font-size:11.5px; }

  /* Findings Boxes */
  .dual-findings-grid { display:grid; grid-template-columns:1fr 1.12fr; gap:16px; }
  .col-heading { margin:0 0 10px; font-size:14px; padding-bottom:6px; border-bottom:2px solid #e2e8f0; }
  .good-heading { color:#065f46; border-bottom-color:#6ee7b7; }
  .warn-heading { color:#9a3412; border-bottom-color:#fdba74; }

  .finding-box { padding:12px 14px; border-radius:11px; margin-bottom:10px; font-size:12.8px; background:#ffffff; border:1px solid #e2e8f0; box-shadow:0 1px 2px rgba(15,23,42,0.02); }
  .strength-box { border-left:4px solid #10b981; }
  .weakness-box { border-left:4px solid #f59e0b; }
  .fb-title { margin-bottom:6px; color:#0f172a; line-height:1.45; }
  .fb-phase { display:inline-block; background:#f1f5f9; color:#475569; font-size:11px; font-weight:700; padding:1px 6px; border-radius:4px; margin-right:4px; }
  .fb-title small { color:#64748b; }
  .fb-ev { color:#334155; margin-bottom:4px; }
  .fb-why { color:#1d4ed8; margin-bottom:4px; }
  .fb-keep { color:#047857; }
  .fb-adv { color:#b45309; margin-bottom:5px; }
  .fb-drill { color:#065f46; background:#ecfdf5; border:1px solid #a7f3d0; padding:5px 9px; border-radius:7px; margin-top:5px; }

  .rv-card-footer { margin-top:14px; padding:12px 16px; background:#eff6ff; border:1px solid #bfdbfe; border-radius:11px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; }
  .footer-meta { font-size:12.5px; color:#1e3a8a; }
  .btn-standalone-primary { background:#2563eb; color:#ffffff !important; padding:8px 16px; border-radius:9px; font-size:13px; font-weight:700; box-shadow:0 2px 6px rgba(37,99,235,0.25); }
  .btn-standalone-primary:hover { background:#1d4ed8; }

  /* Tables */
  .table-scroll { overflow-x:auto; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; margin-bottom:8px; }
  th, td { padding:9px 10px; text-align:left; border-bottom:1px solid #e2e8f0; }
  th { background:#f8fafc; color:#475569; font-weight:700; font-size:12px; }
  tbody tr:hover { background:#f8fafc; }
  .good { color:#059669; font-weight:700; }
  .bad { color:#dc2626; font-weight:700; }
  .state-pill { display:inline-block; padding:1px 6px; border-radius:4px; font-size:11px; font-weight:700; }
  .state-ahead { background:#dcfce7; color:#166534; }
  .state-even { background:#e0f2fe; color:#075985; }
  .state-deficit { background:#ffe4e6; color:#9f1239; }
  .muted-note { color:#64748b; font-size:12.5px; padding:8px; }

  @media (max-width:900px) {
    .rv-visuals, .dual-findings-grid, .one-line-takeaways { grid-template-columns:1fr !important; }
    .kda-cluster { align-items:flex-start; }
  }
"""
