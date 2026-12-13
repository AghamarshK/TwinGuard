"""Hand-checked topology verification suite (12 topologies, 3 islanded)."""

from dataclasses import dataclass

import pytest

from twinguard.grid.backend import NetworkConfig, NetworkKind
from twinguard.grid.pandapower_backend import PandapowerBackend


@dataclass(frozen=True)
class TopologyCase:
    """Expected power-flow and topological properties for one hand-checked case."""

    name: str
    network_kind: NetworkKind
    open_switches: tuple[str, ...]
    close_switches: tuple[str, ...]
    expected_radial: bool
    expected_islands: int
    expect_unsupplied: bool


TOPOLOGY_CASES: list[TopologyCase] = [
    TopologyCase("T01_minimal_connected", "minimal_island", (), (), True, 1, False),
    TopologyCase("T02_minimal_islanded", "minimal_island", ("sw_main",), (), True, 2, False),
    TopologyCase("T03_minimal_load_isolated", "minimal_island", ("sw_load",), (), True, 1, True),
    TopologyCase("T04_ieee33_base_radial", "ieee33_der", (), (), True, 1, False),
    TopologyCase(
        "T05_ieee33_reconfig_tie1_open_l5",
        "ieee33_der",
        ("sw_line_5",),
        ("sw_tie_1",),
        True,
        1,
        False,
    ),
    TopologyCase(
        "T06_ieee33_reconfig_tie2_open_l10",
        "ieee33_der",
        ("sw_line_10",),
        ("sw_tie_2",),
        True,
        1,
        False,
    ),
    TopologyCase(
        "T07_ieee33_reconfig_tie3_open_l28",
        "ieee33_der",
        ("sw_line_28",),
        ("sw_tie_3",),
        True,
        1,
        False,
    ),
    TopologyCase(
        "T08_ieee33_island_tail_bess",
        "ieee33_der",
        ("sw_line_10",),
        (),
        True,
        2,
        False,
    ),
    TopologyCase(
        "T09_ieee33_island_full_feeder_loss_of_grid",
        "ieee33_der",
        ("sw_main",),
        (),
        True,
        2,
        False,
    ),
    TopologyCase(
        "T10_ieee33_lateral_cut_unsupplied",
        "ieee33_der",
        ("sw_line_22",),
        (),
        True,
        1,
        True,
    ),
    TopologyCase(
        "T11_ieee33_loop_tie1_closed",
        "ieee33_der",
        (),
        ("sw_tie_1",),
        False,
        1,
        False,
    ),
    TopologyCase(
        "T12_ieee33_double_reconfig_tie1_tie3",
        "ieee33_der",
        ("sw_line_5", "sw_line_28"),
        ("sw_tie_1", "sw_tie_3"),
        True,
        1,
        False,
    ),
]


@pytest.mark.parametrize("case", TOPOLOGY_CASES, ids=lambda c: c.name)
def test_hand_checked_topology(case: TopologyCase) -> None:
    """Every hand-checked topology converges with expected radiality, islands, and supply."""
    backend = PandapowerBackend()
    backend.load_network(NetworkConfig(network_kind=case.network_kind))
    for sw_id in case.open_switches:
        backend.set_switch(sw_id, False)
    for sw_id in case.close_switches:
        backend.set_switch(sw_id, True)

    result = backend.run_power_flow()
    assert result.converged is True, f"{case.name} failed to converge: {result.error}"
    assert result.is_radial is case.expected_radial
    assert len(result.islands) == case.expected_islands
    assert bool(result.unsupplied_loads) is case.expect_unsupplied
    assert all(0.5 < v < 1.5 for v in result.bus_voltages_pu.values())
