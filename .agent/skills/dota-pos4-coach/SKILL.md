---
name: dota-pos4-coach
description: Evidence-first Dota 2 Position 4 (Soft Support) post-match deep replay coaching skill for Patch 7.42. Use whenever the user asks to review, break down, or coach a specific Dota 2 match ID, laning phase, midgame macro state (ahead/even/deficit), dark-map warding, or teamfight positioning.
---

# Dota 2 Position 4 Evidence-First Coaching Skill (V2)

When reviewing a match for `R U OK?` (`account_id: 173389887`, Ancient 1 -> Divine 1, Pos 4 Soft Support), NEVER guess from scoreboard totals alone. Always run the deterministic telemetry & strategy pipeline first and ground every claim in verified timestamps and coordinates.

## 1. Execution Workflow

1. Run the single-match deep review pipeline to extract `RawMatchBundle` (including native `.dem` Clarity 5.2.1 trace when available), `MatchFeatureBundle`, and deterministic `StrategyFinding` objects:
   ```powershell
   python main.py review --match <MATCH_ID>
   ```
2. Read the generated structured review & evidence in `reports/matches/match_<MATCH_ID>.md` (and cached `data/detail_store/feature_bundles/<MATCH_ID>.feat.json`).
3. Consult [pos4_playbook.md](references/pos4_playbook.md) for current Patch `7.42` hero/item interactions and the 5 macro-scenario standards.

## 2. Five Mandatory Coaching Invariants

1. **Two-Level Causal Chain (`两层 Why`)**: Never repeat scoreboard facts ("First item Glimmer was at 19:18"). Explain *why* ("4 idle wandering minutes between 11–17m + 10 blind sentries drained 500g") and *why that hurt the win condition* ("Missed the 15m teamfight save window against enemy magic burst").
2. **Three-Source Attribution (`三源归因`)**: Tag key outcomes as `主动创造` (Proactive), `个人执行偏差` (Execution Gap), `团队协同与人数差` (Team Sync / Numbers), or `阵容天然优劣` (Structural).
3. **Symmetric Strengths & Weaknesses (`高光保持 + 待改短板`)**: Always extract concrete timestamped highlights (`STRENGTH`) that the player executed well (e.g., 07:00 Wisdom Rune secure, Watcher control, zero first-deaths in teamfights) alongside prioritized fixes (`WEAKNESS`).
4. **Five Pos-4 Tactical Scenarios**:
   - **Scenario A (劣势何时弃线)**: Detect `6m` lane-loss threshold; distinguish `死赖坐牢` vs `裸奔弃线` vs `拉野后控符/双生门破局`.
   - **Scenario B (顺风压制 ≥+3k)**: Audit enemy-jungle aggressive wards, enemy-half presence %, 65s post-fight tower/Roshan/Tormentor conversion, and no-Aegis high-ground throws.
   - **Scenario C (均势抓机会 ±3k)**: Measure power-spike smoke latency after ally/self Blink/BKB/Core item, 30s early objective setup, and wave-push -> outnumbered pickoffs.
   - **Scenario D (逆风决策与出装 ≤-3k)**: Audit safe spell wave-clearing (`抠钱`), core babysitting distance, and dynamic 2k-gold defensive item pivot against enemy threats.
   - **Scenario E (外塔掉光安全做眼)**: Flag isolated warding deaths within 20s and cliff-ward insta-dewards; prescribe smoke-piggyback wards and non-cliff tree/lane wards.
5. **Zero Hallucination**: Every timestamp (`MM:SS`), item, and killer cited must pass `src/assemblers/verifier.py`. Clearly state data tier (`L3_DEM`, `L2_PARSED`, or `L1_BASIC`) and never invent unseen micro events.
