# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
import math

import pytest

from hydra_umc_visual_servoing_api.authorization import (
    SDK_SAFETY_STATES,
    AuthorizationPolicy,
    CorrectionDecision,
    RequestOutcome,
    VisualTargetRequest,
    authorize_correction,
)
from hydra_umc_visual_servoing_api.pose import Pose6D

CURRENT = Pose6D(0, 0, 0, 0, 0, 0)
TARGET = Pose6D(1, 0, 0, 0, 0, 0)


def _request(**overrides):
    defaults = dict(
        current=CURRENT,
        target=TARGET,
        frame_id="cam0-f100",
        confidence=0.9,
        data_age_ms=50.0,
        safety_state="READY",
    )
    defaults.update(overrides)
    return VisualTargetRequest(**defaults)


def test_accepted_when_ready_confident_and_fresh():
    decision = authorize_correction(_request(), AuthorizationPolicy(), gain=1.0)
    assert decision.outcome is RequestOutcome.ACCEPTED
    assert decision.command is not None
    assert decision.error is not None
    assert decision.command.vx == pytest.approx(1.0)


def test_inhibited_when_safety_state_not_ready():
    decision = authorize_correction(_request(safety_state="INHIBITED"), AuthorizationPolicy(), gain=1.0)
    assert decision.outcome is RequestOutcome.INHIBITED
    assert "INHIBITED" in decision.reason
    assert decision.command is None


@pytest.mark.parametrize("state", sorted(SDK_SAFETY_STATES))
def test_every_real_sdk_safety_state_is_a_valid_request(state):
    # Real HYDRA-UMC-SDK contract conformance - all 4 real values
    # construct cleanly; only READY authorizes, the other 3 all resolve
    # to INHIBITED via the same real check, exercised for each of them.
    decision = authorize_correction(_request(safety_state=state), AuthorizationPolicy(), gain=1.0)
    if state == "READY":
        assert decision.outcome is RequestOutcome.ACCEPTED
    else:
        assert decision.outcome is RequestOutcome.INHIBITED


def test_rejects_a_safety_state_outside_the_real_sdk_enum():
    # The real gap found and closed 2026-09-08: a caller integration
    # bug (a typo, a stale value, a service that never actually emitted
    # the SDK's own vocabulary) must surface as its own distinct,
    # immediate ValueError - not be silently treated as just another
    # INHIBITED-like safety block indistinguishable from a real one.
    with pytest.raises(ValueError, match="real HYDRA-UMC-SDK SafetyState"):
        _request(safety_state="NOT_A_REAL_SDK_STATE")


def test_rejects_this_modules_own_lowercase_vocabulary_from_the_other_side_of_the_integration():
    # The exact real bug found in HYDRA-UMC-SAFETY-ZONES's own internal
    # SafetyState enum (lowercase "ready"/"warning"/"danger"/"inhibited")
    # before its own to_sdk_safety_state() was added - proves this side
    # of the integration would have caught it too, not just masked it.
    with pytest.raises(ValueError):
        _request(safety_state="ready")


def test_inhibited_wins_over_bad_data():
    """Safety state is checked before confidence/freshness - an unready
    cell blocks the request even when the frame itself is also bad."""
    decision = authorize_correction(
        _request(safety_state="FAULT", confidence=0.0, data_age_ms=9999.0),
        AuthorizationPolicy(),
        gain=1.0,
    )
    assert decision.outcome is RequestOutcome.INHIBITED


def test_rejected_when_confidence_too_low():
    decision = authorize_correction(
        _request(confidence=0.3), AuthorizationPolicy(min_confidence=0.6), gain=1.0
    )
    assert decision.outcome is RequestOutcome.REJECTED
    assert "confidence" in decision.reason
    assert decision.command is None


def test_rejected_when_data_too_stale():
    decision = authorize_correction(
        _request(data_age_ms=500.0), AuthorizationPolicy(max_data_age_ms=200.0), gain=1.0
    )
    assert decision.outcome is RequestOutcome.REJECTED
    assert "old" in decision.reason


def test_confidence_boundary_exactly_at_minimum_is_accepted():
    """Prueba de limites: the minimum confidence is inclusive."""
    decision = authorize_correction(
        _request(confidence=0.6), AuthorizationPolicy(min_confidence=0.6), gain=1.0
    )
    assert decision.outcome is RequestOutcome.ACCEPTED


def test_confidence_boundary_just_below_minimum_is_rejected():
    decision = authorize_correction(
        _request(confidence=0.599999), AuthorizationPolicy(min_confidence=0.6), gain=1.0
    )
    assert decision.outcome is RequestOutcome.REJECTED


def test_data_age_boundary_exactly_at_maximum_is_accepted():
    """Prueba de limites: the maximum data age is inclusive."""
    decision = authorize_correction(
        _request(data_age_ms=200.0), AuthorizationPolicy(max_data_age_ms=200.0), gain=1.0
    )
    assert decision.outcome is RequestOutcome.ACCEPTED


def test_data_age_boundary_just_above_maximum_is_rejected():
    decision = authorize_correction(
        _request(data_age_ms=200.0001), AuthorizationPolicy(max_data_age_ms=200.0), gain=1.0
    )
    assert decision.outcome is RequestOutcome.REJECTED


def test_accepted_command_respects_speed_limits():
    decision = authorize_correction(
        _request(), AuthorizationPolicy(), gain=100.0, max_linear_speed=0.5
    )
    assert decision.outcome is RequestOutcome.ACCEPTED
    norm = (decision.command.vx**2 + decision.command.vy**2 + decision.command.vz**2) ** 0.5
    assert norm == pytest.approx(0.5)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"frame_id": ""},
        {"confidence": -0.1},
        {"confidence": 1.1},
        {"data_age_ms": -1.0},
        {"safety_state": ""},
        # NaN/+-Infinity fail every ordering comparison, so a bare
        # `< 0` / `not (0 <= x <= 1)` check alone never catches them -
        # see authorization.py's own _require_finite_real() for the fix.
        {"confidence": math.nan},
        {"confidence": math.inf},
        {"confidence": -math.inf},
        {"data_age_ms": math.nan},
        {"data_age_ms": math.inf},
        {"data_age_ms": -math.inf},
        # bool is a subclass of int in Python - True/False would
        # otherwise silently pass every numeric check here (True == 1,
        # a valid confidence; False == 0, a valid age).
        {"confidence": True},
        {"data_age_ms": False},
    ],
)
def test_visual_target_request_rejects_invalid_fields(kwargs):
    with pytest.raises(ValueError):
        _request(**kwargs)


def test_h039_nan_data_age_never_reaches_authorize_correction():
    """The exact scenario: before this fix, authorize_correction's
    own `request.data_age_ms > policy.max_data_age_ms` check silently
    passed a NaN data_age_ms through as ACCEPTED (NaN > anything is
    always False) - a correction would have been authorized from visual
    data of unknown real freshness. Confirms the gate now closes at
    construction time, before authorize_correction() is ever reached."""
    with pytest.raises(ValueError, match="data_age_ms"):
        _request(data_age_ms=math.nan)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_confidence": -0.1},
        {"min_confidence": 1.1},
        {"max_data_age_ms": 0},
        {"max_data_age_ms": -5},
        {"min_confidence": math.nan},
        {"min_confidence": math.inf},
        {"max_data_age_ms": math.nan},
        {"max_data_age_ms": math.inf},
        {"max_data_age_ms": -math.inf},
        {"min_confidence": True},
        {"max_data_age_ms": True},
    ],
)
def test_authorization_policy_rejects_invalid_fields(kwargs):
    with pytest.raises(ValueError):
        AuthorizationPolicy(**kwargs)


def test_h039_nan_max_data_age_policy_never_disables_the_freshness_gate():
    """A NaN max_data_age_ms is even more dangerous than a NaN request
    field: `X > NaN` is False for every real X, so this policy alone
    would have made authorize_correction() never reject ANY request for
    being stale, no matter how old the real data was. Must be refused at
    policy construction, not discovered later against a real request."""
    with pytest.raises(ValueError, match="max_data_age_ms"):
        AuthorizationPolicy(max_data_age_ms=math.nan)


def test_correction_decision_defaults_have_no_command_or_error():
    decision = CorrectionDecision(RequestOutcome.REJECTED, "test")
    assert decision.command is None
    assert decision.error is None


def _calibrated(**overrides):
    return _request(calibration_version="cal-3", calibration_age_days=10.0, **overrides)


def test_calibration_is_not_required_unless_the_policy_asks_for_it():
    decision = authorize_correction(_request(), AuthorizationPolicy(), gain=1.0)
    assert decision.outcome is RequestOutcome.ACCEPTED


def test_a_policy_that_requires_calibration_rejects_a_request_without_one():
    policy = AuthorizationPolicy(max_calibration_age_days=30.0)
    decision = authorize_correction(_request(), policy, gain=1.0)
    assert decision.outcome is RequestOutcome.REJECTED
    assert "calibration" in decision.reason


def test_a_stale_calibration_is_rejected_and_a_fresh_one_accepted():
    policy = AuthorizationPolicy(max_calibration_age_days=30.0)
    assert authorize_correction(_calibrated(), policy, gain=1.0).outcome is RequestOutcome.ACCEPTED
    stale = _request(calibration_version="cal-3", calibration_age_days=31.0)
    decision = authorize_correction(stale, policy, gain=1.0)
    assert decision.outcome is RequestOutcome.REJECTED
    assert "cal-3" in decision.reason


def test_the_calibration_age_boundary_is_inclusive():
    policy = AuthorizationPolicy(max_calibration_age_days=30.0)
    edge = _request(calibration_version="cal-3", calibration_age_days=30.0)
    assert authorize_correction(edge, policy, gain=1.0).outcome is RequestOutcome.ACCEPTED


def test_an_unready_cell_still_wins_over_the_calibration_check():
    policy = AuthorizationPolicy(max_calibration_age_days=30.0)
    decision = authorize_correction(_request(safety_state="FAULT"), policy, gain=1.0)
    assert decision.outcome is RequestOutcome.INHIBITED


@pytest.mark.parametrize("bad", [float("nan"), -1.0])
def test_malformed_calibration_values_are_refused_at_construction(bad):
    with pytest.raises(ValueError):
        _request(calibration_version="cal-3", calibration_age_days=bad)
    with pytest.raises(ValueError):
        AuthorizationPolicy(max_calibration_age_days=bad)
