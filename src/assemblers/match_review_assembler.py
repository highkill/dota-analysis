"""Single-Match Deep Tactical Review Assembler (Module 4 `src/assemblers/match_review_assembler.py`).
Editorial Daylight Studio Edition (Linear / Stratz Pro inspired):
  - Authentic Dota 2 hero portraits, 5v5 mini-avatar lineups, and visual item progression timelines
  - Clean 4-column aligned Swiss-grid collapsible Match Rows (zero rainbow pill clutter)
  - Interactive layer-toggleable real-terrain 7.42 minimap + dual-clipped smooth spline economy curve
"""

from __future__ import annotations

import html
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from src.assemblers.asset_manager import AssetManager, MASTER_ASSETS_DIR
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
        """Render an editorial 4-column Swiss-grid collapsible Match Row for the Dashboard."""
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

        strengths_digest = self._render_findings_list_html(report.strengths, is_strength=True, max_items=3)
        weaknesses_digest = self._render_findings_list_html(report.weaknesses, is_strength=False, max_items=3)

        jump_btn_top = (
            f'<a href="{_esc(standalone_link)}" class="btn-jump" onclick="event.stopPropagation()">完整复盘 ↗</a>'
            if standalone_link
            else ""
        )

        obs_cnt = sum(1 for w in fb.wards if w.ward_type == "observer")
        footer_cta = ""
        if standalone_link:
            footer_cta = f"""
            <div class="dossier-footer-bar">
              <span>本局完整档案含 <b>{len(report.strengths)}</b> 项优势 · <b>{len(report.weaknesses)}</b> 项因果复盘 · <b>{len(fb.teamfights)}</b> 波团战 · <b>{len(fb.deaths_list)}</b> 次阵亡五维审计 · <b>{obs_cnt}</b> 颗假眼追踪</span>
              <a href="{_esc(standalone_link)}" class="footer-jump-link">阅读完整六阶段单局报告 →</a>
            </div>
            """

        exp_cls = "expanded" if default_expanded else ""
        btn_label = "收起 ▴" if default_expanded else "展开 ▾"
        death_cls = " class='bad'" if fb.deaths >= 10 else ""

        return f"""
        <article class="match-dossier-card {res_cls} {exp_cls}" data-result="{'win' if fb.win else 'loss'}">
          <div class="md-summary-grid" onclick="toggleMatchCard(this)" role="button" tabindex="0">
            <!-- Col 1: Hero Portrait & Match Identity -->
            <div class="md-col-hero">
              <div class="portrait-wrap">
                {portrait_html}
                <span class="role-chip">Pos {fb.detected_role}</span>
              </div>
              <div class="hero-meta-stack">
                <div class="hm-row1">
                  <strong class="hm-name">{_esc(fb.hero_cn)}</strong>
                  <span class="{badge_cls}">{badge_txt}</span>
                  <span class="hm-dur">{dur_min}m</span>
                </div>
                <div class="hm-archetype">{_esc(archetype_tag)}</div>
                <div class="hm-sub">{_esc(queue_disp)} · {short_date} · <em>{tier_short}</em></div>
              </div>
            </div>

            <!-- Col 2: Tabular KDA & 5v5 Hero Mini-Avatars -->
            <div class="md-col-kda">
              <div class="kda-numbers">
                <span>{fb.kills}</span><i>/</i><span{death_cls}>{fb.deaths}</span><i>/</i><span>{fb.assists}</span>
                <small>{fb.kda_ratio} KDA</small>
              </div>
              <div class="kda-metrics">参战 {fb.kill_participation*100:.0f}% · GPM {fb.gold_per_min}</div>
              {lineup_avatars_html}
            </div>

            <!-- Col 3: 7-Phase Mini Progress Bars + Clean 2-Line Executive Takeaway -->
            <div class="md-col-scores">
              {phase_bars_html}
              <div class="digest-lines">
                <div class="dl-row"><i class="dot dot-emerald"></i><span>{_esc(top_strength)}</span></div>
                <div class="dl-row"><i class="dot dot-amber"></i><span>{_esc(top_weakness)}</span></div>
              </div>
            </div>

            <!-- Col 4: Actions -->
            <div class="md-col-actions">
              <button type="button" class="btn-expand-toggle">{btn_label}</button>
              {jump_btn_top}
            </div>
          </div>

          <div class="rv-expand-body">
            {visuals_html}
            <div class="dual-findings-grid">
              <div>
                <div class="col-section-head"><i class="dot dot-emerald"></i>值得继续保持的高光表现 <span>Top {min(3, len(report.strengths))} / {len(report.strengths)}</span></div>
                {strengths_digest}
              </div>
              <div>
                <div class="col-section-head"><i class="dot dot-amber"></i>关键失误因果链与下把微习惯 <span>Top {min(3, len(report.weaknesses))} / {len(report.weaknesses)}</span></div>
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
        asset_mgr: Optional[AssetManager] = None,
    ) -> str:
        """Render the complete, editorial standalone Match Tactical Dossier HTML (`reports/matches/match_<id>.html`)."""
        ok, errs = self.verifier.verify_report(fb, report)
        if not ok:
            raise ValueError(f"Match {fb.match_id} 防幻觉事实校验未通过: {errs}")

        am = asset_mgr or AssetManager(allow_download=False)
        badge_cls = "res-pill pill-win" if fb.win else "res-pill pill-loss"
        badge_txt = "胜利" if fb.win else "失利"
        dur_min = round(fb.duration_sec / 60.0, 1)
        tier_desc = TIER_BADGE_CN.get(fb.data_tier, fb.data_tier)
        league_txt = f" · {fb.league_name}" if fb.league_name else ""

        hero_img = am.hero_portrait_href(hero_id=fb.hero_id, hero_cn=fb.hero_cn, rel_prefix="../assets")
        hero_portrait_html = (
            f'<img src="{_esc(hero_img)}" alt="{_esc(fb.hero_cn)}" class="sp-hero-img"/>'
            if hero_img
            else ""
        )
        lineup_html = self._render_lineup_mini_avatars(fb, am, rel_prefix="../assets")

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
                dwell_s = " · ".join(f"{k} <b>{v}%</b>" for k, v in list(ln.zone_dwell_pct.items())[:3]) or "-"
                dmg_out = "、".join(f"{k} <b>{v}</b>" for k, v in ln.damage_dealt_to_lane_enemies.items()) or "无细分"
                dmg_in = "、".join(f"{k} <b>{v}</b>" for k, v in ln.damage_taken_from_lane_enemies.items()) or "无细分"
                boots_s = fmt_clock(ln.boots_time_sec) if ln.boots_time_sec else "-"
                up_boots_s = f"{ln.upgraded_boots_cn} ({fmt_clock(ln.upgraded_boots_sec)})" if ln.upgraded_boots_sec else "未升级"
                laning_card = f"""
                <div class="stage-card">
                  <div class="sc-num">STAGE 01 · 00:00–10:00</div>
                  <h4>对线期全细节</h4>
                  <div class="sc-kv"><span>2v2 对位</span><div><b>{_esc(fb.hero_cn)} + {_esc('/'.join(ln.ally_heroes_cn))}</b> vs <b>{_esc('/'.join(ln.enemy_heroes_cn))}</b></div></div>
                  <div class="sc-kv"><span>出门与鞋</span><div>{_esc('、'.join(ln.starting_items_cn) or '常规')} · 草鞋 <b>{boots_s}</b> · <b>{_esc(up_boots_s)}</b></div></div>
                  <div class="sc-kv"><span>控线动作</span><div>封/反野真眼 <b>{'有' if ln.camp_block_or_unblock_sentry_3m else '无'}</b> · 拉野 <b>{ln.pull_events_count}</b> · 勾兵 <b>{ln.wave_drag_events_count}</b> · 莲花 <b>{ln.lotus_used_count}颗</b></div></div>
                  <div class="sc-kv"><span>热区驻留</span><div>{dwell_s}</div></div>
                  <div class="sc-kv"><span>换血结果</span><div>打伤({dmg_out}) / 承伤({dmg_in}) · 10m核心差 <b>{ln.core_gold_diff_10m}</b> · <b>Lv.{ln.level_at_10m}</b> (死{ln.deaths_before_10m}次)</div></div>
                </div>
                """

            rot_card = ""
            if rot:
                runes_s = "、".join(f"{fmt_clock(r['time_sec'])} {_esc(r['rune_cn'])}" for r in rot.river_runes_12m) or "无河道符拾取"
                wis_s = "、".join(fmt_clock(t) for t in rot.wisdom_runes_claimed_sec) or ("队友已控" if rot.team_secured_7m_wisdom else "未控下")
                rot_card = f"""
                <div class="stage-card">
                  <div class="sc-num">STAGE 02 · 04:00–14:00</div>
                  <h4>游走与资源节点</h4>
                  <div class="sc-kv"><span>河道控符</span><div>{runes_s}</div></div>
                  <div class="sc-kv"><span>智慧神符</span><div>个人 <b>{wis_s}</b> · 团队7m <b>{'拿下' if rot.team_secured_7m_wisdom else '丢失'}</b> · 14m <b>{'拿下' if rot.team_secured_14m_wisdom else '未记录'}</b></div></div>
                  <div class="sc-kv"><span>跨路机动</span><div>双生门 <b>{rot.twin_gate_uses}次</b> · 占领灯台 <b>{rot.watcher_captures}次</b> · 全场TP <b>{rot.tp_uses_total}次</b></div></div>
                  <div class="sc-kv"><span>顺路囤野</span><div>共囤野 <b>{rot.total_stacks} 组</b>（分钟：{_esc(rot.stack_minutes or '无')}）</div></div>
                </div>
                """

            mid_s = [s for s in fb.minute_slices if 10 <= s.minute <= 25]
            fight_m = sum(1 for s in mid_s if s.activity == "FIGHT")
            farm_m = sum(1 for s in mid_s if s.activity == "FARM_WAVE")
            idle_m = sum(1 for s in mid_s if s.activity == "IDLE_WANDER")
            mid_card = f"""
            <div class="stage-card">
              <div class="sc-num">STAGE 03 · 10:00–25:00</div>
              <h4>中期时间分配与成型节奏</h4>
              <div class="sc-kv"><span>交火参战</span><div>活跃交战 <b>{fight_m} 分钟</b> · 参战率 <b>{fb.kill_participation*100:.1f}%</b> · 伤害占比 <b>{fb.damage_share*100:.1f}%</b></div></div>
              <div class="sc-kv"><span>收线补发育</span><div>安全抠钱 <b>{farm_m} 分钟</b> · 全场 GPM/XPM <b>{fb.gold_per_min} / {fb.xp_per_min}</b></div></div>
              <div class="sc-kv"><span>空窗与开雾</span><div>闲逛空窗 <b class="{'bad' if idle_m >= 4 else 'good'}">{idle_m} 分钟</b> · 个人主动买雾施放 <b>{fb.smoke_uses} 次</b></div></div>
              <div class="sc-kv"><span>总财产/控制</span><div>净资产 <b>{fb.net_worth}</b> · 控制时长 <b>{fb.stuns_sec:.1f} 秒</b></div></div>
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

            process_sections_html = f"""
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

            <div class="stage-grid-3">
              {laning_card}
              {rot_card}
              {mid_card}
            </div>

            <section class="surface-card">
              <div class="section-head-flex">
                <div>
                  <h3 style="margin:0;">逐帧过程审计明细表</h3>
                  <p class="sec-sub">按团战波次、每次阵亡五维环境与假眼全生命周期拆解</p>
                </div>
                <div class="seg-control">
                  <button type="button" class="seg-btn active" onclick="switchAuditTab('all', this)">全部视图</button>
                  <button type="button" class="seg-btn" onclick="switchAuditTab('tf', this)">大团战 ({len(fb.teamfights)})</button>
                  <button type="button" class="seg-btn" onclick="switchAuditTab('deaths', this)">阵亡审计 ({len(fb.deaths_list)})</button>
                  <button type="button" class="seg-btn" onclick="switchAuditTab('wards', this)">假眼寿命 ({len(obs_wards)})</button>
                </div>
              </div>

              <div id="audit-tf" class="audit-pane">
                <h4 class="table-sec-title">04 · 逐波大团战审计（参战人数比 · 首死 · 技能物品 · 战后65s地图转化）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>波次</th><th>时间窗</th><th>开团局势</th><th>人数比</th><th>你的存活</th><th>技能 / 物品 / 输出</th><th>交换结果</th><th>战后65s拿塔控盾</th></tr></thead>
                    <tbody>{tf_rows}</tbody>
                  </table>
                </div>
              </div>

              <div id="audit-deaths" class="audit-pane">
                <h4 class="table-sec-title">05 · 每次阵亡五维环境审计（暗图做眼 · 未按保命装 · 1800码孤立度 · ±12s换命）</h4>
                <div class="table-scroll">
                  <table>
                    <thead><tr><th>时间</th><th>击杀者</th><th>局势</th><th>场景归类</th><th>死前20s做眼</th><th>未按出保命装</th><th>.dem友军距离</th><th>±12s换命</th></tr></thead>
                    <tbody>{death_rows}</tbody>
                  </table>
                </div>
              </div>

              <div id="audit-wards" class="audit-pane">
                <h4 class="table-sec-title">06 · 假眼全生命周期追踪（假眼 {len(obs_wards)} 颗 · 真眼 {fb.sen_placed or 0} 颗 · 反眼 {fb.obs_killed or 0} 颗）</h4>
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
<title>Match {fb.match_id} 深度战术复盘 — {_esc(fb.hero_cn)}</title>
<style>
  {SHARED_V2_REVIEW_CSS}
  .sp-nav {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:18px; }}
  .back-btn {{ display:inline-flex; align-items:center; gap:6px; background:#ffffff; border:1px solid #e2e8f0; color:#0f172a; padding:8px 16px; border-radius:10px; font-size:13px; font-weight:600; box-shadow:0 1px 2px rgba(15,23,42,0.03); transition:all 0.15s; }}
  .back-btn:hover {{ border-color:#4f46e5; color:#4f46e5; }}
  .sp-header-card {{ background:#ffffff; border:1px solid #e5e9f0; border-radius:18px; padding:22px 26px; margin-bottom:18px; box-shadow:0 1px 2px rgba(15,23,42,0.03), 0 12px 32px -12px rgba(15,23,42,0.06); }}
  .sp-header-top {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:18px; padding-bottom:16px; border-bottom:1px solid #f1f5f9; }}
  .sp-hero-box {{ display:flex; align-items:center; gap:16px; }}
  .sp-hero-img {{ width:96px; height:54px; object-fit:cover; border-radius:12px; box-shadow:0 4px 12px rgba(15,23,42,0.12); }}
  .sp-visual-grid {{ margin-bottom:18px; }}
  .stage-grid-3 {{ display:grid; grid-template-columns:repeat(3, 1fr); gap:16px; margin-bottom:18px; }}
  .stage-card {{ background:#ffffff; border:1px solid #e5e9f0; border-radius:16px; padding:18px 20px; box-shadow:0 1px 2px rgba(15,23,42,0.02); }}
  .sc-num {{ font-size:11px; font-weight:700; letter-spacing:0.06em; color:#6366f1; margin-bottom:4px; }}
  .stage-card h4 {{ margin:0 0 12px; font-size:15px; color:#0f172a; }}
  .sc-kv {{ display:grid; grid-template-columns:64px 1fr; gap:8px; font-size:12.5px; color:#334155; padding:6px 0; border-top:1px solid #f8fafc; }}
  .sc-kv span {{ color:#64748b; font-weight:500; }}
  .section-head-flex {{ display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:14px; }}
  .sec-sub {{ margin:3px 0 0; font-size:12.5px; color:#64748b; }}
  .table-sec-title {{ margin:20px 0 10px; font-size:14px; color:#0f172a; }}
  @media (max-width:980px) {{ .stage-grid-3 {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="sp-nav">
    <a href="../latest_dashboard.html" class="back-btn">← 返回个人长期总仪表盘</a>
    <span style="font-size:12.5px;color:#64748b;">{_esc(tier_desc)}</span>
  </div>

  <header class="sp-header-card">
    <div class="sp-header-top">
      <div class="sp-hero-box">
        {hero_portrait_html}
        <div>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:4px;">
            <h1 style="margin:0;font-size:22px;color:#0f172a;letter-spacing:-0.02em;">{_esc(fb.hero_cn)} · {fb.detected_role}号位</h1>
            <span class="{badge_cls}">{badge_txt}</span>
            <span class="neutral-pill">{_esc(archetype_tag)}</span>
          </div>
          <div style="font-size:13px;color:#64748b;">
            Match #{fb.match_id} · {_esc(fb.match_date)} · {dur_min} 分钟 · {_esc(fb.queue_label)}{_esc(league_txt)} · Patch {_esc(fb.patch_name)}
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

  {process_sections_html}

  <section class="surface-card">
    <div class="section-head-flex">
      <div>
        <h3 style="margin:0;">全量战术优缺点与反事实推演</h3>
        <p class="sec-sub">共识别 {len(report.strengths)} 项高光保持项与 {len(report.weaknesses)} 项因果改进项</p>
      </div>
    </div>
    <div class="dual-findings-grid">
      <div>
        <div class="col-section-head"><i class="dot dot-emerald"></i>做得好的地方（继续保持 · {len(report.strengths)}）</div>
        {all_strengths_html}
      </div>
      <div>
        <div class="col-section-head"><i class="dot dot-amber"></i>需要重点改进的不足（因果链 + 微习惯 · {len(report.weaknesses)}）</div>
        {all_weaknesses_html}
      </div>
    </div>
  </section>
</div>
<script>
{SHARED_MAP_JS}
function switchAuditTab(mode, btn) {{
  document.querySelectorAll('.seg-btn').forEach(b => b.classList.remove('active'));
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
        asset_mgr: Optional[AssetManager] = None,
    ) -> Dict[str, str]:
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        ensure_minimap_asset(od.parent)
        am = asset_mgr or AssetManager(reports_root=od.parent, allow_download=False)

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
  widget.querySelectorAll('.lp-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  widget.querySelectorAll('.mlayer').forEach(g => {
    if (layer === 'all') {
      g.style.display = '';
    } else {
      g.style.display = g.classList.contains('mlayer-' + layer) ? '' : 'none';
    }
  });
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

  /* Architectural White Cards */
  .surface-card, .card {
    background:#ffffff;
    border:1px solid #e5e9f0;
    border-radius:18px;
    padding:22px 24px;
    margin-bottom:18px;
    box-shadow:0 1px 2px rgba(15,23,42,0.02), 0 10px 28px -12px rgba(15,23,42,0.05);
  }
  .card h3, .surface-card h3 { margin:0 0 14px; font-size:16px; font-weight:700; color:#0f172a; letter-spacing:-0.01em; }

  /* Restrained Semantic Pills */
  .res-pill { display:inline-flex; align-items:center; padding:2px 8px; border-radius:6px; font-size:11.5px; font-weight:700; letter-spacing:0.02em; }
  .pill-win { background:#ecfdf5; color:#059669; }
  .pill-loss { background:#fff1f2; color:#e11d48; }
  .neutral-pill, .tag { display:inline-flex; align-items:center; background:#f1f5f9; color:#475569; padding:2px 9px; border-radius:6px; font-size:11.5px; font-weight:600; }
  .tier-tag { display:inline-flex; align-items:center; background:#eef2ff; color:#4f46e5; padding:2px 8px; border-radius:6px; font-size:11px; font-weight:600; }

  /* Segmented Controls */
  .seg-control { display:inline-flex; background:#f1f5f9; padding:3px; border-radius:10px; gap:2px; flex-wrap:wrap; }
  .seg-btn { border:none; background:transparent; color:#64748b; padding:6px 13px; border-radius:8px; font-size:12.5px; font-weight:600; cursor:pointer; transition:all 0.15s; }
  .seg-btn:hover { color:#0f172a; }
  .seg-btn.active { background:#ffffff; color:#0f172a; box-shadow:0 1px 3px rgba(15,23,42,0.08); }

  /* Match Dossier Card — Swiss 4-Column Horizontal Grid */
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
  .match-dossier-card::before {
    content:"";
    position:absolute;
    top:0; bottom:0; left:0;
    width:4px;
    background:#cbd5e1;
  }
  .match-dossier-card.is-win::before { background:#10b981; }
  .match-dossier-card.is-loss::before { background:#f43f5e; }
  .match-dossier-card:hover { border-color:#cbd5e1; box-shadow:0 4px 16px -4px rgba(15,23,42,0.07); }

  .md-summary-grid {
    display:grid;
    grid-template-columns:275px 235px 1fr auto;
    align-items:center;
    gap:20px;
    padding:16px 20px 16px 22px;
    cursor:pointer;
    user-select:none;
    transition:background 0.14s ease;
  }
  .md-summary-grid:hover { background:#fafbfd; }

  /* Col 1: Hero Portrait */
  .md-col-hero { display:flex; align-items:center; gap:13px; min-width:0; }
  .portrait-wrap { position:relative; width:78px; height:44px; flex-shrink:0; border-radius:10px; overflow:hidden; background:#1e293b; box-shadow:0 2px 8px rgba(15,23,42,0.12); }
  .hero-portrait-img { width:100%; height:100%; object-fit:cover; display:block; }
  .hero-portrait-fb { width:100%; height:100%; display:flex; align-items:center; justify-content:center; color:#fff; font-weight:700; font-size:13px; }
  .role-chip { position:absolute; right:4px; bottom:3px; background:rgba(15,23,42,0.82); color:#f8fafc; font-size:9.5px; font-weight:700; padding:1px 5px; border-radius:4px; line-height:1.3; }

  .hero-meta-stack { min-width:0; }
  .hm-row1 { display:flex; align-items:center; gap:7px; margin-bottom:2px; }
  .hm-name { font-size:15.5px; font-weight:700; color:#0f172a; white-space:nowrap; }
  .hm-dur { font-size:12px; color:#64748b; font-weight:500; }
  .hm-archetype { font-size:12.5px; font-weight:600; color:#334155; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .hm-sub { font-size:11.5px; color:#94a3b8; margin-top:1px; }
  .hm-sub em { font-style:normal; color:#6366f1; font-weight:600; }

  /* Col 2: KDA & 5v5 Mini Avatars */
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

  /* Col 3: 7-Phase Mini Progress Bars + 2-Line Executive Takeaway */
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

  /* Col 4: Actions */
  .md-col-actions { display:flex; align-items:center; gap:8px; flex-shrink:0; }
  .btn-expand-toggle { background:#f8fafc; border:1px solid #e2e8f0; color:#334155; padding:7px 12px; border-radius:9px; font-size:12.5px; font-weight:600; cursor:pointer; transition:all 0.14s; }
  .btn-expand-toggle:hover, .match-dossier-card.expanded .btn-expand-toggle { background:#f1f5f9; border-color:#cbd5e1; color:#0f172a; }
  .btn-jump { display:inline-flex; align-items:center; background:#4f46e5; color:#ffffff !important; padding:7px 13px; border-radius:9px; font-size:12.5px; font-weight:600; transition:background 0.15s; box-shadow:0 1px 2px rgba(79,70,229,0.22); }
  .btn-jump:hover { background:#4338ca; }

  /* Expanded Workspace */
  .rv-expand-body { display:none; padding:20px 22px 22px; border-top:1px solid #eef2f6; background:#fafbfd; }
  .match-dossier-card.expanded .rv-expand-body { display:block; }

  .bento-visual-grid { display:grid; grid-template-columns:356px 1fr; gap:16px; align-items:stretch; margin-bottom:18px; }
  .bento-panel { background:#ffffff; border:1px solid #e5e9f0; border-radius:14px; padding:14px 16px; }
  .bento-right-stack { display:flex; flex-direction:column; gap:14px; justify-content:space-between; }

  /* Minimap Widget & Layer Filter */
  .minimap-widget { display:flex; flex-direction:column; gap:10px; }
  .minimap-toolbar { display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap; }
  .minimap-caption { font-size:12.5px; font-weight:700; color:#0f172a; }
  .layer-pills { display:flex; gap:3px; background:#f1f5f9; padding:2px; border-radius:8px; }
  .lp-btn { border:none; background:transparent; color:#64748b; font-size:11px; font-weight:600; padding:3px 7px; border-radius:6px; cursor:pointer; }
  .lp-btn.active { background:#ffffff; color:#0f172a; box-shadow:0 1px 2px rgba(15,23,42,0.08); }
  .minimap-frame { width:100%; max-width:324px; margin:0 auto; border-radius:14px; overflow:hidden; box-shadow:0 4px 14px rgba(15,23,42,0.1); }
  .minimap-svg { width:100%; height:auto; display:block; }
  .minimap-legend-html { display:flex; justify-content:center; flex-wrap:wrap; gap:10px; font-size:11px; color:#64748b; }
  .minimap-legend-html span { display:inline-flex; align-items:center; gap:4px; }
  .lg-dot { width:8px; height:8px; border-radius:50%; display:inline-block; }
  .lg-heat { background:#22d3ee; }
  .lg-obs { background:#facc15; border:1px solid #0f172a; }
  .lg-deward { background:#f43f5e; }
  .lg-sen { background:#38bdf8; border-radius:2px; transform:rotate(45deg); width:7px; height:7px; }
  .lg-death { background:#0f172a; border:1.5px solid #fb7185; }

  /* Macro Curve & Item Progression */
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

  /* Editorial Finding Cards (Calm Slate Copy, Zero Rainbow Paragraph Text) */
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

  .dossier-footer-bar { margin-top:12px; padding:11px 16px; background:#ffffff; border:1px solid #e5e9f0; border-radius:12px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; font-size:12.5px; color:#64748b; }
  .dossier-footer-bar b { color:#0f172a; }
  .footer-jump-link { font-weight:700; color:#4f46e5; }
  .footer-jump-link:hover { text-decoration:underline; }

  /* Clean Modern Tables */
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
