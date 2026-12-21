"""Deterministic alternatives for comparing movement policies.

The caller supplies the baseline probability, experience, current threat
and a candidate destination. The deliberation weight is continuous and
does not require a random draw. Route scores are unnormalized.
"""

from dataclasses import dataclass
from math import exp, isfinite
from typing import Tuple


@dataclass(frozen=True)
class DecisionEngine:
    """Parameters for one simulation. Defaults are illustrative, not fitted."""

    mode: str
    alpha: float = 2.0
    beta: float = 2.0
    kappa: float = 5.0
    switch_threshold: float = 0.5
    enable_panic_clamp: bool = True

    def __post_init__(self):
        if self.mode not in ("original", "sys1_only", "switch", "blend"):
            raise ValueError(f"Unknown decision mode: {self.mode}")
        for name in ("alpha", "beta", "kappa"):
            x = getattr(self, name)
            if not isfinite(x) or x < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if not 0 <= self.switch_threshold <= 1:
            raise ValueError("switch_threshold must be in [0, 1]")
        if not isinstance(self.enable_panic_clamp, bool):
            raise ValueError("enable_panic_clamp must be a boolean")

    def deliberation_weight(self, experience_index: float, conflict_intensity: float) -> float:
        """Return the continuous weight before applying any switch threshold."""
        if self.mode in ("original", "sys1_only"):
            return 0.0
        capacity = 0.1 + 0.9 * (1 - exp(-self.alpha * max(0.0, experience_index)))
        threat = max(0.0, min(1.0, conflict_intensity))
        return capacity * exp(-self.beta * threat)

    def _combine(self, baseline: float, alternative: float, weight: float) -> float:
        if self.mode == "switch":
            return alternative if weight >= self.switch_threshold else baseline
        return (1 - weight) * baseline + weight * alternative

    def compute_move_probability(
        self,
        movechance_s1: float,
        experience_index: float,
        conflict_intensity: float,
        threat_here: float,
        threat_best: float,
        distance_best: float,
    ) -> Tuple[float, float]:
        """Return departure probability and continuous deliberation weight.

        The deliberative probability is logistic in threat reduction per
        distance unit. A nonpositive distance uses one unit. Equal threats
        give a deliberative probability of one half.
        """
        if self.mode in ("original", "sys1_only"):
            return movechance_s1, 0.0
        weight = self.deliberation_weight(experience_index, conflict_intensity)
        distance = distance_best if distance_best > 0 else 1.0
        signal = self.kappa * (threat_here - threat_best) / distance
        alternative = 1 / (1 + exp(-max(-20.0, min(20.0, signal))))
        probability = self._combine(movechance_s1, alternative, weight)
        if self.enable_panic_clamp and conflict_intensity > 0.9:
            probability = max(probability, 0.95)
        return max(0.0, min(1.0, probability)), weight

    def compute_destination_weight(
        self, w_s1: float, w_s2: float, experience_index: float, conflict_intensity: float
    ) -> float:
        """Combine two scores for the same destination before normalization."""
        weight = self.deliberation_weight(experience_index, conflict_intensity)
        return self._combine(w_s1, w_s2, weight)
