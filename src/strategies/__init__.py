"""Module 3: Pluggable Analysis Strategies (`src/strategies/`)."""

from src.strategies.base import (
    AnalysisStrategy,
    AttributionSource,
    ChapterCoachEvaluation,
    DraftWinPlanEvaluation,
    ExecutiveClosingSummary,
    FindingPolarity,
    MatchStrategyReport,
    MicroCoachEvaluation,
    StrategyFinding,
    fmt_clock,
)
from src.strategies.narrative_coach import NarrativeCoachSynthesizer
from src.strategies.registry import (
    AheadSuppressionStrategy,
    DeficitMacroStrategy,
    EvenWindowStrategy,
    LaningAndPivotStrategy,
    RotationAndRunesStrategy,
    StrategyRegistry,
    TeamfightAndDeathsStrategy,
    VisionAndDarkMapStrategy,
    aggregate_global_strengths_and_tactical_summary,
)

__all__ = [
    "AheadSuppressionStrategy",
    "AnalysisStrategy",
    "AttributionSource",
    "ChapterCoachEvaluation",
    "DeficitMacroStrategy",
    "DraftWinPlanEvaluation",
    "EvenWindowStrategy",
    "ExecutiveClosingSummary",
    "FindingPolarity",
    "LaningAndPivotStrategy",
    "MatchStrategyReport",
    "MicroCoachEvaluation",
    "NarrativeCoachSynthesizer",
    "RotationAndRunesStrategy",
    "StrategyFinding",
    "StrategyRegistry",
    "TeamfightAndDeathsStrategy",
    "VisionAndDarkMapStrategy",
    "aggregate_global_strengths_and_tactical_summary",
    "fmt_clock",
]
