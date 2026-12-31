"""Module 4: Result Assemblers, SVG Minimap & Fact Verifier (`src/assemblers/`)."""

from src.assemblers.combat_player import render_combat_replay_widget
from src.assemblers.dashboard_assembler import V2ReportAssembler
from src.assemblers.match_review_assembler import DeepMatchReviewAssembler
from src.assemblers.svg_minimap import (
    render_chapter_minimap_svg,
    render_gold_macro_curve_svg,
    render_tactical_minimap_svg,
)
from src.assemblers.verifier import ReviewFactVerifier

__all__ = [
    "DeepMatchReviewAssembler",
    "ReviewFactVerifier",
    "V2ReportAssembler",
    "render_chapter_minimap_svg",
    "render_combat_replay_widget",
    "render_gold_macro_curve_svg",
    "render_tactical_minimap_svg",
]
