"""Dota 2 Patch 7.42 Hero Tactical Capability Matrix & Ability Chinese Localization (Module 2).
Provides deterministic 6-axis draft evaluation, timing power curves, 2v2 lane archetype classification,
Pos 4 target priority / counter-item rules, and Chinese ability names for `.dem` micro play-by-play logs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from src.constants_zh import get_hero_cn

# Chinese localization for key hero abilities & map mechanics seen in `.dem` CombatLog
ABILITY_CN_NAMES: Dict[str, str] = {
    # Map mechanics
    "ability_lamp_use": "点亮侦查灯台",
    "ability_capture": "占领前哨/建筑",
    "twin_gate_portal_warp": "双生门跨路传送",
    "ability_pluck_famango": "摘取疗伤莲花",
    "attack": "普攻",
    "dota_unknown": "普攻",
    "blood_grenade": "血腥榴弹",
    "sandking_scorpion_strike": "蝎尾刺",
    "scorpion_strike": "蝎尾刺",
    "modifier_earthshaker_fissure_stun": "沟壑眩晕",
    "fissure_stun": "沟壑眩晕",
    "modifier_monkey_king_boundless_strike_stun": "棒击大地眩晕",
    "strike_stun": "棒击大地眩晕",
    "modifier_sandking_impale": "掘地穿刺眩晕",
    "modifier_rubick_telekinesis": "隔空取物控制",
    "modifier_stunned": "眩晕控制",
    "modifier_silence": "沉默控制",
    "modifier_rooted": "缠绕定身",

    # 119 Dark Willow (邪影芳灵)
    "dark_willow_bramble_maze": "荆棘迷宫(Q)",
    "dark_willow_shadow_realm": "暗影之境(W)",
    "dark_willow_cursed_crown": "诅咒王冠(E)",
    "dark_willow_bedlam": "作祟(D)",
    "dark_willow_terrorize": "恐吓(R)",

    # 121 Grimstroke (天涯墨客)
    "grimstroke_dark_artistry": "命运之笔(Q)",
    "grimstroke_ink_creature": "幻影之拥(W)",
    "grimstroke_spirit_walk": "墨涌(E)",
    "grimstroke_ink_over": "浓墨重彩(魔晶)",
    "grimstroke_dark_portrait": "暗绘(A杖)",
    "grimstroke_soul_chain": "缚魂(R)",

    # 123 Hoodwink (森海飞霞)
    "hoodwink_acorn_shot": "橡果智取(Q)",
    "hoodwink_bushwhack": "野地奇袭(W)",
    "hoodwink_scurry": "密林奔走(E)",
    "hoodwink_hunters_boomerang": "猎手回旋镖",
    "hoodwink_decoy": "诱饵幻象",
    "hoodwink_sharpshooter": "神枪在手(R)",
    "hoodwink_sharpshooter_release": "神枪发射(R)",

    # 21 Windranger (风行者)
    "windrunner_shackleshot": "束缚击(Q)",
    "windrunner_powershot": "强力击(W)",
    "windrunner_windrun": "风步(E)",
    "windrunner_gale_force": "狂风之力(魔晶)",
    "windrunner_focusfire": "集中火力(R)",

    # Other common played / allied / enemy heroes
    "magnataur_shockwave": "震荡波",
    "magnataur_empower": "授予力量",
    "magnataur_skewer": "巨角冲撞(拱)",
    "magnataur_horn_toss": "巨角抛物",
    "magnataur_reverse_polarity": "两极反转(猛犸大)",
    "nevermore_shadowraze1": "毁灭阴影(近影压)",
    "nevermore_shadowraze2": "毁灭阴影(中影压)",
    "nevermore_shadowraze3": "毁灭阴影(远影压)",
    "nevermore_requiem": "魂之挽歌(影魔大)",
    "earthshaker_fissure": "沟壑(F)",
    "earthshaker_enchant_totem": "强化图腾",
    "earthshaker_echo_slam": "回音击(小牛大)",
    "shadow_demon_disruption": "崩裂禁锢(关)",
    "shadow_demon_disseminate": "散播",
    "shadow_demon_shadow_poison": "暗影剧毒",
    "shadow_demon_demonic_cleanse": "邪恶净化",
    "shadow_demon_demonic_purge": "邪恶净化(毒狗大)",
    "sandking_burrowstrike": "掘地穿刺(沙王刺)",
    "sandking_sand_storm": "沙尘暴",
    "sandking_stinger": "毒刺",
    "sandking_epicenter": "地震(沙王大)",
    "phantom_lancer_spirit_lance": "灵魂之矛",
    "phantom_lancer_doppelganger": "神行百变",
    "winter_wyvern_arctic_burn": "严寒烧灼",
    "winter_wyvern_splinter_blast": "碎裂冲击",
    "winter_wyvern_cold_embrace": "极寒之拥(冰箱)",
    "winter_wyvern_winters_curse": "寒冬诅咒(冰龙大)",
    "omniknight_purification": "洗礼",
    "omniknight_martyr": "驱逐(魔免/强驱)",
    "omniknight_hammer_of_purity": "纯洁之锤",
    "omniknight_guardian_angel": "守护天使(全能大)",
    "rubick_telekinesis": "隔空取物(举)",
    "rubick_fade_bolt": "弱化能流",
    "rubick_spell_steal": "技能窃取",
    "skeleton_king_hellfire_blast": "冥火暴击(锤)",
    "skeleton_king_mortal_strike": "本命一击",
    "skeleton_king_reincarnation": "重生",
    "zuus_arc_lightning": "弧形闪电",
    "zuus_lightning_bolt": "雷击",
    "zuus_heavenly_jump": "神圣一跳",
    "zuus_thundergods_wrath": "雷神之怒(宙斯大)",
    "phantom_assassin_stifling_dagger": "窒碍短匕",
    "phantom_assassin_phantom_strike": "幻影突袭",
    "phantom_assassin_blur": "魅影无形",
    "pangolier_swashbuckle": "虚张声势",
    "pangolier_shield_crash": "甲盾冲击",
    "pangolier_gyroshell": "地雷滚滚(开车)",
    "monkey_king_boundless_strike": "棒击大地(板)",
    "monkey_king_tree_dance": "丛林之舞",
    "monkey_king_primal_spring": "乾坤之跃",
    "monkey_king_wukongs_command": "猴子猴孙(大圣大)",
    "shadow_shaman_ether_shock": "苍穹震击",
    "shadow_shaman_voodoo": "妖术(变羊)",
    "shadow_shaman_shackles": "枷锁(拉)",
    "shadow_shaman_mass_serpent_ward": "群蛇守卫(蛇棒)",
    "nyx_assassin_impale": "穿刺",
    "nyx_assassin_jolt": "心灵震爆",
    "nyx_assassin_spiked_carapace": "尖刺外壳",
    "nyx_assassin_vendetta": "复仇(隐身破隐)",
    "faceless_void_time_walk": "时间漫游",
    "faceless_void_time_dilation": "时间膨胀",
    "faceless_void_chronosphere": "时间结界(虚空罩大)",
    "faceless_void_time_zone": "时间结界/逆转领域",
    "lich_frost_nova": "寒霜爆发",
    "lich_frost_shield": "寒霜魔盾",
    "lich_sinister_gaze": "邪恶凝视(拉)",
    "lich_chain_frost": "连环霜冻(冰球)",
    "pudge_meat_hook": "肉钩",
    "pudge_rot": "腐烂",
    "pudge_dismember": "肢解(咬)",
    "lycan_summon_wolves": "召狼",
    "lycan_howl": "嗥叫",
    "lycan_shapeshift": "变身",
    "puck_illusory_orb": "幻象法球",
    "puck_waning_rift": "新月之痕(沉默)",
    "puck_phase_shift": "相位转移",
    "puck_dream_coil": "梦境缠绕(帕克大)",
    "luna_lucent_beam": "月光",
    "luna_eclipse": "月蚀(露娜大)",
    "witch_doctor_paralyzing_cask": "麻痹药剂(弹弹乐)",
    "witch_doctor_voodoo_restoration": "巫毒疗法",
    "witch_doctor_maledict": "诅咒",
    "witch_doctor_death_ward": "死亡守卫",
    "ancient_apparition_cold_feet": "寒霜之足",
    "ancient_apparition_ice_vortex": "冰霜漩涡",
    "ancient_apparition_ice_blast": "冰晶爆轰(冰魂大)",
    "abaddon_death_coil": "迷雾缠绕",
    "abaddon_aphotic_shield": "无光之盾(强驱盾)",
    "abaddon_borrowed_time": "回光返照",
    "spirit_breaker_charge_of_darkness": "暗影冲刺",
    "spirit_breaker_bulldoze": "威吓",
    "spirit_breaker_nether_strike": "幽冥一击",
    "sven_storm_bolt": "风暴之拳(锤)",
    "sven_war_cry": "战吼",
    "sven_gods_strength": "神之力量",
    "lion_impale": "裂地尖刺",
    "lion_voodoo": "妖术(变羊)",
    "lion_finger_of_death": "死亡一指",
    "tidehunter_gush": "巨浪",
    "tidehunter_anchor_smash": "锚击",
    "tidehunter_ravage": "毁灭(潮汐大)",
    "rubick_telekinesis_land": "隔空取物落点",
    "telekinesis_land": "隔空取物落点",
    "necrolyte_death_pulse": "死亡脉冲",
    "death_pulse": "死亡脉冲",
    "clinkz_searing_arrows": "灼热之箭",
    "searing_arrows": "灼热之箭",
    "templar_assassin_meld": "隐匿(折光破隐)",
    "assassin_meld": "隐匿(折光破隐)",
    "templar_assassin_psi_blades": "灵能之刃",
    "psi_blades": "灵能之刃",
    "oracle_purifying_flames": "涤罪之焰",
    "purifying_flames": "涤罪之焰",
    "ogre_magi_ignite": "引燃",
    "magi_ignite": "引燃",
    "axe_culling_blade": "淘汰之刃(斩)",
    "culling_blade": "淘汰之刃(斩)",
    "techies_suicide": "爆破起飞(自爆)",
    "techies_land_mines": "感应地雷",
    "land_mines": "感应地雷",
    "juggernaut_blade_fury": "剑刃风暴",
    "blade_fury": "剑刃风暴",
    "juggernaut_omni_slash": "无敌斩",
    "omni_slash": "无敌斩",
    "arc_warden_spark_wraith": "闪光幽魂",
    "spark_wraith": "闪光幽魂",
    "arc_warden_flux": "乱流",
    "warden_flux": "乱流",
    "modifier_black_king_bar_immune": "黑皇杖魔免(BKB)",
    "black_king_bar_immune": "黑皇杖魔免(BKB)",
    "bar_immune": "黑皇杖魔免(BKB)",
    # Additional common allied & enemy hero abilities for 10-hero combat replay & logs
    "razor_plasma_field": "等离子场",
    "razor_static_link": "静电连接(抽攻)",
    "razor_eye_of_the_storm": "风暴之眼(剃刀大)",
    "queenofpain_shadow_strike": "暗影突袭(毒镖)",
    "queenofpain_blink": "闪烁(B)",
    "queenofpain_scream_of_pain": "痛苦尖叫",
    "queenofpain_sonic_wave": "超声冲击波(女王大)",
    "weaver_the_swarm": "蝗虫群",
    "weaver_shukuchi": "缩地",
    "weaver_time_lapse": "时光倒流(蚂蚁大)",
    "treant_natures_grasp": "自然的卷握",
    "treant_leech_seed": "寄生种子",
    "treant_living_armor": "活体护甲",
    "treant_overgrowth": "疯狂生长(大树大)",
    "necrolyte_ghost_shroud": "幽魂护罩",
    "necrolyte_reapers_scythe": "死神镰刀(NEC大)",
    "clinkz_strafe": "扫射",
    "clinkz_tar_bomb": "焦油炸弹",
    "clinkz_death_pact": "死亡契约",
    "clinkz_skeleton_walk": "骨隐步",
    "clinkz_burning_barrage": "炽烈火雨",
    "templar_assassin_refraction": "折光",
    "templar_assassin_psionic_trap": "灵能陷阱",
    "templar_assassin_trap": "引爆陷阱",
    "oracle_fortunes_end": "气运之末",
    "oracle_fates_edict": "命运敕令(魔免缴械)",
    "oracle_rain_of_destiny": "天命之雨",
    "oracle_false_promise": "虚妄之诺(神谕大)",
    "ogre_magi_fireblast": "火焰爆轰",
    "ogre_magi_unrefined_fireblast": "未精通火焰爆轰",
    "ogre_magi_bloodlust": "嗜血术",
    "ogre_magi_smash": "烈火护盾",
    "axe_berserkers_call": "狂战士之吼(吼)",
    "axe_battle_hunger": "战斗饥渴",
    "axe_counter_helix": "反击螺旋",
    "beastmaster_wild_axes": "野性之斧",
    "beastmaster_call_of_the_wild_boar": "野性呼唤(豪猪)",
    "beastmaster_call_of_the_wild_hawk": "野性呼唤(战鹰)",
    "beastmaster_primal_roar": "原始咆哮(兽王吼)",
    "dragon_knight_breathe_fire": "火焰气息",
    "dragon_knight_dragon_tail": "神龙摆尾(龙骑晕)",
    "dragon_knight_elder_dragon_form": "古龙形态(变龙)",
    "dragon_knight_fireball": "火球",
    "juggernaut_healing_ward": "治疗守卫(棒子)",
    "juggernaut_swift_slash": "迅风斩",
    "tiny_avalanche": "山崩(V)",
    "tiny_toss": "投掷(T)",
    "tiny_tree_grab": "抓树",
    "tiny_tree_throw": "扔树",
    "spectre_spectral_dagger": "幽鬼之刃",
    "spectre_reality": "降临",
    "spectre_shadow_step": "暗影步(幽鬼切)",
    "spectre_haunt": "鬼影重重(幽鬼大)",
    "primal_beast_onslaught": "突踏(冲)",
    "primal_beast_trample": "践踏",
    "primal_beast_uproar": "咤",
    "primal_beast_rock_throw": "投石",
    "primal_beast_pulverize": "捶击(兽大招)",
    "techies_sticky_bomb": "粘性炸弹",
    "techies_reactive_tazer": "活性电击",
    "arc_warden_magnetic_field": "磁场(闪避罩)",
    "arc_warden_tempest_double": "风暴双雄(电狗分身)",
    "mars_spear": "战神迅矛(钉)",
    "mars_gods_rebuke": "神之谴戒(盾击)",
    "mars_bulwark": "护身甲盾",
    "mars_arena_of_blood": "热血竞技场(马尔斯框)",
    "slark_dark_pact": "黑暗契约",
    "slark_pounce": "突袭(跳)",
    "slark_shadow_dance": "暗影之舞(小鱼大)",
    "disruptor_thunder_strike": "雷霆之击",
    "disruptor_glimpse": "恶念瞥视(D)",
    "disruptor_kinetic_field": "动能立场(框)",
    "disruptor_static_storm": "静态风暴(萨尔大)",
    "silencer_ arcane_curse": "奥术诅咒",
    "silencer_arcane_curse": "奥术诅咒",
    "silencer_last_word": "遗言",
    "silencer_global_silence": "全领域静默(沉默大)",
    "centaur_hoof_stomp": "马蹄践踏(踩)",
    "centaur_double_edge": "双刃剑",
    "centaur_stampede": "奔袭冲撞(人马大)",
    "kunkka_torrent": "洪流",
    "kunkka_x_marks_the_spot": "X标记",
    "kunkka_ghostship": "幽灵船(船长大)",
    "doom_bringer_scorched_earth": "焦土",
    "doom_bringer_infernal_blade": "阎刃",
    "doom_bringer_doom": "末日(Doom大)",
    "rattletrap_battery_assault": "弹幕冲击",
    "rattletrap_power_cogs": "能量齿轮",
    "rattletrap_rocket_flare": "照明火箭",
    "rattletrap_hookshot": "发射钩爪(发条钩)",
}

# Explicit high-precision overrides for frequently encountered heroes:
# (initiation, counter_save, aoe_waveclear, tower_push, pickoff_mobility, late_scaling, is_ranged, lane_strength, tags)
HERO_TACTICAL_OVERRIDES: Dict[int, Tuple[int, int, int, int, int, int, bool, int, Set[str]]] = {
    119: (7, 7, 6, 3, 7, 5, True, 8, {"ranged_lane_bully", "elusive_save"}),             # 邪影芳灵
    121: (6, 7, 8, 4, 6, 6, True, 7, {"ranged_lane_bully", "combo_amplifier"}),          # 天涯墨客
    123: (7, 5, 7, 3, 8, 5, True, 8, {"ranged_lane_bully", "break_passive"}),            # 森海飞霞
    21:  (7, 5, 5, 7, 8, 7, True, 8, {"ranged_lane_bully", "single_target_focus"}),      # 风行者
    97:  (10, 5, 7, 5, 8, 7, False, 6, {"blink_aoe_initiator", "reposition"}),           # 马格纳斯
    11:  (4, 2, 8, 8, 5, 7, True, 8, {"midgame_tempo_core", "tower_melter"}),            # 影魔
    7:   (9, 5, 10, 3, 7, 6, False, 5, {"blink_aoe_initiator", "anti_illusion"}),        # 撼地者
    79:  (6, 10, 6, 3, 5, 7, True, 7, {"hard_dispel_save", "purge_bkb"}),                # 暗影恶魔
    16:  (9, 3, 9, 4, 8, 6, False, 7, {"blink_aoe_initiator", "aoe_magic_burst"}),       # 沙王
    12:  (4, 4, 5, 6, 7, 10, False, 5, {"illusion_swarm", "physical_burst_jumper", "hard_late_carry"}),  # 幻影长矛手
    112: (7, 10, 7, 3, 4, 7, True, 7, {"hard_dispel_save", "high_healing_sustain", "anti_clump_ult"}),   # 寒冬飞龙
    57:  (3, 9, 4, 4, 3, 6, False, 7, {"hard_dispel_save", "high_healing_sustain", "physical_immunity"}),# 全能骑士
    86:  (7, 6, 7, 3, 6, 7, True, 7, {"spell_steal_threat"}),                            # 拉比克
    42:  (6, 4, 5, 7, 5, 8, False, 7, {"frontline_reincarnation"}),                      # 冥魂大帝
    22:  (3, 2, 9, 3, 5, 7, True, 7, {"global_vision_deward", "aoe_magic_burst"}),       # 宙斯
    44:  (4, 3, 5, 6, 9, 9, False, 5, {"physical_burst_jumper", "hard_late_carry"}),     # 幻影刺客
    120: (8, 5, 8, 4, 8, 6, False, 6, {"blink_aoe_initiator", "backline_disruptor"}),    # 石鳞剑士
    114: (7, 3, 7, 6, 8, 8, False, 9, {"physical_burst_jumper", "melee_lane_dominator"}),# 齐天大圣
    27:  (8, 4, 6, 9, 6, 5, True, 8, {"instant_hex_catch", "tower_melter"}),             # 暗影萨满
    88:  (8, 4, 5, 2, 9, 5, False, 4, {"skillshot_hook_pickoff", "invis_burst_hunter"}), # 司夜刺客
    41:  (9, 3, 6, 6, 7, 10, False, 6, {"blink_aoe_initiator", "hard_late_carry"}),      # 虚空假面
    31:  (6, 7, 8, 3, 4, 5, True, 8, {"ranged_lane_bully", "aoe_magic_burst"}),          # 巫妖
    14:  (8, 6, 5, 3, 7, 6, False, 6, {"skillshot_hook_pickoff", "bkb_pierce_disable"}), # 帕吉
    77:  (5, 2, 4, 10, 8, 6, False, 7, {"physical_burst_jumper", "zoo_push_tempo"}),     # 狼人
    13:  (8, 5, 8, 4, 9, 7, True, 7, {"pickoff_elusive", "blink_aoe_initiator"}),        # 帕克
    48:  (4, 2, 8, 9, 4, 8, True, 7, {"tower_melter", "hard_late_carry"}),               # 露娜
    30:  (6, 6, 8, 4, 4, 6, True, 8, {"high_healing_sustain", "ranged_lane_bully"}),     # 巫医
    68:  (4, 3, 7, 2, 4, 6, True, 7, {"anti_heal_ult"}),                                 # 远古冰魄
    102: (3, 10, 4, 5, 4, 6, False, 7, {"hard_dispel_save", "high_healing_sustain"}),    # 亚巴顿
    29:  (9, 5, 8, 4, 4, 6, False, 7, {"blink_aoe_initiator", "frontline_tank"}),        # 潮汐猎人
    71:  (8, 3, 5, 2, 10, 5, False, 6, {"skillshot_hook_pickoff", "global_charge"}),     # 裂魂人
    18:  (6, 4, 7, 7, 6, 8, False, 7, {"physical_burst_jumper", "armor_aura"}),          # 斯温
}


def get_ability_cn(ability_key: str) -> str:
    if not ability_key:
        return "技能"
    if ability_key in ABILITY_CN_NAMES:
        return ABILITY_CN_NAMES[ability_key]
    cleaned = ability_key
    for prefix in ("npc_dota_hero_", "item_", "modifier_"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
    if cleaned in ABILITY_CN_NAMES:
        return ABILITY_CN_NAMES[cleaned]
    # Strip leading hero slug if present (e.g. "dark_willow_bramble_maze" -> "bramble_maze")
    parts = cleaned.split("_")
    if len(parts) >= 3:
        return "_".join(parts[-2:])
    return cleaned


class HeroTacticalDB:
    def __init__(self, constants_dir: Path | str = "data/raw/constants") -> None:
        self.raw_heroes: Dict[int, Dict[str, Any]] = {}
        h_path = Path(constants_dir) / "heroes.json"
        if h_path.exists():
            try:
                data = json.loads(h_path.read_text(encoding="utf-8"))
                entries = data.values() if isinstance(data, dict) else data
                for h in entries:
                    hid = int(h.get("id", 0))
                    if hid:
                        self.raw_heroes[hid] = h
            except Exception:
                pass

    def get_hero_profile(self, hero_id: int) -> Dict[str, Any]:
        cn = get_hero_cn(hero_id)
        if hero_id in HERO_TACTICAL_OVERRIDES:
            ini, sav, aoe, psh, pck, lat, rng, ln_str, tags = HERO_TACTICAL_OVERRIDES[hero_id]
            return {
                "hero_id": hero_id,
                "hero_cn": cn,
                "initiation": ini,
                "counter_save": sav,
                "aoe_waveclear": aoe,
                "tower_push": psh,
                "pickoff_mobility": pck,
                "late_scaling": lat,
                "is_ranged": rng,
                "lane_strength": ln_str,
                "tags": set(tags),
            }

        # Dynamic fallback from OpenDota `heroes.json` roles & attack_type
        rh = self.raw_heroes.get(hero_id, {})
        roles = set(rh.get("roles") or [])
        is_ranged = str(rh.get("attack_type", "")) == "Ranged"
        ini = 8 if "Initiator" in roles else (6 if "Disabler" in roles else 4)
        sav = 7 if "Support" in roles else (6 if "Escape" in roles else 3)
        aoe = 8 if "Nuker" in roles else 5
        psh = 8 if "Pusher" in roles else (6 if "Carry" in roles else 4)
        pck = 8 if "Escape" in roles else (7 if "Initiator" in roles else 5)
        lat = 9 if "Carry" in roles else (6 if "Durable" in roles else 5)
        ln_str = 7 if is_ranged else 6
        tags: Set[str] = set()
        if "Initiator" in roles and "Disabler" in roles:
            tags.add("blink_aoe_initiator")
        if "Carry" in roles and not is_ranged:
            tags.add("physical_burst_jumper")
        return {
            "hero_id": hero_id,
            "hero_cn": cn,
            "initiation": ini,
            "counter_save": sav,
            "aoe_waveclear": aoe,
            "tower_push": psh,
            "pickoff_mobility": pck,
            "late_scaling": lat,
            "is_ranged": is_ranged,
            "lane_strength": ln_str,
            "tags": tags,
        }
