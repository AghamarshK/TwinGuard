"""Abstract grid backend interface and power flow data models."""

from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

LoadPriority = Literal["critical", "important", "deferrable"]
NetworkKind = Literal["minimal_island", "ieee33_der"]


class NetworkConfig(BaseModel):
    """Configuration describing which microgrid test network to build."""

    model_config = ConfigDict(extra="forbid")

    network_kind: NetworkKind = "ieee33_der"
    base_kv: float = Field(default=12.66, gt=0.0)
    battery_soc_init: float = Field(default=0.65, ge=0.0, le=1.0)
    gfm_rating_mva: float = Field(default=2.0, gt=0.0)
    protection_current_pu: float = Field(default=1.5, gt=0.0)
    pv_scale: float = Field(default=1.0, ge=0.0)
    load_scale: float = Field(default=1.0, ge=0.0)
    require_radial: bool = True


class PowerFlowResult(BaseModel):
    """Power flow solution and topology metrics returned by a GridBackend."""

    model_config = ConfigDict(extra="forbid")

    converged: bool
    bus_voltages_pu: dict[str, float] = Field(default_factory=dict)
    line_loading_pct: dict[str, float] = Field(default_factory=dict)
    transformer_loading_pct: dict[str, float] = Field(default_factory=dict)
    line_current_pu: dict[str, float] = Field(default_factory=dict)
    battery_power_mw: dict[str, float] = Field(default_factory=dict)
    battery_soc: dict[str, float] = Field(default_factory=dict)
    gfm_loading_mva: dict[str, float] = Field(default_factory=dict)
    islands: list[list[str]] = Field(default_factory=list)
    is_radial: bool = True
    unsupplied_loads: list[str] = Field(default_factory=list)
    served_load_mw: float = Field(default=0.0, ge=0.0)
    total_load_mw: float = Field(default=0.0, ge=0.0)
    error: str | None = None


class GridBackend(ABC):
    """Interface hiding the underlying power-flow engine from the rest of TwinGuard."""

    @abstractmethod
    def load_network(self, config: NetworkConfig) -> None:
        """Build and load a microgrid network from the given configuration."""

    @abstractmethod
    def set_switch(self, switch_id: str, closed: bool) -> None:
        """Open or close a named switch in the network."""

    @abstractmethod
    def set_dispatch(self, device_id: str, p_mw: float) -> None:
        """Set active power output (MW) for a controllable PV or battery device."""

    @abstractmethod
    def shed_load(self, load_id: str, fraction: float) -> None:
        """Shed a fraction in [0, 1] of the named load (0 = full supply, 1 = fully shed)."""

    @abstractmethod
    def run_power_flow(self) -> PowerFlowResult:
        """Solve quasi-static power flow, handling grid-forming island slack buses."""

    @abstractmethod
    def snapshot(self) -> dict[str, Any]:
        """Return a deep copy of the full backend state for checkpoints or counterfactuals."""

    @abstractmethod
    def restore(self, snap: dict[str, Any]) -> None:
        """Restore the backend to a state previously produced by snapshot()."""

    @abstractmethod
    def unsupplied_loads(self) -> list[str]:
        """Return IDs of loads that are de-energized or fully shed."""

    @abstractmethod
    def is_radial(self) -> bool:
        """Return True if the energized network graph contains no closed loops."""
