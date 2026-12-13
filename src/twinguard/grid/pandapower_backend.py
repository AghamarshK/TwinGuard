"""Pandapower implementation of the GridBackend interface with islanding support."""

import copy
import math
from typing import Any

import networkx as nx
import pandapower as pp

from twinguard.grid.backend import GridBackend, NetworkConfig, PowerFlowResult
from twinguard.grid.networks import NetworkMetadata, build_network


class PandapowerBackend(GridBackend):
    """Quasi-static AC power flow backend built on pandapower."""

    def __init__(self) -> None:
        self._net: pp.pandapowerNet | None = None
        self._meta: NetworkMetadata | None = None
        self._config: NetworkConfig | None = None
        self._shed_fractions: dict[str, float] = {}

    def _require_loaded(self) -> tuple[pp.pandapowerNet, NetworkMetadata]:
        if self._net is None or self._meta is None:
            raise RuntimeError("No network loaded. Call load_network() first.")
        return self._net, self._meta

    def load_network(self, config: NetworkConfig) -> None:
        """Build and load a microgrid network from config."""
        self._net, self._meta = build_network(config)
        self._config = config
        self._shed_fractions = {load_id: 0.0 for load_id in self._meta.load_to_idx}

    def set_switch(self, switch_id: str, closed: bool) -> None:
        """Open or close a named switch by toggling its underlying line in_service flag."""
        net, meta = self._require_loaded()
        if switch_id not in meta.switch_to_line:
            raise KeyError(f"Unknown switch_id: {switch_id!r}")
        line_idx = meta.switch_to_line[switch_id]
        net.line.at[line_idx, "in_service"] = bool(closed)

    def set_dispatch(self, device_id: str, p_mw: float) -> None:
        """Set active power output (MW) for a PV (sgen) or battery (storage, + = discharge)."""
        net, meta = self._require_loaded()
        if device_id in meta.pv_to_sgen:
            sgen_idx = meta.pv_to_sgen[device_id]
            net.sgen.at[sgen_idx, "p_mw"] = float(p_mw)
            return
        if device_id in meta.battery_to_storage:
            stor_idx = meta.battery_to_storage[device_id]
            # In pandapower storage, positive p_mw is charging; invert for discharge convention.
            net.storage.at[stor_idx, "p_mw"] = -float(p_mw)
            return
        raise KeyError(f"Unknown device_id: {device_id!r}")

    def shed_load(self, load_id: str, fraction: float) -> None:
        """Shed a fraction in [0.0, 1.0] of the named load."""
        net, meta = self._require_loaded()
        if load_id not in meta.load_to_idx:
            raise KeyError(f"Unknown load_id: {load_id!r}")
        if not 0.0 <= fraction <= 1.0:
            raise ValueError(f"Shed fraction must be in [0, 1], got {fraction}.")
        self._shed_fractions[load_id] = float(fraction)
        load_idx = meta.load_to_idx[load_id]
        scale = 1.0 - float(fraction)
        net.load.at[load_idx, "p_mw"] = meta.load_base_p_mw[load_id] * scale
        net.load.at[load_idx, "q_mvar"] = meta.load_base_q_mvar[load_id] * scale

    def _build_active_graph(self, net: pp.pandapowerNet) -> nx.Graph:
        graph = nx.Graph()
        for bus_idx in net.bus.index:
            graph.add_node(int(bus_idx))
        for line_idx in net.line.index:
            if bool(net.line.at[line_idx, "in_service"]):
                u = int(net.line.at[line_idx, "from_bus"])
                v = int(net.line.at[line_idx, "to_bus"])
                graph.add_edge(u, v)
        return graph

    def _connected_components(self, net: pp.pandapowerNet) -> list[set[int]]:
        graph = self._build_active_graph(net)
        return [set(comp) for comp in nx.connected_components(graph)]

    def _energized_buses(self, net: pp.pandapowerNet, meta: NetworkMetadata) -> set[int]:
        main_bus = int(net.ext_grid.at[meta.main_ext_grid_idx, "bus"])
        gfm_bus = meta.gfm_bus_idx
        energized: set[int] = set()
        for comp in self._connected_components(net):
            if main_bus in comp or gfm_bus in comp:
                energized.update(comp)
        return energized

    def _prepare_solve_net(
        self, net: pp.pandapowerNet, meta: NetworkMetadata
    ) -> tuple[pp.pandapowerNet, bool, set[int]]:
        """Copy net, add temporary slack if GFM battery is islanded, and disable dead islands."""
        solve_net = copy.deepcopy(net)
        main_bus = int(solve_net.ext_grid.at[meta.main_ext_grid_idx, "bus"])
        gfm_bus = meta.gfm_bus_idx
        components = self._connected_components(solve_net)

        energized: set[int] = set()
        gfm_islanded = False
        for comp in components:
            has_main = main_bus in comp
            has_gfm = gfm_bus in comp
            if has_main or has_gfm:
                energized.update(comp)
            if has_gfm and not has_main:
                gfm_islanded = True

        if gfm_islanded:
            # Battery acts as the slack bus for its island; disable its fixed PQ storage entry.
            stor_idx = meta.battery_to_storage[meta.gfm_battery_id]
            solve_net.storage.at[stor_idx, "in_service"] = False
            pp.create_ext_grid(solve_net, bus=gfm_bus, vm_pu=1.0, name="gfm_island_slack")

        for bus_idx in solve_net.bus.index:
            if int(bus_idx) not in energized:
                solve_net.bus.at[bus_idx, "in_service"] = False
        return solve_net, gfm_islanded, energized

    def _extract_bus_voltages(self, solve_net: pp.pandapowerNet) -> dict[str, float]:
        voltages: dict[str, float] = {}
        for bus_idx in solve_net.bus.index:
            if not bool(solve_net.bus.at[bus_idx, "in_service"]):
                continue
            vm = float(solve_net.res_bus.at[bus_idx, "vm_pu"])
            if not math.isnan(vm):
                voltages[str(solve_net.bus.at[bus_idx, "name"])] = vm
        return voltages

    def _extract_line_metrics(
        self, solve_net: pp.pandapowerNet
    ) -> tuple[dict[str, float], dict[str, float]]:
        loading_pct: dict[str, float] = {}
        current_pu: dict[str, float] = {}
        for line_idx in solve_net.line.index:
            if not bool(solve_net.line.at[line_idx, "in_service"]):
                continue
            name = str(solve_net.line.at[line_idx, "name"])
            pct = float(solve_net.res_line.at[line_idx, "loading_percent"])
            i_ka = float(solve_net.res_line.at[line_idx, "i_ka"])
            max_i_ka = float(solve_net.line.at[line_idx, "max_i_ka"])
            if not math.isnan(pct):
                loading_pct[name] = pct
            if not math.isnan(i_ka) and max_i_ka > 0.0:
                current_pu[name] = i_ka / max_i_ka
        return loading_pct, current_pu

    def _extract_battery_and_gfm(
        self,
        solve_net: pp.pandapowerNet,
        net: pp.pandapowerNet,
        meta: NetworkMetadata,
        gfm_islanded: bool,
    ) -> tuple[dict[str, float], dict[str, float], dict[str, float]]:
        batt_power: dict[str, float] = {}
        batt_soc: dict[str, float] = {}
        gfm_mva: dict[str, float] = {}
        for batt_id, stor_idx in meta.battery_to_storage.items():
            soc = float(net.storage.at[stor_idx, "soc_percent"]) / 100.0
            batt_soc[batt_id] = soc
            if gfm_islanded and batt_id == meta.gfm_battery_id:
                slack_row = solve_net.res_ext_grid.iloc[-1]
                p_mw = float(slack_row["p_mw"])
                q_mvar = float(slack_row["q_mvar"])
            else:
                p_mw = -float(net.storage.at[stor_idx, "p_mw"])
                q_mvar = -float(net.storage.at[stor_idx, "q_mvar"])
            batt_power[batt_id] = p_mw
            if batt_id == meta.gfm_battery_id:
                gfm_mva[batt_id] = math.hypot(p_mw, q_mvar)
        return batt_power, batt_soc, gfm_mva

    def _compute_load_totals(
        self, net: pp.pandapowerNet, meta: NetworkMetadata, energized: set[int]
    ) -> tuple[float, float, list[str]]:
        total_mw = sum(meta.load_base_p_mw.values())
        served_mw = 0.0
        unsupplied: list[str] = []
        for load_id, load_idx in meta.load_to_idx.items():
            bus_idx = int(net.load.at[load_idx, "bus"])
            p_mw = float(net.load.at[load_idx, "p_mw"])
            shed_frac = self._shed_fractions.get(load_id, 0.0)
            if bus_idx in energized and shed_frac < 1.0:
                served_mw += p_mw
            else:
                unsupplied.append(load_id)
        return total_mw, served_mw, unsupplied

    def run_power_flow(self) -> PowerFlowResult:
        """Solve quasi-static AC power flow and return voltages, loadings, and topology info."""
        net, meta = self._require_loaded()
        solve_net, gfm_islanded, energized = self._prepare_solve_net(net, meta)
        try:
            pp.runpp(solve_net, algorithm="nr", init="auto", numba=False)
        except pp.LoadflowNotConverged as exc:
            return PowerFlowResult(converged=False, is_radial=self.is_radial(), error=str(exc))

        voltages = self._extract_bus_voltages(solve_net)
        loading_pct, current_pu = self._extract_line_metrics(solve_net)
        batt_power, batt_soc, gfm_mva = self._extract_battery_and_gfm(
            solve_net, net, meta, gfm_islanded
        )
        total_mw, served_mw, unsupplied = self._compute_load_totals(net, meta, energized)

        islands = [
            sorted(f"bus_{b}" for b in comp)
            for comp in self._connected_components(net)
            if comp & energized
        ]
        return PowerFlowResult(
            converged=True,
            bus_voltages_pu=voltages,
            line_loading_pct=loading_pct,
            transformer_loading_pct={},
            line_current_pu=current_pu,
            battery_power_mw=batt_power,
            battery_soc=batt_soc,
            gfm_loading_mva=gfm_mva,
            islands=islands,
            is_radial=self.is_radial(),
            unsupplied_loads=unsupplied,
            served_load_mw=served_mw,
            total_load_mw=total_mw,
        )

    def snapshot(self) -> dict[str, Any]:
        """Return a deep copy of the full backend state."""
        net, meta = self._require_loaded()
        return {
            "net": copy.deepcopy(net),
            "meta": copy.deepcopy(meta),
            "config": copy.deepcopy(self._config),
            "shed_fractions": dict(self._shed_fractions),
        }

    def restore(self, snap: dict[str, Any]) -> None:
        """Restore the backend to a previously captured snapshot."""
        self._net = copy.deepcopy(snap["net"])
        self._meta = copy.deepcopy(snap["meta"])
        self._config = copy.deepcopy(snap["config"])
        self._shed_fractions = dict(snap["shed_fractions"])

    def unsupplied_loads(self) -> list[str]:
        """Return IDs of loads that are de-energized or fully shed."""
        net, meta = self._require_loaded()
        energized = self._energized_buses(net, meta)
        _, _, unsupplied = self._compute_load_totals(net, meta, energized)
        return unsupplied

    def is_radial(self) -> bool:
        """Return True if the energized network graph contains no cycles."""
        net, meta = self._require_loaded()
        energized = self._energized_buses(net, meta)
        graph = self._build_active_graph(net).subgraph(energized)
        return len(nx.cycle_basis(graph)) == 0

    def switch_states(self) -> dict[str, bool]:
        """Return a mapping of every logical switch ID to its closed (True) / open (False) state."""
        net, meta = self._require_loaded()
        states: dict[str, bool] = {}
        for sw_id, line_idx in meta.switch_to_line.items():
            states[sw_id] = bool(net.line.at[line_idx, "in_service"])
        return states

    def scale_impedance(self, factor: float) -> None:
        """Scale all line resistances and reactances by factor (used for twin mismatch)."""
        net, _ = self._require_loaded()
        if factor <= 0.0:
            raise ValueError(f"Impedance scale factor must be positive, got {factor}.")
        net.line["r_ohm_per_km"] = net.line["r_ohm_per_km"] * float(factor)
        net.line["x_ohm_per_km"] = net.line["x_ohm_per_km"] * float(factor)
