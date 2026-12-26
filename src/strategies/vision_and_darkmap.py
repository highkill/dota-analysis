"""Phase 5 Vision Lifecycle & Scenario E (Safe Warding When Outer Towers Are Lost) (`src/strategies/vision_and_darkmap.py`)."""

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


class VisionAndDarkMapStrategy(AnalysisStrategy):
    strategy_id = "vision_and_darkmap"
    phase_label = "5 & 3E. 视野生命周期与外塔掉光后的暗图安全做眼"

    def evaluate(
        self,
        fb: MatchFeatureBundle,
        guide: Optional[Dict[str, Any]] = None,
    ) -> tuple[Optional[int], List[StrategyFinding]]:
        if fb.data_tier == "L1_BASIC":
            return None, []

        findings: List[StrategyFinding] = []
        score = 72

        obs_wards = [w for w in fb.wards if w.ward_type == "observer"]
        sen_wards = [w for w in fb.wards if w.ward_type == "sentry"]
        obs_with_life = [w for w in obs_wards if w.lifespan_sec is not None]
        avg_life = (sum(w.lifespan_sec for w in obs_with_life) / len(obs_with_life)) if obs_with_life else None
        fast_dewarded = [w for w in obs_wards if w.was_dewarded_early and (w.lifespan_sec or 999) <= 90]

        sen_cnt = fb.sen_placed if fb.sen_placed is not None else len(sen_wards)
        obsk_cnt = fb.obs_killed or 0
        hit_rate = (obsk_cnt / max(1, sen_cnt)) if sen_cnt > 0 else 0.0

        # 1. Observer Lifespan & Cliff Ward Habit
        if avg_life is not None:
            if avg_life >= 240.0 and len(fast_dewarded) <= 1:
                score += 10
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.STRENGTH,
                        title=f"假眼点位隐蔽性高，平均存活长达 {avg_life:.0f} 秒（满分 360 秒）",
                        attribution=AttributionSource.PROACTIVE,
                        fact_evidence=f"本局共插假眼 {len(obs_wards)} 颗，平均存活 {avg_life:.0f} 秒，90秒内被秒反仅 {len(fast_dewarded)} 颗。",
                        why_chain="避开常规固定高台眼位能让假眼提供长达 4~6 分钟的连续敌方动向信息，远胜插高台 20 秒被反还送对手 200+ 金经验。",
                        counterfactual_or_advice="继续保持混合使用树林缺口非标眼与路灯眼的布控习惯。",
                        severity=7.2,
                    )
                )
            elif len(fast_dewarded) >= 2 or avg_life < 165.0:
                score -= 9
                cliff_dew = sum(1 for w in fast_dewarded if w.is_cliff_pillar)
                fd_examples = "、".join(
                    f"{fmt_clock(w.placed_sec)}于{w.zone_cn}(仅活{w.lifespan_sec}s被{w.destroyed_by_cn or '敌方'}反掉)"
                    for w in fast_dewarded[:3]
                )
                findings.append(
                    StrategyFinding(
                        strategy_id=self.strategy_id,
                        phase=self.phase_label,
                        polarity=FindingPolarity.WEAKNESS,
                        title=f"假眼过早被秒反（{len(fast_dewarded)} 颗假眼存活不足 90 秒）",
                        attribution=AttributionSource.EXECUTION_GAP,
                        fact_evidence=(
                            f"假眼平均存活 {avg_life:.0f} 秒；其中 {len(fast_dewarded)} 颗刚插即被反（{cliff_dew} 颗为标准高台眼）：{fd_examples}。"
                        ),
                        why_chain="在敌方视野下插眼或习惯性只插圆形固定眼台 → 敌方辅助一颗真眼必查高台，不仅瞬间黑图还白送高额反眼赏金。",
                        counterfactual_or_advice="把假眼从高台圆盘往外挪 400~600 码插在楼梯口或侧边树林砍树位，虽少 15% 视野面积，但能躲过 80% 的高台真眼活满 6 分钟！",
                        next_game_drill="中后期插假眼刻意避开画有眼睛图案的圆形高台，改插高台下楼梯口或树林交界处。",
                        severity=7.6,
                        referenced_timestamps_sec=[w.placed_sec for w in fast_dewarded[:3]],
                    )
                )

        # 2. Sentry Deward Hit-Rate Efficiency ("Poverty Pos 5.5" check)
        if sen_cnt >= 9 and hit_rate < 0.22:
            score -= 10
            wasted_gold = max(0, (sen_cnt - obsk_cnt * 2 - 2) * 50)
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title=f"【真眼盲排空耗】买插 {sen_cnt} 颗真眼仅反到 {obsk_cnt} 颗假眼（命中率 {hit_rate*100:.1f}%）",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=f"全场插下真眼 {sen_cnt} 颗、反掉敌方假眼 {obsk_cnt} 颗，估算无效空排损耗约 {wasted_gold} 金。",
                    why_chain="4 号位无依据随手往各个高台铺真眼猜奖，既掏空了自己合微光/推推的存款，又在驻足打眼台时暴露自身位置。",
                    counterfactual_or_advice="只在三种确定信号下插排眼真眼：1) 看到敌方辅助背包假眼刚少1颗；2) 敌方突然在无兵线处隔雾精准先手你们；3) 准备打肉山/魔方前扫场。",
                    next_game_drill="单局 4 号位买真眼控制在 5~8 颗以内，把省下的 400 金投入首件救人装。",
                    severity=8.1,
                )
            )
        elif obsk_cnt >= 3 and hit_rate >= 0.30:
            score += 9
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title=f"反眼嗅觉敏锐：用 {sen_cnt} 颗真眼精准拔除 {obsk_cnt} 颗敌方假眼（命中率 {hit_rate*100:.0f}%）",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=f"成功反掉敌方假眼 {obsk_cnt} 颗，真眼投资回报率极高。",
                    why_chain="高命中率反眼不仅净赚反眼高额赏金补肥自己，更直接拔掉了敌方赖以抓人的信息源。",
                    counterfactual_or_advice="继续保持通过敌方走位异常推断眼位的精准反眼习惯！",
                    severity=7.4,
                )
            )

        # 3. Scenario E: Safe Warding After Outer T1 Towers Fall (`all_t1_fallen == True`)
        dark_warding_deaths = [d for d in fb.deaths_list if d.all_t1_fallen and d.warding_within_20s_before]
        dark_obs = [w for w in obs_wards if w.all_t1_fallen]
        smoke_dark_obs = [w for w in dark_obs if w.placed_near_smoke]
        unorthodox_dark_obs = [w for w in dark_obs if not w.is_cliff_pillar and not w.was_dewarded_early]

        if dark_warding_deaths:
            score -= 14
            dw_ts = [d.time_sec for d in dark_warding_deaths[:3]]
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.WEAKNESS,
                    title=f"【暗图做眼送头】外塔失守后孤身进黑区插/排眼并在 20 秒内被抓死（{len(dark_warding_deaths)} 次）",
                    attribution=AttributionSource.EXECUTION_GAP,
                    fact_evidence=(
                        f"己方中一塔与边路外塔告破后，你在 {', '.join(fmt_clock(t) for t in dw_ts)} 刚插下真/假眼不到 20 秒即遭敌方击杀。"
                    ),
                    why_chain=(
                        "外塔掉光后河道与主野区入口已沦为敌方控制区；在敌方核心地图消失时独自摸黑去插眼，等于肉身撞进敌方蹲人的怀里，死后眼也立刻被顺手反掉（人眼双亡）。"
                    ),
                    counterfactual_or_advice=(
                        "【外塔掉光不送头做眼三铁律】：\n"
                        "1) 绝不独行做深眼——必须借全队开雾（Smoke）抓人时顺路在身后落非标眼，一旦破雾立刻后撤；\n"
                        "2) 没雾时只做“防绕后底线眼”：插在己方二塔侧翼树林缺口、高地外沿兵线路灯位（只看对面来不来抓，不贪河道高台）；\n"
                        "3) 上高坡前先用墨客Q(墨迹探人)/风行W(开树探路)/小花仙荆棘/松鼠Q探草丛！"
                    ),
                    next_game_drill="外塔掉光后想去插眼时，先看小地图：敌方超过 3 人黑头像且我没开雾？立刻停步退回二塔线插路灯眼！",
                    severity=9.3,
                    referenced_timestamps_sec=dw_ts,
                )
            )
        elif dark_obs and (smoke_dark_obs or unorthodox_dark_obs):
            score += 8
            findings.append(
                StrategyFinding(
                    strategy_id=self.strategy_id,
                    phase=self.phase_label,
                    polarity=FindingPolarity.STRENGTH,
                    title="外塔失守后暗图做眼纪律严明（零做眼暴毙，善用开雾眼与非标眼）",
                    attribution=AttributionSource.PROACTIVE,
                    fact_evidence=(
                        f"外塔告破期间共布下假眼 {len(dark_obs)} 颗（其中借开雾掩护落眼 {len(smoke_dark_obs)} 颗、"
                        f"高存活非标草丛/路灯眼 {len(unorthodox_dark_obs)} 颗），期间 0 次因做眼在20秒内被抓死。"
                    ),
                    why_chain="暗图期保住自己性命并立住非标路灯视野，是团队逆风抓敌方带线落单翻盘的前提。",
                    counterfactual_or_advice="继续坚持“无雾不深插、暗图不摸高台”的安全视野纪律。",
                    severity=7.5,
                )
            )

        return max(25, min(96, score)), findings
