from collections import defaultdict
from collections.abc import Sequence

from app.call_pipeline.contracts import Classifier
from app.call_pipeline.models import (
    CallMode,
    ModeClassification,
    StructuredSignal,
)


class StructuredSignalClassifier(Classifier):
    """Conservative classifier over structured signals, never transcript keywords."""

    minimum_categories = 2
    minimum_support = 1.0
    minimum_share = 0.65
    maximum_signals = 100

    def classify(
        self,
        signals: Sequence[StructuredSignal],
    ) -> ModeClassification:
        if len(signals) > self.maximum_signals:
            raise ValueError(
                "Too many structured signals: "
                f"maximum is {self.maximum_signals}; received {len(signals)}."
            )

        usable = [signal for signal in signals if signal.mode is not CallMode.UNKNOWN]
        signals_by_category: dict[str, list[StructuredSignal]] = defaultdict(list)
        for signal in usable:
            signals_by_category[signal.category.value].append(signal)

        totals: dict[CallMode, float] = defaultdict(float)
        categories: dict[CallMode, set[str]] = defaultdict(set)
        supporting: dict[CallMode, list[StructuredSignal]] = defaultdict(list)

        for category, category_signals in signals_by_category.items():
            modes = {signal.mode for signal in category_signals}
            if len(modes) > 1:
                return self._unknown(
                    f"Conflicting modes were supplied for the {category} category."
                )

            representative = max(category_signals, key=lambda signal: signal.weight)
            totals[representative.mode] += representative.weight
            categories[representative.mode].add(category)
            supporting[representative.mode].append(representative)

        total_weight = sum(totals.values())
        if not totals or total_weight <= 0:
            return self._unknown("No usable structured contextual signals were supplied.")

        winner = max(totals, key=totals.get)
        support = totals[winner]
        share = support / total_weight
        if (
            len(categories[winner]) < self.minimum_categories
            or support < self.minimum_support
            or share < self.minimum_share
        ):
            return self._unknown(
                "The available contextual signals are insufficient or conflicting."
            )

        evidence = list(
            dict.fromkeys(signal.evidence for signal in supporting[winner])
        )
        confidence = min(0.99, share * min(1.0, len(categories[winner]) / 3))
        return ModeClassification(
            mode=winner,
            confidence=confidence,
            rationale=(
                f"{len(categories[winner])} independent context categories support "
                f"{winner.value}; weighted support is {share:.0%}."
            ),
            evidence=evidence,
        )

    @staticmethod
    def _unknown(rationale: str) -> ModeClassification:
        return ModeClassification(
            mode=CallMode.UNKNOWN,
            confidence=0,
            rationale=rationale,
            evidence=[],
        )
