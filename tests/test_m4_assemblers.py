"""Unit tests for Module 4 (`src/assemblers/`):
Verifies ReviewFactVerifier (catches out-of-range hallucinated timestamps in both refs & prose),
offline SVG tactical minimap & economy curve rendering, and full single-match MD/HTML assembly on real data.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.assemblers import (
    DeepMatchReviewAssembler,
    ReviewFactVerifier,
    render_chapter_minimap_svg,
    render_combat_replay_widget,
    render_gold_macro_curve_svg,
    render_tactical_minimap_svg,
)
from src.features import FeatureBuilder
from src.ingestion import DemIngestor, OpenDotaIngestor
from src.strategies import FindingPolarity, StrategyFinding, StrategyRegistry


class TestModule4Assemblers(unittest.TestCase):
    def test_verifier_catches_hallucinated_timestamps_and_allows_valid(self) -> None:
        real_path = Path("data/raw/matches/9159817415.json")
        if not real_path.exists():
            return
        bundle = OpenDotaIngestor().normalize_match_json(json.loads(real_path.read_text(encoding="utf-8")))
        fb = FeatureBuilder().build_features(bundle, account_id=173389887)
        rep = StrategyRegistry().evaluate_match(fb)

        verifier = ReviewFactVerifier()
        ok, errs = verifier.verify_report(fb, rep)
        self.assertTrue(ok, f"Real evaluated report must pass verifier: {errs}")

        # Inject a hallucinated timestamp (95:00 in a 41-minute match!) -> MUST FAIL verification
        rep.findings.append(
            StrategyFinding(
                strategy_id="fake",
                phase="测试",
                polarity=FindingPolarity.WEAKNESS,
                title="伪造时间测试",
                attribution="个人执行偏差",
                fact_evidence="在 95:30 发生不存在的团战。",
                why_chain="测试",
                counterfactual_or_advice="测试",
                referenced_timestamps_sec=[5730],
            )
        )
        ok_bad, errs_bad = verifier.verify_report(fb, rep)
        self.assertFalse(ok_bad)
        self.assertGreaterEqual(len(errs_bad), 1)

    def test_svg_minimap_and_standalone_deep_review_assembly(self) -> None:
        real_path = Path("data/raw/matches/9159817415.json")
        if not real_path.exists():
            return
        bundle = OpenDotaIngestor().normalize_match_json(json.loads(real_path.read_text(encoding="utf-8")))
        DemIngestor().enrich_bundle(bundle, auto_download=False)
        fb = FeatureBuilder().build_features(bundle, account_id=173389887)
        rep = StrategyRegistry().evaluate_match(fb)

        svg_map = render_tactical_minimap_svg(fb)
        self.assertIn("<svg", svg_map)
        self.assertIn("dota_map_740.webp", svg_map)
        self.assertIn("假眼", svg_map)
        self.assertIn("mlayer-tower", svg_map)
        self.assertIn("塔(22)", svg_map)
        self.assertIn("告破", svg_map)
        self.assertIn("openMapLightbox", svg_map)

        # Verify per-chapter tactical minimap rendering + 3-state towers + click-to-zoom lightbox trigger
        self.assertGreaterEqual(len(fb.timeline_chapters), 5)
        ch_svg = render_chapter_minimap_svg(fb, fb.timeline_chapters[0])
        self.assertIn("ch-minimap-widget", ch_svg)
        self.assertIn(f"{fb.match_id}-ch1", ch_svg)
        self.assertIn("mlayer-tower", ch_svg)
        self.assertIn("mlayer-heat", ch_svg)
        self.assertIn("mlayer-ka", ch_svg)
        self.assertIn("mlayer-vision", ch_svg)
        self.assertIn("openMapLightbox", ch_svg)

        svg_curve = render_gold_macro_curve_svg(fb)
        self.assertIn("<polyline", svg_curve)

        asm = DeepMatchReviewAssembler()
        card_html = asm.assemble_html_card(
            fb, rep, archetype_tag="测试概要卡", standalone_link="./matches/match_9159817415.html", card_index=1
        )
        self.assertIn("match-dossier-card", card_html)
        self.assertIn("toggleMatchCard", card_html)
        self.assertIn("完整复盘", card_html)

        with tempfile.TemporaryDirectory() as tmp:
            matches_dir = Path(tmp) / "matches"
            paths = asm.save_standalone_match_files(fb, rep, out_dir=matches_dir)
            md_content = Path(paths["md"]).read_text(encoding="utf-8")
            html_content = Path(paths["html"]).read_text(encoding="utf-8")
            self.assertTrue((Path(tmp) / "assets" / "dota_map_740.webp").exists())
            self.assertIn("第一章：双方阵容博弈与我方制胜纲领", md_content)
            self.assertIn("第二章：全时段「应做 vs 实做」时间轴复盘", md_content)
            self.assertIn("第三章：重点时段逐秒（MM:SS）操作显微镜", md_content)
            self.assertIn("第四章：本局终极复盘总结", md_content)
            self.assertIn("做得好的地方", md_content)
            self.assertIn("逐波大团战完整过程审计", md_content)
            self.assertIn("每次阵亡五维环境审计", md_content)
            self.assertIn("minimap-svg", html_content)
            self.assertIn("../assets/dota_map_740.webp", html_content)
            self.assertIn("ch1-draft", html_content)
            self.assertIn("ch2-timeline", html_content)
            self.assertIn("ch-minimap-widget", html_content)
            self.assertIn("tl-body-with-map", html_content)
            self.assertIn("ch3-micro", html_content)
            self.assertIn("universal-map-lightbox", html_content)
            if bundle.tick_positions:
                self.assertIn("combat-replay-card", html_content)
                self.assertIn("openCombatTheater", html_content)
                self.assertIn("cr-theater-modal", html_content)
                self.assertIn("seekCombatPlayer", html_content)
                self.assertIn("toggleCombatAttacks", html_content)
                self.assertIn("resetCombatView", html_content)
                self.assertIn("mc-exchange-bar", html_content)
                self.assertIn("filterMicroFeed", html_content)
                self.assertIn("敌我关键技能/道具交换账单", md_content)
            self.assertIn("ch4-summary", html_content)

    def test_generated_reports_have_zero_broken_local_assets(self) -> None:
        import re
        dash = Path("reports/latest_dashboard.html")
        if not dash.exists():
            return
        files = [dash, *Path("reports/matches").glob("*.html")]
        total_refs = 0
        for fp in files:
            txt = fp.read_text(encoding="utf-8")
            refs = re.findall(r'(?:src|href)="(\.\.?/assets/[^"]+)"', txt)
            refs += re.findall(r'"(?:icon|map_href)":"(\.\.?/assets/[^"]+)"', txt)
            for ref in refs:
                total_refs += 1
                resolved = (fp.parent / ref).resolve()
                self.assertTrue(resolved.exists() and resolved.stat().st_size > 0, f"Missing asset {ref} in {fp}")
        self.assertGreater(total_refs, 50)


if __name__ == "__main__":
    unittest.main()
