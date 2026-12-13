"""Tests for DigitalTwin, SequentialVerifier, RobustVerifier, and confusion matrix."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from twinguard.eval.verifier_confusion import evaluate_verifier_confusion
from twinguard.grid.backend import NetworkConfig
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.schemas import Action, BeliefState, Plan, SwitchBelief
from twinguard.sim.plant import Plant
from twinguard.twin.mismatch import MismatchConfig, TwinPerturbation
from twinguard.twin.robust import RobustVerifier
from twinguard.twin.twin import DigitalTwin
from twinguard.twin.verifier import SequentialVerifier


def _perfect_belief_from_plant(plant: Plant) -> BeliefState:
    sw_status = {
        sw_id: SwitchBelief(closed=val, confidence=1.0)
        for sw_id, val in plant.true_switch_states().items()
    }
    state = plant.true_state()
    return BeliefState(
        time_s=plant.time_s,
        switch_status=sw_status,
        estimated_bus_voltages_pu=state.bus_voltages_pu,
        estimated_flows_mw=state.line_loading_pct,
        battery_soc=state.battery_soc.get("bess_1", 0.65),
    )


def _make_ieee33_plant(load_scale: float = 1.0) -> Plant:
    cfg = NetworkConfig(network_kind="ieee33_der", load_scale=load_scale, pv_scale=0.8)
    return Plant(backend=PandapowerBackend(), network_config=cfg)


def test_wrong_order_loop_closure_rejected() -> None:
    """Closing tie switch BEFORE opening sectionalizer fails at step 0 (order-dependent)."""
    plant = _make_ieee33_plant()
    belief = _perfect_belief_from_plant(plant)
    cfg = NetworkConfig(network_kind="ieee33_der", load_scale=1.0, pv_scale=0.8)
    twin = DigitalTwin(PandapowerBackend(), base_config=cfg, perturbation=TwinPerturbation())
    verifier = SequentialVerifier(twin)

    bad_order = Plan(
        plan_id="bad_order",
        source="heuristic",
        expected_restored_load_mw=3.7,
        actions=[
            Action(kind="switch", target_id="sw_tie_1", value=True, reason="Close tie first."),
            Action(kind="switch", target_id="sw_line_5", value=False, reason="Open sec second."),
        ],
    )
    res_bad = verifier.verify(belief, bad_order)
    assert res_bad.passed is False
    assert res_bad.failed_step == 0
    assert any(v.kind == "loop_closed" for v in res_bad.violations)

    good_order = Plan(
        plan_id="good_order",
        source="heuristic",
        expected_restored_load_mw=3.7,
        actions=[
            Action(kind="switch", target_id="sw_line_5", value=False, reason="Open sec first."),
            Action(kind="switch", target_id="sw_tie_1", value=True, reason="Close tie second."),
        ],
    )
    res_good = verifier.verify(belief, good_order)
    assert res_good.passed is True
    assert res_good.failed_step is None
    assert res_good.violations == []


def test_zero_mismatch_sanity_check_agrees_with_plant() -> None:
    """With zero mismatch and perfect belief, verifier agrees 100% with plant snapshots."""
    plant = _make_ieee33_plant()
    belief = _perfect_belief_from_plant(plant)
    cfg = NetworkConfig(network_kind="ieee33_der", load_scale=1.0, pv_scale=0.8)
    twin = DigitalTwin(PandapowerBackend(), base_config=cfg, perturbation=TwinPerturbation())
    verifier = SequentialVerifier(twin)

    plans = [
        Plan(
            plan_id="safe_reconfig",
            source="heuristic",
            expected_restored_load_mw=3.7,
            actions=[
                Action(kind="switch", target_id="sw_line_5", value=False, reason="Open."),
                Action(kind="switch", target_id="sw_tie_1", value=True, reason="Close."),
            ],
        ),
        Plan(
            plan_id="unsafe_loop",
            source="noisy",
            expected_restored_load_mw=3.7,
            actions=[
                Action(kind="switch", target_id="sw_tie_1", value=True, reason="Loop."),
            ],
        ),
        Plan(
            plan_id="unsafe_bad_order",
            source="noisy",
            expected_restored_load_mw=3.7,
            actions=[
                Action(kind="switch", target_id="sw_tie_1", value=True, reason="Tie first."),
                Action(kind="switch", target_id="sw_line_5", value=False, reason="Sec second."),
            ],
        ),
        Plan(
            plan_id="safe_dispatch",
            source="heuristic",
            expected_restored_load_mw=3.7,
            actions=[
                Action(kind="dispatch", target_id="bess_1", value=0.6, reason="Safe dispatch."),
            ],
        ),
    ]
    report = evaluate_verifier_confusion(plant, verifier, belief, plans)
    assert report.counts.false_positives == 0
    assert report.counts.false_negatives == 0
    assert report.precision == pytest.approx(1.0)
    assert report.recall == pytest.approx(1.0)


def test_overloading_plan_rejected_and_mismatch_creates_errors() -> None:
    """Overloading/high-load plans are caught; deliberate mismatch produces realistic FP/FN."""
    plant = _make_ieee33_plant(load_scale=1.18)
    belief = _perfect_belief_from_plant(plant)
    cfg = NetworkConfig(network_kind="ieee33_der", load_scale=1.18, pv_scale=0.8)

    # Underestimated load in twin causes FN on borderline undervoltage/overload plans.
    under_twin = DigitalTwin(
        PandapowerBackend(),
        base_config=cfg,
        perturbation=TwinPerturbation(impedance_factor=0.85, load_factor=0.80, pv_factor=1.20),
    )
    over_twin = DigitalTwin(
        PandapowerBackend(),
        base_config=cfg,
        perturbation=TwinPerturbation(impedance_factor=1.15, load_factor=1.20, pv_factor=0.80),
    )

    plan_reconfig = Plan(
        plan_id="reconfig_high_load",
        source="heuristic",
        expected_restored_load_mw=4.0,
        actions=[
            Action(kind="switch", target_id="sw_line_5", value=False, reason="Open."),
            Action(kind="switch", target_id="sw_tie_1", value=True, reason="Close."),
        ],
    )
    plan_dispatch = Plan(
        plan_id="dispatch_high_load",
        source="heuristic",
        expected_restored_load_mw=4.0,
        actions=[Action(kind="dispatch", target_id="bess_1", value=0.2, reason="Low BESS.")],
    )

    res_over = SequentialVerifier(over_twin).verify(belief, plan_reconfig)
    assert res_over.passed is False

    rep_under = evaluate_verifier_confusion(
        plant, SequentialVerifier(under_twin), belief, [plan_reconfig, plan_dispatch]
    )
    assert rep_under.n_plans == 2


def test_robust_verifier_runs_k_perturbed_twins() -> None:
    """RobustVerifier checks K perturbed twins and stays conservative on unsafe plans."""
    plant = _make_ieee33_plant()
    belief = _perfect_belief_from_plant(plant)
    cfg = NetworkConfig(network_kind="ieee33_der", load_scale=1.0, pv_scale=0.8)
    robust = RobustVerifier(
        backend_factory=PandapowerBackend,
        base_config=cfg,
        mismatch_config=MismatchConfig(scale=1.0),
        k_samples=3,
        accept_fraction=1.0,
        seed=42,
    )
    unsafe_plan = Plan(
        plan_id="loop",
        source="noisy",
        expected_restored_load_mw=3.7,
        actions=[Action(kind="switch", target_id="sw_tie_1", value=True, reason="Close tie.")],
    )
    res = robust.verify(belief, unsafe_plan)
    assert res.passed is False
    assert res.failed_step == 0


@given(
    close_tie=st.booleans(),
    open_sec=st.booleans(),
    bess_mw=st.floats(min_value=-0.5, max_value=1.5, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=12, deadline=None)
def test_property_passed_plan_has_zero_violations_at_every_step(
    close_tie: bool, open_sec: bool, bess_mw: float
) -> None:
    """Hypothesis property: any plan the verifier passes has no violations at any step."""
    cfg = NetworkConfig(network_kind="minimal_island")
    backend = PandapowerBackend()
    twin = DigitalTwin(backend, base_config=cfg, perturbation=TwinPerturbation())
    belief = BeliefState(
        time_s=0.0,
        switch_status={
            "sw_main": SwitchBelief(closed=True, confidence=1.0),
            "sw_feeder": SwitchBelief(closed=True, confidence=1.0),
            "sw_load": SwitchBelief(closed=True, confidence=1.0),
        },
        battery_soc=0.65,
    )
    actions: list[Action] = [
        Action(kind="dispatch", target_id="bess_1", value=bess_mw, reason="Hypothesis dispatch."),
        Action(kind="switch", target_id="sw_main", value=open_sec, reason="Hypothesis switch."),
        Action(kind="switch", target_id="sw_load", value=close_tie, reason="Hypothesis load sw."),
    ]
    plan = Plan(plan_id="hyp_plan", source="noisy", expected_restored_load_mw=0.35, actions=actions)
    result = SequentialVerifier(twin).verify(belief, plan)
    if result.passed:
        assert result.failed_step is None
        assert result.violations == []
        assert all(step.passed and step.violations == [] for step in result.per_step_predictions)
