"""Single-Match Deep Tactical Review Assembler (Module 4 `src/assemblers/match_review_assembler.py`).
Renders comprehensive 6-phase + 5-scenario deep coaching reviews (both Markdown and rich HTML card/standalone page).
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Dict, List, Optional

from src.assemblers.svg_minimap import render_gold_macro_curve_svg, render_tactical_minimap_svg
from src.assemblers.verifier import ReviewFactVerifier
from src.constants_zh import get_item_cn
from src.features.entities import MacroState, MatchFeatureBundle
from src.strategies.base import FindingPolarity, MatchStrategyReport, StrategyFinding, fmt_clock

TIER_BADGE_CN = {
    "L3_DEM": "L3 原生.dem帧级解析 (含逐秒坐标/拉野勾兵/蹲核距离)",
    "L2_PARSED": "L2 录像事件级解析 (含0-10m热区/逐波团战/眼位寿命/神符莲花)",
    "L1_BASIC": "L1 基础结算面板 (超过14天未解析老局，不强编过程细节)",
}


def _esc(v: object) -> str:
    return html.escape(str(v if v is not None else ""))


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

        # Detailed 6-Phase Process Tables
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

        # Midgame macro slices summary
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

        # Teamfights table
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

        # Deaths 5D Audit table
        lines.extend([
            "",
            f"### 5. 每次阵亡五维环境审计（共 {len(fb.deaths_list)} 次）",
            "| 死亡时间 | 击杀者 | 当时局势 | 场景归类 | 死前20s在插排眼? | 未按出的已购保命装 | 1800码孤立? | ±12s换命? |",
            "| :---: | :---: | :---: | :---: | :---: | :--- | :---: | :---: |",
        ])
        for d in fb.deaths_list:
            scene = "团战己方首死" if d.first_allied_death_in_fight else ("大团战阵亡" if d.in_teamfight else "团战外单抓/小遭遇")
            iso_s = "孤立无队友" if d.isolated_no_ally_1800 is True else ("有队友" if d.isolated_no_ally_1800 is False else "-")
            lines.append(
                f"| `{fmt_clock(d.time_sec)}` | {d.killer_cn} | {d.macro_state}{'(外塔全掉)' if d.all_t1_fallen else ''} | {scene} | "
                f"{'⚠️是' if d.warding_within_20s_before else '否'} | {'、'.join(d.unused_owned_save_items_cn) or '-'} | "
                f"{iso_s} | {'✅有交换' if d.traded_within_12s else '❌白给'} |"
            )

        # Vision lifecycle summary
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

    def assemble_html_card(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        archetype_tag: str = "深度战术复盘",
        standalone_link: Optional[str] = None,
    ) -> str:
        ok, errs = self.verifier.verify_report(fb, report)
        if not ok:
            raise ValueError(f"Match {fb.match_id} 防幻觉事实校验未通过: {errs}")

        badge_cls = "win-badge" if fb.win else "loss-badge"
        badge_txt = "胜利" if fb.win else "失利"
        dur_min = round(fb.duration_sec / 60.0, 1)
        tier_short = "L3 .dem帧级" if fb.data_tier == "L3_DEM" else ("L2 录像解析级" if fb.data_tier == "L2_PARSED" else "L1 面板级")

        strengths_html = "".join(
            f"""
            <div class="finding-box strength-box">
              <div class="fb-title">✅ [{_esc(s.phase)}] <strong>{_esc(s.title)}</strong> <small>({_esc(s.attribution)})</small></div>
              <div class="fb-ev"><b>实锤证据：</b>{_esc(s.fact_evidence)}</div>
              <div class="fb-why"><b>战术价值：</b>{_esc(s.why_chain)}</div>
            </div>
            """
            for s in report.strengths
        ) or '<div class="muted-note">本局无深度过程高光记录</div>'

        weaknesses_html = "".join(
            f"""
            <div class="finding-box weakness-box">
              <div class="fb-title">🔧 [{_esc(w.phase)}] <strong>{_esc(w.title)}</strong> <small>({_esc(w.attribution)})</small></div>
              <div class="fb-ev"><b>实锤证据：</b>{_esc(w.fact_evidence)}</div>
              <div class="fb-why"><b>两层因果：</b>{_esc(w.why_chain)}</div>
              <div class="fb-adv"><b>反事实与解法：</b>{_esc(w.counterfactual_or_advice)}</div>
              {f'<div class="fb-drill">🎯 <b>下把必练微习惯：</b>{_esc(w.next_game_drill)}</div>' if w.next_game_drill else ''}
            </div>
            """
            for w in report.weaknesses
        ) or '<div class="muted-note">本局各阶段执行均达标！</div>'

        visuals_html = ""
        details_accordion = ""
        if fb.data_tier != "L1_BASIC":
            minimap_svg = render_tactical_minimap_svg(fb)
            macro_svg = render_gold_macro_curve_svg(fb)
            visuals_html = f"""
            <div class="rv-visuals">
              <div class="rv-map-col">{minimap_svg}</div>
              <div class="rv-curve-col">
                {macro_svg}
                <div class="phase-score-strip">
                  <span>对线 <b>{report.phase_scores.get('laning') or '-'}</b></span>
                  <span>游走 <b>{report.phase_scores.get('rotation') or '-'}</b></span>
                  <span>顺风压制 <b>{report.phase_scores.get('ahead') or '-'}</b></span>
                  <span>均势破局 <b>{report.phase_scores.get('even') or '-'}</b></span>
                  <span>逆风转型 <b>{report.phase_scores.get('deficit') or '-'}</b></span>
                  <span>视野暗图 <b>{report.phase_scores.get('dark_vision') or '-'}</b></span>
                  <span>团战生存 <b>{report.phase_scores.get('teamfight') or '-'}</b></span>
                </div>
              </div>
            </div>
            """

            tf_rows = "".join(
                f"<tr><td>#{tf.index}</td><td>{fmt_clock(tf.start_sec)}-{fmt_clock(tf.end_sec)}</td>"
                f"<td>{tf.macro_state} ({tf.our_gold_adv_before:+d})</td><td><b>{tf.our_participants}v{tf.enemy_participants}</b></td>"
                f"<td class='{'bad' if tf.player_died_first_on_team else ('good' if not tf.player_died else '')}'>"
                f"{'⚠️己方首死' if tf.player_died_first_on_team else ('阵亡' if tf.player_died else '存活')}</td>"
                f"<td>技能{sum(tf.player_spells_cast.values())}次 / 伤害{tf.player_damage}</td>"
                f"<td class='{'good' if tf.won_fight else 'bad'}'>{tf.our_deaths}:{tf.enemy_deaths} ({tf.our_gold_swing:+d})</td>"
                f"<td>{_esc('、'.join(tf.objectives_converted_65s) or '-')}</td></tr>"
                for tf in fb.teamfights
            )
            death_rows = "".join(
                f"<tr><td>{fmt_clock(d.time_sec)}</td><td>{_esc(d.killer_cn)}</td><td>{d.macro_state}{'(暗图)' if d.all_t1_fallen else ''}</td>"
                f"<td>{'⚠️团战首死' if d.first_allied_death_in_fight else ('团战阵亡' if d.in_teamfight else '单抓/遭遇')}</td>"
                f"<td class='{'bad' if d.warding_within_20s_before else ''}'>{'⚠️是' if d.warding_within_20s_before else '否'}</td>"
                f"<td class='bad'>{_esc('、'.join(d.unused_owned_save_items_cn) or '-')}</td>"
                f"<td>{'✅有换命' if d.traded_within_12s else '❌白给'}</td></tr>"
                for d in fb.deaths_list
            )
            obs_rows = "".join(
                f"<tr><td>{fmt_clock(w.placed_sec)}</td><td>{_esc(w.zone_cn)}</td><td>{'固定高台' if w.is_cliff_pillar else '非标眼'}</td>"
                f"<td>{'✅借雾' if w.placed_near_smoke else '-'}</td><td>{w.lifespan_sec if w.lifespan_sec is not None else '-'}s</td>"
                f"<td class='{'bad' if w.was_dewarded_early else 'good'}'>{'⚠️被' + _esc(w.destroyed_by_cn) + '秒反' if w.was_dewarded_early else '✅高存活'}</td></tr>"
                for w in fb.wards if w.ward_type == "observer"
            )

            details_accordion = f"""
            <details class="rv-details">
              <summary>展开查看本局完整【逐波团战表 ({len(fb.teamfights)}波) · 死亡五维审计表 ({len(fb.deaths_list)}次) · 假眼寿命明细表】</summary>
              <div class="details-body">
                <h4>逐波团战审计 (几打几 / 首死 / 战后65s转化)</h4>
                <table><thead><tr><th>#</th><th>时间</th><th>局势</th><th>人数比</th><th>你的存活</th><th>输出/技能</th><th>交换结果</th><th>战后65s拿塔/盾</th></tr></thead><tbody>{tf_rows}</tbody></table>
                <h4>每次阵亡五维环境审计</h4>
                <table><thead><tr><th>时间</th><th>击杀者</th><th>局势</th><th>场景</th><th>死前20s做眼?</th><th>未按出保命装</th><th>±12s换命</th></tr></thead><tbody>{death_rows}</tbody></table>
                <h4>假眼全生命周期审计 (满分 360s)</h4>
                <table><thead><tr><th>时间</th><th>地图区域</th><th>点位类型</th><th>开雾掩护</th><th>存活时长</th><th>结局</th></tr></thead><tbody>{obs_rows}</tbody></table>
              </div>
            </details>
            """

        link_html = (
            f'<a href="{_esc(standalone_link)}" target="_blank" class="standalone-link">打开独立精讲页 ↗</a>'
            if standalone_link
            else ""
        )

        return f"""
        <div class="card review-card-v2">
          <div class="rv-header">
            <div>
              <span class="tag">{_esc(archetype_tag)}</span>
              <span class="tier-tag">{_esc(tier_short)}</span>
              <span class="{badge_cls}">{badge_txt}</span>
              <strong>{_esc(fb.hero_cn)} ({fb.detected_role}号位)</strong>
              <small>Match #{fb.match_id} · {_esc(fb.match_date)} · {dur_min}分钟 · {_esc(fb.queue_label)}</small>
            </div>
            <div class="rv-kda">
              KDA {fb.kills}/{fb.deaths}/{fb.assists} · 参战 {fb.kill_participation*100:.1f}% · GPM {fb.gold_per_min} {link_html}
            </div>
          </div>
          <div class="rv-sub">
            己方：{_esc('、'.join(fb.ally_lineup_cn))} &nbsp;<b>VS</b>&nbsp; 敌方：{_esc('、'.join(fb.enemy_lineup_cn))}
          </div>
          {visuals_html}
          <div class="dual-findings-grid">
            <div><h4>✅ 本局高光优势 (继续保持)</h4>{strengths_html}</div>
            <div><h4>🔧 本局核心短板 (因果链 + 反事实推演)</h4>{weaknesses_html}</div>
          </div>
          {details_accordion}
        </div>
        """

    def save_standalone_match_files(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
        out_dir: Path | str = "reports/matches",
        archetype_tag: str = "单局深度战术复盘",
    ) -> Dict[str, str]:
        od = Path(out_dir)
        od.mkdir(parents=True, exist_ok=True)
        md_txt = self.assemble_markdown(fb, report, archetype_tag=archetype_tag)
        card_html = self.assemble_html_card(fb, report, archetype_tag=archetype_tag)

        md_path = od / f"match_{fb.match_id}.md"
        html_path = od / f"match_{fb.match_id}.html"
        md_path.write_text(md_txt, encoding="utf-8")

        standalone_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Match {fb.match_id} 深度战术复盘 — {_esc(fb.hero_cn)}</title>
<style>
  body {{ margin:0; font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:#0b1120; color:#e2e8f0; line-height:1.55; padding:24px 16px; }}
  .wrap {{ max-width:1240px; margin:0 auto; }}
  a {{ color:#38bdf8; text-decoration:none; }}
  {SHARED_V2_REVIEW_CSS}
</style>
</head>
<body>
<div class="wrap">
  <div style="margin-bottom:14px;font-size:13px;"><a href="../latest_dashboard.html">← 返回个人长期总仪表盘</a></div>
  {card_html}
</div>
</body></html>"""
        html_path.write_text(standalone_html, encoding="utf-8")
        return {"md": str(md_path), "html": str(html_path)}


SHARED_V2_REVIEW_CSS = """
  .card { background:#131c31; border:1px solid #263554; border-radius:12px; padding:18px; margin-bottom:18px; }
  .tag { display:inline-block; background:#1e3a5f; color:#38bdf8; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; margin-right:6px; }
  .tier-tag { display:inline-block; background:#312e81; color:#c7d2fe; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; margin-right:6px; }
  .win-badge { background:rgba(52,211,153,0.2); color:#34d399; padding:2px 7px; border-radius:4px; font-size:11px; font-weight:700; margin-right:6px; }
  .loss-badge { background:rgba(248,113,113,0.2); color:#f87171; padding:2px 7px; border-radius:4px; font-size:11px; font-weight:700; margin-right:6px; }
  .rv-header { display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-bottom:6px; }
  .rv-header small { color:#94a3b8; margin-left:6px; }
  .rv-kda { font-weight:600; color:#38bdf8; font-size:13px; }
  .standalone-link { margin-left:10px; font-size:12px; color:#fbbf24; }
  .rv-sub { font-size:12.5px; color:#94a3b8; margin-bottom:12px; }
  .rv-visuals { display:grid; grid-template-columns:270px 1fr; gap:16px; align-items:center; background:#1a2642; padding:12px; border-radius:10px; margin-bottom:14px; }
  @media (max-width:860px) { .rv-visuals, .dual-findings-grid { grid-template-columns:1fr !important; } }
  .minimap-svg { width:100%; max-width:260px; display:block; margin:0 auto; }
  .line-svg { width:100%; height:auto; display:block; }
  .chart-header { display:flex; justify-content:space-between; font-size:12.5px; margin-bottom:4px; color:#cbd5e1; }
  .phase-score-strip { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; font-size:12px; }
  .phase-score-strip span { background:#0f172a; border:1px solid #263554; padding:4px 9px; border-radius:6px; color:#94a3b8; }
  .phase-score-strip b { color:#38bdf8; margin-left:3px; }
  .dual-findings-grid { display:grid; grid-template-columns:1fr 1.15fr; gap:14px; margin-top:8px; }
  .dual-findings-grid h4 { margin:0 0 8px; font-size:14px; }
  .finding-box { padding:11px 13px; border-radius:8px; margin-bottom:9px; font-size:12.5px; background:#1a2642; }
  .strength-box { border-left:3px solid #34d399; }
  .weakness-box { border-left:3px solid #f59e0b; }
  .fb-title { margin-bottom:5px; color:#f8fafc; }
  .fb-title small { color:#94a3b8; }
  .fb-ev { color:#cbd5e1; margin-bottom:4px; }
  .fb-why { color:#93c5fd; margin-bottom:4px; }
  .fb-adv { color:#fde68a; margin-bottom:4px; }
  .fb-drill { color:#34d399; background:rgba(52,211,153,0.08); padding:4px 8px; border-radius:4px; margin-top:4px; }
  .rv-details { margin-top:10px; background:#0f172a; border:1px solid #263554; border-radius:8px; padding:8px 12px; font-size:12.5px; }
  .rv-details summary { cursor:pointer; color:#38bdf8; font-weight:600; }
  .details-body h4 { margin:12px 0 6px; color:#f8fafc; font-size:13px; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; margin-bottom:8px; }
  th, td { padding:7px 8px; text-align:left; border-bottom:1px solid #263554; }
  th { color:#94a3b8; font-weight:600; }
  .good { color:#34d399; font-weight:600; }
  .bad { color:#f87171; font-weight:600; }
  .muted-note { color:#64748b; font-size:12px; padding:8px; }
"""
