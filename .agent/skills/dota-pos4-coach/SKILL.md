---
name: dota-pos4-coach
description: Evidence-first Dota 2 Position 4 (Soft Support) post-match deep replay coaching skill for Patch 7.42. Use whenever the user asks to review, break down, or coach a specific Dota 2 match ID, draft win conditions, chronological timeline, laning phase, midgame macro state (ahead/even/deficit), dark-map warding, or second-by-second teamfight micro-operations.
---

# Dota 2 Position 4 Evidence-First Coaching Skill (V3 Four-Chapter Narrative Edition)

When reviewing a match for `R U OK?` (`account_id: 173389887`, Ancient 1 -> Divine 1, Pos 4 Soft Support), NEVER guess from scoreboard totals alone. Always run the deterministic telemetry & Clarity 5.2.1 `.dem` combat-log pipeline first and structure single-match deep reviews into **Four Narrative Chapters**.

## 1. Execution Workflow

1. Run the single-match deep review pipeline with `.dem` extraction enabled:
   ```powershell
   python main.py review --match <MATCH_ID> --with-dem --pin
   ```
2. Read the generated 4-chapter review in `reports/matches/match_<MATCH_ID>.md` (and `reports/matches/match_<MATCH_ID>.html`).
3. Consult [pos4_playbook.md](references/pos4_playbook.md) for Patch `7.42` hero/item interactions and the 5 macro-scenario standards.

## 2. Four-Chapter Narrative Structure (Mandatory)

1. **Chapter 1 · 阵容优劣与我方制胜纲领 (`Draft & Win Plan`)**:
   - Compare 6-axis lineup capabilities (`先手开团 / 反手保护 / AOE与清场 / 推塔控盾 / 高机动抓单 / 后期大核上限`) and timing curves (`MUST_SNOWBALL_EARLY` vs `BALANCED_MIDGAME` vs `CAN_OUTSCALE_LATE`).
   - State the 3 team win-condition iron rules and Pos 4 exam rubric (2v2 lane archetype, spell target priority & illusion/dispel avoidance, mandatory counter-items vs actually bought).
2. **Chapter 2 · 全时段「应做 vs 实做」时间轴与分阶段地图复盘 (`Chronological Timeline & Phase Maps`)**:
   - Break the match into 5–6 chronological chapters (`0-3m`, `3-7.5m`, `7.5-14m`, `14-22m`, `22-32m`, `32m+`), each paired with a dedicated per-chapter 7.42 tactical minimap (`活动热区 / 击杀助攻 / 阵亡 / 假真眼视野 / 开雾神符莲花节点`).
   - For each chapter, contrast **Should-Do** (based on draft + live gold state) vs **Actually-Did** (`.dem` zone dwell %, smokes/TPs/wards/runes/kills/deaths) and assign an explicit rationality rating (`🟢 合理高效` / `🟡 有得有失` / `🔴 决策偏离`).
3. **Chapter 3 · 重点团战/对线 2D 动态回放与逐秒（MM:SS）操作显微镜 (`2D Combat Replay & Micro Play-by-Play`)**:
   - Embed 4Hz (`0.25s`) `.dem`-driven 2D Auto-Zoom Tactical Replay Players (with Fullscreen Theater Modal, skill/item laser vectors, BKB/Ghost/Stun auras, and `demo_gototick` console jump command) synced to clickable second-by-second combat logs for laning skirmishes and Top 3 decisive teamfights.
   - Audit pre-fight `-3s` positioning (frontline overextension vs 450–1150 range cover), target selection (catching spells wasted on illusions or BKB/Repel/Cold Embrace!), post-first-rotation 4s kiting distance delta, and unused active save items / Magic Wand upon death.
4. **Chapter 4 · 本局终极总结与下把行动卡 (`Executive Closing Summary`)**:
   - Output overall grade (`S / A / A- / B+ / B / C`), one-line win/loss verdict, biggest script deviation chapter, Top 2 highlights to keep, and Top 2 next-game commandments.
