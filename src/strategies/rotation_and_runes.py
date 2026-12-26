"""Phase 2 Roaming, Runes, Wisdom Shrine, Twin Gate & Stacking Strategy (`src/strategies/rotation_and_runes.py`)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.features.entities import MatchFeatureBundle
from src.strategies.base import (
    AnalysisStrategy,
    AttributionSource,
    FindingPolarity,
    StrategyFinding,
    fmt_clock,
)


class RotationAndRunesStrategy(AnalysisStrategy):
    strategy_id = "rotation_and_runes"
    phase_label = "2. 游走期节点：控符、智慧神符、双生门与囤野 (04:00–14:00)"

    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        if fb.rotation is None:
            return None, []

        rot = fb.rotation
        findings: List[StrategyFinding] = []
        score = 68

        # 1. 7:00 & 14:00 Wisdom Rune control
        if rot.team_secured_7m_wisdom:
            score += 10
            wis_ts = [t for t in rot.wisdom_runes_claimed_sec if 410 <= t <= 520]
            ts_note = f"（由你在 {fmt_clock(wis_ts[0])} 亲自控下）" if wis_ts else "（团队准时控下）"
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="7 分钟首颗智慧神符（经验节点）精准拿下",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"第一波 7:00 智慧神符成功收入囊中{ts_note}；14 分钟智慧神符状态：{'已拿下' if rot.team_secured_14m_wisdom else '未记录拾取'}。",
                    why_chain="7 分钟经验符决定 4 号位能否在 7:30 第一时间跳到 6 级学出大招（如小花仙恐吓、墨客缚魂），直接决定 8 分钟河道符团战的胜负。",
                    counterfactual_or_advice="继续保持 06:45 提前清线往经验神龛落位的节奏，顺风甚至可配合3号位直接入侵抢敌方7分钟经验符。",
                    severity=7.5,
                    referenced_timestamps_sec=wis_ts,
                )
            )
        else:
            score -= 9
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="丢失 7:00 关键智慧神符，导致辅助到 6 级大招期延后",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence="06:50–08:30 期间己方全队无拾取智慧神符记录。",
                    why_chain="未提前在 6:40 往劣势路神龛回靠 → 不仅少吃巨额经验导致 8~10 分钟没大招接团，若被敌方4/5号位偷走还会让敌方辅助双双先到 6 级碾压节奏。",
                    counterfactual_or_advice="6 分钟控完中路神符无论游中成功与否，06:35 必须掉头回边路抢占经验符地形。",
                    next_game_drill="定死闹钟习惯：6:00 看中路符，6:40 必站到劣势路智慧神符点位。",
                    severity=7.6,
                )
            )

        # 2. River runes (4/6/8/10m) & Twin Gate rotations
        if rot.river_runes_12m or rot.twin_gate_uses >= 1:
            score += 7
            r_str = "、".join(f"{fmt_clock(r['time_sec'])}{r['rune_cn']}" for r in rot.river_runes_12m[:4]) or "协防河道"
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="河道控符与双生门跨路联动意识活跃",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"前 12 分钟控符记录：{r_str}；双生门引导传送 {rot.twin_gate_uses} 次，前期跨路产生击杀/助攻 {rot.early_other_lane_kills_assists} 次，全场 TP 使用 {rot.tp_uses_total} 次。",
                    why_chain="控住 4/6/8 分钟水符/功能符能直接打断敌方中单魔瓶续航，帮己方中单赢下中路并辐射全局。",
                    counterfactual_or_advice="保持游走后留一张 TP 随时反蹲敌方冲塔的习惯。",
                    severity=6.0,
                    referenced_timestamps_sec=[int(r["time_sec"]) for r in rot.river_runes_12m[:4]],
                )
            )
        else:
            score -= 5
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="前 12 分钟河道神符与双生门跨路游走零记录",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence="前 12 分钟未拾取任何河道水符/功能符，且双生门使用次数为 0。",
                    why_chain="4 号位前 10 分钟完全不碰中路符点与双生门，会让敌方中单肆无忌惮控满魔瓶、敌方优势路毫无背后压力。",
                    counterfactual_or_advice="哪怕边路走不开，至少在 05:50 帮中单抢/打掉上河道第一个功能符（6分钟神符往往直接送出中路单杀）。",
                    next_game_drill="05:45 必往河道符点靠一步帮中单控 6:00 第一波功能符。",
                    severity=6.1,
                )
            )

        # 3. Camp stacking & Watcher captures
        if rot.watcher_captures >= 6:
            score += 6
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title=f"地图侦查灯台（Watcher）控制力极强（点亮 {rot.watcher_captures} 次）",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"全场主动占领/点亮侦查灯台 {rot.watcher_captures} 次，免费提供大范围野区入口预警视野。",
                    why_chain="灯台是不占假眼配额的零成本持续视野，高频翻灯能极大压缩敌方开雾绕后路径。",
                    counterfactual_or_advice="继续保持路过三角区与主野区随手翻灯的好习惯！",
                    severity=6.3,
                )
            )

        if rot.total_stacks >= 2:
            score += 5
            mins_s = "、".join(f"{m}分" for m in rot.stack_minutes[:5])
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title=f"顺路囤野节奏良好（共囤野 {rot.total_stacks} 组）",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"在 {mins_s or '前中期'} 顺路完成 {rot.total_stacks} 组囤野，为大哥提速同时获取辅助囤野赏金。",
                    why_chain="每组囤野可为你提供 30% 额外金钱经验回馈，是 4 号位不抢线也能 15 分钟出首件装的稳定收入源。",
                    counterfactual_or_advice="墨客Q/风行W/松鼠Q均可在 xx:53 远距离无伤双拉三角区。",
                    severity=5.8,
                )
            )
        elif rot.total_stacks == 0 and fb.duration_sec >= 1500:
            score -= 6
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title="全场 0 囤野，浪费了远程技能 4 号位的免费补经济渠道",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence="整场比赛 `camps_stacked` 为 0 组。",
                    why_chain="从河道回边路或控经验符途经三角区时未看秒表 → 既少了 200~400 金囤野回馈，也让己方核心中期少一波爆发发育。",
                    counterfactual_or_advice="6~14 分钟路过三角区时养成 xx:45 看右上角时间的肌肉记忆，用远程技能双拉远古+大野。",
                    next_game_drill="每局前 15 分钟强制自己至少在三角区顺路囤 2 组远古/大野。",
                    severity=5.9,
                )
            )

        return max(25, min(96, score)), findings
