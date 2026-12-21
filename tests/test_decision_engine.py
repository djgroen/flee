import math

import pytest

from flee.decision_engine import DecisionEngine


@pytest.mark.parametrize("mode", ["original", "sys1_only"])
def test_baselines_bypass_clamp(mode):
    engine = DecisionEngine(mode)
    assert engine.compute_move_probability(.2, .5, 1, 1, 0, 5) == (.2, 0)
    assert engine.compute_destination_weight(3, 7, .5, 1) == 3


def test_blend_uses_same_weight_for_movement_and_scores():
    engine = DecisionEngine("blend", alpha=3, beta=1, kappa=4)
    probability, weight = engine.compute_move_probability(.2, .5, .4, .4, .1, 2)
    expected = (1 - .9 * math.exp(-1.5)) * math.exp(-.4)
    assert weight == pytest.approx(expected)
    assert probability == pytest.approx((1 - expected) * .2 + expected / (1 + math.exp(-.6)))
    assert engine.compute_destination_weight(3, 7, .5, .4) == pytest.approx(3 + 4 * expected)


def test_switch_at_threshold_and_below():
    engine = DecisionEngine("switch", switch_threshold=.1)
    assert engine.compute_move_probability(.2, 0, 0, 0, 0, 1) == (.5, .1)
    assert engine.compute_destination_weight(3, 7, 0, 0) == 7
    assert engine.compute_move_probability(.2, 0, .5, .5, 0, 1)[0] == .2
    assert engine.compute_destination_weight(3, 7, 0, .5) == 3


@pytest.mark.parametrize("mode", ["switch", "blend"])
def test_clamp_threshold_and_opt_out(mode):
    def probability(c, enabled):
        return DecisionEngine(mode, enable_panic_clamp=enabled).compute_move_probability(
            .1, .5, c, c, c, 5
        )[0]
    assert probability(.9, True) == probability(.9, False)
    assert probability(1, True) == .95
    assert probability(1, False) < .5


def test_extreme_signal_and_distance_fallback():
    engine = DecisionEngine("switch", switch_threshold=0, kappa=1e8)
    assert engine.compute_move_probability(.1, 0, 0, 0, 1, 0)[0] < .001
    assert engine.compute_move_probability(.1, 0, 0, 1, 0, 0)[0] > .999


@pytest.mark.parametrize("kwargs", [
    {"mode": "other"}, {"mode": "switch", "switch_threshold": 2},
    {"mode": "blend", "alpha": -1}, {"mode": "blend", "beta": math.inf},
    {"mode": "blend", "kappa": math.nan}, {"mode": "blend", "enable_panic_clamp": "false"},
])
def test_invalid_settings(kwargs):
    with pytest.raises(ValueError):
        DecisionEngine(**kwargs)
