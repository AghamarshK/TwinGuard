"""Microgrid test network builders (minimal islanded case and 33-bus DER feeder)."""

import copy
from dataclasses import dataclass, field
from functools import lru_cache

import pandapower as pp
import pandapower.networks as pn

from twinguard.grid.backend import LoadPriority, NetworkConfig

CRITICAL_BUSES = frozenset({2, 3, 6, 13, 17, 24, 29, 32})
IMPORTANT_BUSES = frozenset({1, 4, 5, 7, 8, 9, 10, 14, 18, 19, 22, 23, 25, 30})


@dataclass
class NetworkMetadata:
    """Mappings between TwinGuard logical IDs and pandapower table indices."""

    switch_to_line: dict[str, int] = field(default_factory=dict)
    tie_switches: list[str] = field(default_factory=list)
    load_to_idx: dict[str, int] = field(default_factory=dict)
    load_priorities: dict[str, LoadPriority] = field(default_factory=dict)
    load_base_p_mw: dict[str, float] = field(default_factory=dict)
    load_base_q_mvar: dict[str, float] = field(default_factory=dict)
    pv_to_sgen: dict[str, int] = field(default_factory=dict)
    gfm_battery_id: str = "bess_1"
    gfm_bus_idx: int = 0
    battery_to_storage: dict[str, int] = field(default_factory=dict)
    main_ext_grid_idx: int = 0


def _classify_load_priority(bus_idx: int) -> LoadPriority:
    if bus_idx in CRITICAL_BUSES:
        return "critical"
    if bus_idx in IMPORTANT_BUSES:
        return "important"
    return "deferrable"


def build_minimal_island_network(
    config: NetworkConfig,
) -> tuple[pp.pandapowerNet, NetworkMetadata]:
    """Build a 4-bus feeder with PV, grid-forming battery, and load to prove islanding."""
    net = pp.create_empty_network(name="twinguard_minimal_island")
    b0 = pp.create_bus(net, vn_kv=config.base_kv, name="bus_0")
    b1 = pp.create_bus(net, vn_kv=config.base_kv, name="bus_1")
    b2 = pp.create_bus(net, vn_kv=config.base_kv, name="bus_2")
    b3 = pp.create_bus(net, vn_kv=config.base_kv, name="bus_3")

    ext_idx = pp.create_ext_grid(net, bus=b0, vm_pu=1.0, name="main_grid")
    l0 = pp.create_line_from_parameters(
        net,
        b0,
        b1,
        length_km=0.5,
        r_ohm_per_km=0.25,
        x_ohm_per_km=0.15,
        c_nf_per_km=10.0,
        max_i_ka=0.25,
        name="line_0",
    )
    l1 = pp.create_line_from_parameters(
        net,
        b1,
        b2,
        length_km=0.5,
        r_ohm_per_km=0.25,
        x_ohm_per_km=0.15,
        c_nf_per_km=10.0,
        max_i_ka=0.25,
        name="line_1",
    )
    l2 = pp.create_line_from_parameters(
        net,
        b2,
        b3,
        length_km=0.5,
        r_ohm_per_km=0.25,
        x_ohm_per_km=0.15,
        c_nf_per_km=10.0,
        max_i_ka=0.25,
        name="line_2",
    )

    p_load = 0.35 * config.load_scale
    q_load = 0.05 * config.load_scale
    ld_idx = pp.create_load(net, bus=b3, p_mw=p_load, q_mvar=q_load, name="load_3")
    pv_idx = pp.create_sgen(
        net, bus=b2, p_mw=0.25 * config.pv_scale, q_mvar=0.0, name="pv_1", type="PV"
    )
    batt_idx = pp.create_storage(
        net,
        bus=b2,
        p_mw=-0.10,
        q_mvar=0.0,
        max_e_mwh=2.0,
        soc_percent=config.battery_soc_init * 100.0,
        name="bess_1",
    )

    meta = NetworkMetadata(
        switch_to_line={"sw_main": int(l0), "sw_feeder": int(l1), "sw_load": int(l2)},
        tie_switches=[],
        load_to_idx={"load_3": int(ld_idx)},
        load_priorities={"load_3": "critical"},
        load_base_p_mw={"load_3": p_load},
        load_base_q_mvar={"load_3": q_load},
        pv_to_sgen={"pv_1": int(pv_idx)},
        gfm_battery_id="bess_1",
        gfm_bus_idx=int(b2),
        battery_to_storage={"bess_1": int(batt_idx)},
        main_ext_grid_idx=int(ext_idx),
    )
    return net, meta


def _register_ieee33_switches(net: pp.pandapowerNet, meta: NetworkMetadata) -> None:
    tie_line_indices = {32: "sw_tie_1", 33: "sw_tie_2", 35: "sw_tie_3"}
    unused_open_lines = {34, 36}
    for line_idx in net.line.index:
        idx = int(line_idx)
        if idx in unused_open_lines:
            net.line.at[line_idx, "in_service"] = False
            continue
        if idx in tie_line_indices:
            sw_name = tie_line_indices[idx]
            net.line.at[line_idx, "in_service"] = False
            meta.tie_switches.append(sw_name)
        elif idx == 0:
            sw_name = "sw_main"
        else:
            sw_name = f"sw_line_{idx}"
        meta.switch_to_line[sw_name] = idx


def _register_ieee33_loads(
    net: pp.pandapowerNet, config: NetworkConfig, meta: NetworkMetadata
) -> None:
    for load_idx in net.load.index:
        bus_idx = int(net.load.at[load_idx, "bus"])
        load_id = f"load_{bus_idx}"
        net.load.at[load_idx, "p_mw"] = float(net.load.at[load_idx, "p_mw"]) * config.load_scale
        net.load.at[load_idx, "q_mvar"] = float(net.load.at[load_idx, "q_mvar"]) * config.load_scale
        net.load.at[load_idx, "name"] = load_id
        priority = _classify_load_priority(bus_idx)
        net.load.at[load_idx, "priority"] = priority
        meta.load_to_idx[load_id] = int(load_idx)
        meta.load_priorities[load_id] = priority
        meta.load_base_p_mw[load_id] = float(net.load.at[load_idx, "p_mw"])
        meta.load_base_q_mvar[load_id] = float(net.load.at[load_idx, "q_mvar"])


@lru_cache(maxsize=1)
def _base_case33bw() -> pp.pandapowerNet:
    return pn.case33bw()


def build_ieee33_der_network(
    config: NetworkConfig,
) -> tuple[pp.pandapowerNet, NetworkMetadata]:
    """Build the 33-bus radial feeder with 3 PV plants, 1 GFM battery, and 3 tie switches."""
    net = copy.deepcopy(_base_case33bw())
    net.name = "twinguard_ieee33_der"
    net.bus["name"] = [f"bus_{int(i)}" for i in net.bus.index]
    net.line["name"] = [f"line_{int(i)}" for i in net.line.index]
    # case33bw sets max_i_ka to 99999 by default; assign realistic MV feeder ratings.
    net.line["max_i_ka"] = 0.25
    net.ext_grid.at[0, "vm_pu"] = 1.03

    meta = NetworkMetadata(main_ext_grid_idx=0)
    _register_ieee33_switches(net, meta)
    _register_ieee33_loads(net, config, meta)

    # 3 PV plants placed along the feeder to support voltage and islanded operation.
    pv_specs = [("pv_1", 17, 0.45), ("pv_2", 24, 0.50), ("pv_3", 32, 0.40)]
    for pv_id, bus_idx, p_mw in pv_specs:
        sgen_idx = pp.create_sgen(
            net,
            bus=bus_idx,
            p_mw=p_mw * config.pv_scale,
            q_mvar=0.0,
            name=pv_id,
            type="PV",
        )
        meta.pv_to_sgen[pv_id] = int(sgen_idx)

    # 1 grid-forming battery (positive p_mw in set_dispatch means discharging into the grid).
    gfm_bus = 13
    batt_idx = pp.create_storage(
        net,
        bus=gfm_bus,
        p_mw=-0.50,
        q_mvar=0.0,
        max_e_mwh=4.0,
        soc_percent=config.battery_soc_init * 100.0,
        name="bess_1",
    )
    meta.gfm_battery_id = "bess_1"
    meta.gfm_bus_idx = gfm_bus
    meta.battery_to_storage["bess_1"] = int(batt_idx)

    return net, meta


def build_network(config: NetworkConfig) -> tuple[pp.pandapowerNet, NetworkMetadata]:
    """Dispatch network construction based on config.network_kind."""
    if config.network_kind == "minimal_island":
        return build_minimal_island_network(config)
    if config.network_kind == "ieee33_der":
        return build_ieee33_der_network(config)
    raise ValueError(f"Unsupported network_kind: {config.network_kind!r}")
