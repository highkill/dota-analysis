"""V3 Four-Chapter Narrative Coach Synthesizer (Module 3 `src/strategies/narrative_coach.py`).
Evaluates:
  Chapter 1: Draft Matchup & Team/Pos-4 Win Conditions (`DraftWinPlanEvaluation`)
  Chapter 2: Full Chronological Timeline — Should-Do vs Actually-Did vs Rationality (`List[ChapterCoachEvaluation]`)
  Chapter 3: Micro-Operation Play-by-Play Critique for Laning Exchanges & Key Teamfights (`List[MicroCoachEvaluation]`)
  Chapter 4: Executive Closing Summary & Grade (`ExecutiveClosingSummary`)
"""

from __future__ import annotations

from typing import Dict, List, Optional

from src.features.entities import (
    MacroState,
    MatchFeatureBundle,
    MicroSequenceWindow,
    TimelineChapter,
)
from src.strategies.base import (
    ChapterCoachEvaluation,
    DraftWinPlanEvaluation,
    ExecutiveClosingSummary,
    MatchStrategyReport,
    MicroCoachEvaluation,
    fmt_clock,
)

AXIS_CN = {
    "initiation": "先手开团",
    "counter_save": "反手保护",
    "aoe_waveclear": "AOE与清场",
    "tower_push": "推塔控盾",
    "pickoff_mobility": "高机动抓单",
    "late_scaling": "后期大核上限",
}


class NarrativeCoachSynthesizer:
    def synthesize(self, fb: MatchFeatureBundle, report: MatchStrategyReport) -> None:
        report.draft_plan = self._evaluate_draft_plan(fb)
        if fb.data_tier != "L1_BASIC":
            report.chapter_evaluations = self._evaluate_timeline_chapters(fb)
            report.micro_evaluations = self._evaluate_micro_windows(fb)
        report.closing_summary = self._evaluate_closing_summary(fb, report)

    def _evaluate_draft_plan(self, fb: MatchFeatureBundle) -> DraftWinPlanEvaluation:
        dp = fb.draft_profile
        if dp is None:
            return DraftWinPlanEvaluation(
                draft_advantage_summary="基础面板对局，未提取详细阵容曲线。",
                team_win_conditions=["围绕己方最强先手核心开雾抓人并尽早拔掉外塔。"],
                pos4_match_mandates=["优先做出微光/推推保命功能装，团战站在3号位侧后反手给控。"],
                script_execution_verdict="按常规节奏终结对局。",
            )

        diffs = {ax: dp.our_scores.get(ax, 50) - dp.enemy_scores.get(ax, 50) for ax in AXIS_CN}
        strong_axes = [f"【{AXIS_CN[k]}】({dp.our_scores[k]} vs {dp.enemy_scores[k]})" for k, v in sorted(diffs.items(), key=lambda x: x[1], reverse=True) if v >= 5][:2]
        weak_axes = [f"【{AXIS_CN[k]}】({dp.our_scores[k]} vs {dp.enemy_scores[k]})" for k, v in sorted(diffs.items(), key=lambda x: x[1]) if v <= -5][:2]

        adv_text = (
            f"我方阵容优势维度在 {'、'.join(strong_axes) if strong_axes else '前中期多核小规模团战协同'}；"
            f"天然劣势维度在 {'、'.join(weak_axes) if weak_axes else '容错率相近，无明显硬伤，拼中期视野先手'}。"
            f"时间曲线上，我方属于 **{dp.our_peak_window}**，敌方属于 **{dp.enemy_peak_window}**。"
        )

        # 3 Team Win Conditions
        win_conds: List[str] = []
        if dp.tempo_urgency == "MUST_SNOWBALL_EARLY":
            win_conds.append(
                "【时间窗铁律：必须在 14–27 分钟提速压死敌方发育】我方大后期兜底弱于敌方，绝不能在拔掉外一塔后各自钻回己方野区和平对刷；必须在己方第一把跳刀/关键装到手瞬间连续开雾入侵敌方主野区与三角区。"
            )
            win_conds.append(
                "【控盾破高铁律：无盾不盲目冲高地】20–26 分钟赢团后第一时间控下一代肉山盾与魔方，带盾平推破路，严禁顺风无盾浪高地给敌方大核翻盘赏金。"
            )
        elif dp.tempo_urgency == "CAN_OUTSCALE_LATE":
            win_conds.append(
                "【运营兜底铁律：稳守前 18 分钟中一塔与三角区】我方后期团战上限更高，前期不必勉强接少打多烂团，优先保住中一塔与己方三角区远古野视野，给一号位争取两件套时间。"
            )
            win_conds.append(
                "【反手接团铁律：让敌方先交切入再反打】团战围绕己方二塔/高坡视野打后手反包围，只要顶住敌方 15–22 分钟最强一波冲脸即可接管比赛。"
            )
        else:
            win_conds.append(
                "【信息差破局铁律：抢第一波关键装 45 秒开雾窗】双方阵容后期曲线接近，胜负手取决于 14–24 分钟谁先利用第一把跳刀/BKB/核心装打出人数差并拔掉中路一塔。"
            )
            win_conds.append(
                "【兵线牵制铁律：先推边路线逼回防再开团】均势僵持期严禁五人抱团在中路河道干瞪眼，用远程技能先把边路线推过河道，看到敌方有人 TP 收线立刻开雾 5 打 4。"
            )

        threat_s = "、".join(dp.enemy_key_threats_cn[:3]) or "敌方核心切入与控制链"
        win_conds.append(
            f"【团战克制铁律：重点防范敌方 {threat_s}】阵型必须分散站成扇形交叉掩护，绝不能多人挤在同一高坡吃满敌方先手或反手团控。"
        )

        # Pos 4 Specific Exam Rubric
        rec_s = " / ".join(dp.recommended_pos4_items_cn)
        bought_s = (
            f"（本局你已出：{'、'.join(dp.bought_recommended_items_cn)} ✅ 方向契合）"
            if dp.bought_recommended_items_cn
            else "（⚠️ 本局你未及时做出上述针对保命装，容错率偏低）"
        )
        prio_s = "、".join(dp.priority_control_targets_cn)
        avoid_s = ("；忌把首轮关键单点控制先砸在 " + "、".join(dp.avoid_first_targets_cn)) if dp.avoid_first_targets_cn else ""

        pos4_mandates = [
            f"【对线期剧本：{dp.lane_2v2_archetype}】{dp.lane_2v2_notes}",
            f"【本局技能目标优先级】你的【{fb.hero_cn}】控制链应优先盯防 {prio_s}{avoid_s}。",
            f"【本局 4 号位必出针对装】建议优先路线：{rec_s} {bought_s}。",
        ]

        dur_min = round(fb.duration_sec / 60.0, 1)
        had_ahead = any(s.macro_state == MacroState.AHEAD for s in fb.minute_slices)
        if fb.win:
            if dp.tempo_urgency == "MUST_SNOWBALL_EARLY" and dur_min <= 31:
                verdict = f"✅【完美兑现阵容时间窗】严格按照前中期提速剧本在 {dur_min} 分钟内平推终结，没给敌方后期阵容喘息机会。"
            else:
                verdict = f"✅【成功兑现阵容赢面】在 {dur_min} 分钟对局中顶住敌方威胁并把握住了中后期关键团战转化。"
        else:
            if dp.tempo_urgency == "MUST_SNOWBALL_EARLY" and dur_min >= 33 and had_ahead:
                verdict = (
                    f"⚠️【典型违背阵容时间窗惜败】我方本该在 28 分钟前靠双跳刀/前中期优势锁死胜局（本局中期确实建立过顺风领先），"
                    f"但因中期掉点与视野失控未能在强势期破高，硬生生被拖到 {dur_min} 分钟敌方后期大核无解成型区。"
                )
            elif not had_ahead:
                verdict = f"⚠️【前期线野失守导致节奏窒息】全局未进入我方顺风强势窗（{dur_min} 分钟告负），对线与前中期外塔过早沦陷让阵容先手优势无从发挥。"
            else:
                verdict = f"⚠️【中期转折团断送好局】阵容本具备一战之力，但在中期关键控图与团战站位上连续失误被对手滚起雪球（{dur_min} 分钟失利）。"

        return DraftWinPlanEvaluation(
            draft_advantage_summary=adv_text,
            team_win_conditions=win_conds,
            pos4_match_mandates=pos4_mandates,
            script_execution_verdict=verdict,
        )

    def _evaluate_timeline_chapters(self, fb: MatchFeatureBundle) -> List[ChapterCoachEvaluation]:
        dp = fb.draft_profile
        urgency = dp.tempo_urgency if dp else "BALANCED_MIDGAME"
        ln = fb.laning
        rot = fb.rotation
        evals: List[ChapterCoachEvaluation] = []

        for ch in fb.timeline_chapters:
            t_range = f"{fmt_clock(ch.start_sec)}–{fmt_clock(ch.end_sec)}"
            g_delta_str = f"{ch.gold_adv_start:+d} → {ch.gold_adv_end:+d}"
            zones_s = "、".join(ch.primary_zones_cn[:2]) or "常规分路"

            should_do, tier, r_lbl, critique = self._judge_single_chapter(ch, fb, urgency, ln, rot)

            act_parts = [f"主要活动区域：{zones_s}"]
            act_parts.append(f"期间战绩 {ch.kills}杀/{ch.deaths}死（团战参战 {ch.teamfights_attended}/{ch.teamfights_in_window} 波）")
            if ch.start_sec >= 600:
                act_parts.append(f"补刀 +{ch.lh_gained}（有效收线 {ch.farm_minutes}m / 闲逛空窗 {ch.idle_minutes}m）")
            if ch.obs_placed or ch.sen_placed or ch.smokes_used:
                act_parts.append(f"布下假眼 {ch.obs_placed} 颗、真眼 {ch.sen_placed} 颗、开雾 {ch.smokes_used} 次")
            actually_did = "；".join(act_parts) + "。"

            evals.append(
                ChapterCoachEvaluation(
                    chapter_index=ch.chapter_index,
                    label=ch.label,
                    time_range_str=t_range,
                    macro_state=ch.macro_state,
                    gold_delta_str=g_delta_str,
                    should_do=should_do,
                    actually_did_summary=actually_did,
                    key_actions=list(ch.key_actions_chronological),
                    objectives_summary=list(ch.objectives_summary),
                    rating_tier=tier,
                    rating_label=r_lbl,
                    coach_critique=critique,
                )
            )
        return evals

    def _judge_single_chapter(
        self,
        ch: TimelineChapter,
        fb: MatchFeatureBundle,
        urgency: str,
        ln: object,
        rot: object,
    ) -> tuple[str, str, str, str]:
        pk = ch.phase_key
        if pk == "early_lane":
            lane_arch = fb.draft_profile.lane_2v2_archetype if fb.draft_profile else "边路2v2换血控线"
            should_do = (
                f"按【{lane_arch.split('（')[0]}】执行：00:45 前封死敌方优势路小野（或抢开己方大野），"
                f"站侧翼树林用技能+普攻压敌方1号位补刀血线，02:50 提前推线抢下 3:00 第一颗疗伤莲花且自身绝不送一血。"
            )
            has_block = bool(fb.laning and fb.laning.camp_block_or_unblock_sentry_3m)
            pulls = (fb.laning.pull_events_count + fb.laning.wave_drag_events_count) if fb.laning else 0
            if ch.deaths == 0 and (has_block or pulls > 0 or ch.kills > 0):
                return should_do, "EFFECTIVE", "合理高效", "前 3 分钟零阵亡且积极围绕野区封拉与树林侧翼换血，帮 3 号位稳稳立住了线权。"
            if ch.deaths >= 2:
                return should_do, "DEVIATED", "前期亏节奏", f"前 3 分钟连死 {ch.deaths} 次，直接送出敌方 1 号位早期无解肥等级与鞋速优势；1~2级换血务必看清双方小兵数量，不越兵线硬拼。"
            return should_do, "MIXED", "中规中矩", (
                f"前 3 分钟阵亡 {ch.deaths} 次"
                + ("，已执行野区封反真眼" if has_block else "，但缺少前 3 分钟封敌方小野真眼，让敌方 5 号位拉野压力偏小")
                + "。"
            )

        if pk == "first_night_wisdom":
            should_do = (
                "04:00 / 06:00 提前靠向河道帮中单控水符/第一波功能符（若边路劣势借双生门或首夜视野游走破局），"
                "06:45 必须准时落位经验神龛抢下 07:00 首颗智慧神符确保第一时间升 6 级。"
            )
            wis_ok = bool(fb.rotation and fb.rotation.team_secured_7m_wisdom)
            lotus_ok = bool(fb.laning and fb.laning.lotus_used_count >= 1)
            if wis_ok and ch.deaths <= 1:
                return should_do, "EFFECTIVE", "节点精准", (
                    "7 分钟核心智慧神符稳稳收入囊中"
                    + ("，同时兼顾了边路莲花/控符" if lotus_ok else "")
                    + "，完美保障了你 7~8 分钟到 6 级学大招的关键节奏点。"
                )
            if not wis_ok and ch.deaths >= 2:
                return should_do, "DEVIATED", "节点失守", "此阶段阵亡偏多且丢掉了 7:00 首颗智慧神符，导致 6 级大招延后、前中期节奏陷入被动。"
            return should_do, "MIXED", "有得有失", (
                f"7m 智慧神符{'已拿下' if wis_ok else '未能控下'}，期间阵亡 {ch.deaths} 次；注意 5:00 首夜视野变暗时留好 TP 随时反蹲中路。"
            )

        if pk == "ult_and_t1":
            should_do = (
                f"利用刚到 6 级的大招强势期配合中单/3号位开第一波雾，优先拔掉敌方优势路或中路一塔打开视野缺口；"
                f"转场途经三角区顺手点亮灯台并在 xx:53 囤远古/大野，加速自己第一件救人装存款。"
            )
            net_g = ch.gold_adv_end - ch.gold_adv_start
            if ch.deaths <= 1 and (net_g >= 800 or ch.teamfights_attended >= 1):
                return should_do, "EFFECTIVE", "节奏带动好", f"到 6 级后参战积极且存活率高（经济差推进 {net_g:+d}），大招期有效帮团队打开了外塔局面。"
            if ch.deaths >= 3:
                return should_do, "DEVIATED", "阵亡断存款", f"在 7:30–14:00 攒首件核心装最关键的窗口连死 {ch.deaths} 次，不仅拖慢了首件功能装时间，也亏掉了到 6 第一波压制力。"
            return should_do, "MIXED", "常规过渡", f"期间参战 {ch.teamfights_attended}/{ch.teamfights_in_window} 波、阵亡 {ch.deaths} 次（团队经济变化 {net_g:+d}），可进一步利用非交战间隙顺路收空线提速首件大件。"

        if pk == "midgame_spike":
            urg_hint = "（本局我方必须提速压野区，严禁和平刷钱！）" if urgency == "MUST_SNOWBALL_EARLY" else ""
            should_do = (
                f"盯紧己方核心第一把跳刀/BKB 到手瞬间第一时间买雾抓信息差{urg_hint}；"
                f"不开雾的 1~2 分钟空窗期主动去收没人吃的塔前危险线（放完远程技能即退），杜绝无目的来回逛街。"
            )
            net_g = ch.gold_adv_end - ch.gold_adv_start
            if ch.idle_minutes >= 3 or (ch.deaths >= 3 and net_g <= -2000):
                return should_do, "DEVIATED", "中期空转/掉点", (
                    f"此阶段出现 {ch.idle_minutes} 分钟无效逛街空窗、阵亡 {ch.deaths} 次（经济差变动 {net_g:+d}），"
                    f"未能把你的行动转化为有效推塔或补经济。"
                )
            if ch.smokes_used >= 1 and ch.deaths <= 2 and net_g >= -500:
                return should_do, "EFFECTIVE", "强势期抓窗准", f"中期主动配合开雾 {ch.smokes_used} 次、布假眼 {ch.obs_placed} 颗（经济走势 {net_g:+d}），节奏衔接紧凑有效。"
            return should_do, "MIXED", "半有效执行", f"期间开雾 {ch.smokes_used} 次、收线 {ch.farm_minutes} 分钟、闲逛 {ch.idle_minutes} 分钟（阵亡 {ch.deaths} 次），在开雾空窗期的抠钱效率还有提升空间。"

        if pk == "roshan_map_control":
            if ch.macro_state == MacroState.AHEAD:
                should_do = "顺风锁图阶段：把假眼全部插进敌方主野区与三角区入口压缩其发育空间，赢团立刻打掉肉山与魔方，带盾再上高地。"
            elif ch.macro_state == MacroState.DEFICIT:
                should_do = "逆风暗图抗压阶段：外塔已失，严禁独自过河道做深眼或盲排真眼！只做高地外沿防绕后路灯眼，蹲在己方刷钱大哥侧后 900 码破雾保人，或去无敌人半区断兵线拖时间。"
            else:
                should_do = "均势一代盾争夺阶段：围绕肉山坑侧翼非标高坡提前借雾布眼，团战必须藏在 3 号位身后等敌方切入现身再反手给控。"

            net_g = ch.gold_adv_end - ch.gold_adv_start
            dark_ward_deaths = sum(
                1 for d in fb.deaths_list
                if ch.start_sec <= d.time_sec < ch.end_sec and d.warding_within_20s_before
            )
            if dark_ward_deaths >= 1 or (ch.deaths >= 3 and net_g <= -3000):
                reason_extra = f"（含 {dark_ward_deaths} 次刚插排眼 20 秒内孤身被抓死！）" if dark_ward_deaths else ""
                return should_do, "DEVIATED", "视野掉点亏节奏", (
                    f"本阶段阵亡 {ch.deaths} 次{reason_extra}，团队经济差在 10 分钟内滑落 {net_g:+d}；"
                    f"中期外塔掉光后一旦辅助先死读秒 50 秒，敌方就能毫无顾忌直接控盾或破路。"
                )
            if ch.deaths <= 1 and net_g >= 1000:
                return should_do, "EFFECTIVE", "控图稳健", f"中期关键 10 分钟仅死 {ch.deaths} 次，配合团队将经济差推进 {net_g:+d}，视野与团战站位纪律非常扎实。"
            return should_do, "MIXED", "博弈拉锯", f"期间布假眼 {ch.obs_placed} 颗、真眼 {ch.sen_placed} 颗，阵亡 {ch.deaths} 次（经济差变动 {net_g:+d}）；注意排眼时先看小地图敌方消失人数。"

        # high_ground_endgame
        should_do = (
            "后期高地决胜阶段：每次死亡读秒长达 60~80 秒，你的命和买活就是高地防线！站位死守高地塔后侧阴影，把保命装快捷键备在手边，绝不踏出高地台阶追残血或排高地外真眼。"
        )
        net_g = ch.gold_adv_end - ch.gold_adv_start
        if ch.deaths <= 1 and (fb.win or net_g >= 0):
            return should_do, "EFFECTIVE", "决胜沉稳", f"决胜期高强度团战仅阵亡 {ch.deaths} 次，成功在后排打出了多轮完整控制与救人拉扯。"
        if ch.deaths >= 3 and not fb.win:
            return should_do, "DEVIATED", "终局连续减员", f"后期决胜阶段阵亡 {ch.deaths} 次（经济变动 {net_g:+d}），高地攻防中过早减员导致团队失去关键反手控制链。"
        return should_do, "MIXED", "终局高压交锋", f"终局阶段参战 {ch.teamfights_attended} 波、阵亡 {ch.deaths} 次（经济变动 {net_g:+d}），重点复盘下方显微镜中的决胜团保命装与目标选择。"

    def _evaluate_micro_windows(self, fb: MatchFeatureBundle) -> List[MicroCoachEvaluation]:
        out: List[MicroCoachEvaluation] = []
        for mw in fb.micro_windows:
            t_range = f"{fmt_clock(mw.start_sec)}–{fmt_clock(mw.end_sec)}"

            # 1. Pre-engagement Positioning Audit
            pos_parts: List[str] = []
            if mw.pre_zone_cn:
                pos_parts.append(f"交火前位于【{mw.pre_zone_cn}】（{mw.pre_vitals or '状态正常'}）")
            if mw.dist_to_ally_core_units is not None:
                pos_parts.append(f"距最近队友 {mw.dist_to_ally_core_units} 码")
            if mw.dist_to_nearest_enemy_units is not None:
                pos_parts.append(f"距最近敌方 {mw.dist_to_nearest_enemy_units} 码")
            if mw.stood_ahead_of_frontline:
                pos_parts.append("⚠️ 开战前3秒你的站位越过了己方所有前排核心，直接暴露在敌方第一波先手距离内！")
            elif mw.died_first:
                pos_parts.append("⚠️ 本波你是己方第一个阵亡的英雄，开团初期侧翼藏匿深度不够。")
            elif mw.dist_to_ally_core_units is not None and 450 <= mw.dist_to_ally_core_units <= 1150:
                pos_parts.append("✅ 开战前与队友保持了标准 450–1150 码交叉掩护距离")
            pos_audit = "；".join(p.rstrip("。") for p in pos_parts) + "。" if pos_parts else "标准参战落位。"

            # 2. Highlights & Flaws
            highlights: List[str] = []
            flaws: List[str] = []

            if len(mw.my_spells_cast_cn) >= 3 and not mw.died_first:
                uniq_sp = "、".join(list(dict.fromkeys(mw.my_spells_cast_cn))[:4])
                highlights.append(f"技能打满多轮循环：共完整交出 {len(mw.my_spells_cast_cn)} 次技能（{uniq_sp}），打出 {mw.damage_dealt} 点英雄伤害。")
            elif mw.my_spells_cast_cn and mw.window_type == "LANING_EXCHANGE" and not mw.player_died:
                highlights.append(f"对线技能衔接果断：交出 {'、'.join(mw.my_spells_cast_cn)} 压制敌方血线且自身安全退回。")

            if mw.kited_after_first_rotation is True:
                delta_s = f"（拉开 +{mw.kite_delta_units} 码）" if mw.kite_delta_units and mw.kite_delta_units > 0 else ""
                highlights.append(f"首轮施法后拉扯纪律优秀：放完第一套技能 4 秒内迅速后撤进安全距离{delta_s}等第二套 CD，没有站在原地贪平 A。")
            elif mw.kited_after_first_rotation is False and mw.player_died:
                flaws.append(
                    f"放完首轮技能未及时后撤拉扯：施法后 4 秒内与敌方距离未拉开（距离变化 {mw.kite_delta_units or 0:+d} 码），停留在危险近战/先手圈内导致被集火击杀。"
                )

            if mw.my_items_used_cn:
                uniq_it = "、".join(list(dict.fromkeys(mw.my_items_used_cn))[:4])
                highlights.append(f"主动装备响应积极：交火中按出了【{uniq_it}】参与救人/续航。")

            for fu in mw.ally_initiations_followed_up:
                highlights.append(f"团队先手控制链衔接紧凑：{fu}，未给敌方开出BKB/逃生技能的反应缝隙。")

            if mw.enemy_saves_or_bkbs_triggered:
                en_save_s = "；".join(mw.enemy_saves_or_bkbs_triggered[:2])
                if not mw.player_died and mw.gold_swing >= 0:
                    highlights.append(f"成功拉扯度过敌方关键魔免/救人强势帧（{en_save_s}），待其状态结束后完成反收割。")
                elif mw.gold_swing < 0 or mw.player_died:
                    flaws.append(
                        f"敌方关键道具/救人技能博弈提醒（{en_save_s}）：看到敌方亮起 BKB/全能大/神谕大/冰箱时，4 号位应立刻停手留第二套控制并借树林微光/推推拉扯拖过其持续时间，切忌在其无敌帧内硬换。"
                    )

            ally_ex_s = "、".join(mw.ally_key_actions_summary) if mw.ally_key_actions_summary else "常规普攻/无关键大招道具"
            enemy_ex_s = "、".join(mw.enemy_key_actions_summary) if mw.enemy_key_actions_summary else "常规普攻/无关键大招道具"
            exchange_note = f"友军关键技能与道具：{ally_ex_s} ｜ 敌方关键技能与道具：{enemy_ex_s}"

            if mw.stood_ahead_of_frontline or mw.died_first:
                flaws.append(
                    "开团站位越界导致首死减员：4 号位在敌方关键跳刀/先手未露头前绝不能站兵线正面，应藏在侧翼树林比 3 号位靠后一个身位（700~900码）。"
                )

            if mw.cast_on_illusion_count > 0:
                flaws.append(
                    f"关键技能误交敌方幻象（{mw.cast_on_illusion_count} 次）：面对幻象系核心时切忌一照面就把指向性控制扔给第一个冲上来的目标，先看吃 AOE 掉血比例辨出真身再锁控制！"
                )

            for bad_c in mw.cast_on_immune_or_bad_frontline:
                flaws.append(f"技能目标落入敌方减伤/无敌帧：{bad_c}，建议默数其状态结束或转火敌方后排辅助。")

            if mw.unused_available_saves_cn:
                flaws.append(
                    f"保命/回复装死在包里：阵亡时背包已拥有的【{'、'.join(mw.unused_available_saves_cn)}】在本波交火中为 0 释放；挨打第一帧先双击保命装/魔杖往往能多活 4 秒等来队友反救！"
                )

            if mw.window_type == "LANING_EXCHANGE" and mw.damage_taken > mw.damage_dealt + 160 and mw.player_died:
                flaws.append(
                    f"对线换血严重亏损（打出 {mw.damage_dealt} vs 承受 {mw.damage_taken}）：吸引过多小兵仇恨或脱离了己方 3 号位集火距离以一敌二。"
                )

            if not highlights and not mw.player_died:
                highlights.append("团战保持安全站位存活到残局，未给敌方送出突破口。")

            # Verdict tier
            if len(flaws) == 0 or (not mw.player_died and mw.gold_swing >= 500 and len(flaws) <= 1):
                v_tier, v_badge = "EFFECTIVE", "微操执行出色"
            elif mw.died_first or mw.cast_on_illusion_count > 0 or len(flaws) >= 2:
                v_tier, v_badge = "DEVIATED", "存在关键微操失误"
            else:
                v_tier, v_badge = "MIXED", "操作有亮有瑕"

            out.append(
                MicroCoachEvaluation(
                    window_type=mw.window_type,
                    title=mw.title,
                    time_range_str=t_range,
                    outcome_label=mw.outcome_label,
                    verdict_tier=v_tier,
                    verdict_badge=v_badge,
                    positioning_audit=pos_audit,
                    team_exchange_note=exchange_note,
                    operation_highlights=highlights,
                    operation_flaws_and_fixes=flaws,
                )
            )
        return out

    def _evaluate_closing_summary(
        self,
        fb: MatchFeatureBundle,
        report: MatchStrategyReport,
    ) -> ExecutiveClosingSummary:
        valid_scores = [int(v) for v in report.phase_scores.values() if v is not None]
        avg_sc = int(round(sum(valid_scores) / len(valid_scores))) if valid_scores else 72
        if fb.win:
            avg_sc = min(96, avg_sc + 3)

        if avg_sc >= 86:
            grade = "S"
        elif avg_sc >= 81:
            grade = "A"
        elif avg_sc >= 76:
            grade = "A-"
        elif avg_sc >= 71:
            grade = "B+"
        elif avg_sc >= 65:
            grade = "B"
        else:
            grade = "C"

        dur_min = round(fb.duration_sec / 60.0, 1)
        if fb.win:
            verdict = (
                f"本局（{dur_min}分钟胜利 · 综合评级 {grade}）你在 {fb.detected_role} 号位【{fb.hero_cn}】上交出 "
                f"{fb.kills}/{fb.deaths}/{fb.assists}（参战率 {fb.kill_participation*100:.1f}%），"
                f"成功兑现了阵容的前中期节奏与地图资源控制，是团队顺利滚起雪球拿下比赛的关键齿轮。"
            )
        else:
            low_phases = sorted(
                [(k, v) for k, v in report.phase_scores.items() if v is not None],
                key=lambda x: x[1],
            )
            worst_map = {
                "laning": "对线期抗压止损",
                "rotation": "前期游走与神符控制",
                "ahead": "顺风期压制终结",
                "even": "均势期人数差破局",
                "deficit": "逆风期收线与蹲核",
                "dark_vision": "外塔掉光后的暗图安全做眼",
                "teamfight": "团战站位防首死与保命装释放",
            }
            w1 = worst_map.get(low_phases[0][0], "中后期团战生存") if low_phases else "中后期团战生存"
            w2 = worst_map.get(low_phases[1][0], "视野布控") if len(low_phases) > 1 else "视野布控"
            verdict = (
                f"本局（{dur_min}分钟惜败 · 综合评级 {grade}）你前期基础动作（如对线/经验符/开雾响应）底子很好，"
                f"但比赛胜负拐点主要折损在【{w1}】与【{w2}】两个环节——中期关键掉点直接打断了我方阵容原本的强势推进时间窗。"
            )

        # Biggest deviation chapter
        deviated_chs = [c for c in report.chapter_evaluations if c.rating_tier == "DEVIATED"]
        if deviated_chs:
            dc = deviated_chs[0]
            deviation_txt = f"【{dc.time_range_str} {dc.label}】（经济走势 {dc.gold_delta_str}）：{dc.coach_critique}"
        elif report.chapter_evaluations:
            mixed_chs = [c for c in report.chapter_evaluations if c.rating_tier == "MIXED"]
            mc = mixed_chs[0] if mixed_chs else report.chapter_evaluations[-1]
            deviation_txt = f"【{mc.time_range_str} {mc.label}】：{mc.coach_critique}"
        else:
            deviation_txt = report.draft_plan.script_execution_verdict if report.draft_plan else "全程节奏平稳。"

        keep_top2 = [
            f"【{s.title}】{s.fact_evidence}"
            for s in report.strengths[:2]
        ] or ["继续保持积极的参战连接率与7分钟经验符控制意识。"]

        mandates_top2: List[str] = []
        for w in report.weaknesses[:2]:
            drill = w.next_game_drill or w.counterfactual_or_advice
            mandates_top2.append(f"针对【{w.title}】→ 下把铁律：{drill}")
        if not mandates_top2:
            mandates_top2.append("继续把单局阵亡压在 6 次以内，顺风赢团第一时间打魔方与肉山锁死胜局。")

        return ExecutiveClosingSummary(
            overall_grade=grade,
            grade_score=avg_sc,
            one_line_verdict=verdict,
            biggest_script_deviation=deviation_txt,
            top_2_keep_highlights=keep_top2,
            top_2_next_game_mandates=mandates_top2,
        )
