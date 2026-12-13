"""Static boundary tests ensuring agent/ and twin/ never import plant internals."""

import ast
from pathlib import Path

from twinguard.telemetry.tools import ToolLayer

REPO_ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_PREFIXES = ("twinguard.sim", "sim", "pandapower")


def _imports_in_file(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append(node.module)
    return found


def test_agent_and_twin_never_import_sim_or_pandapower() -> None:
    """No module in agent/ or twin/ may import from sim/ or pandapower."""
    offenders: list[str] = []
    for package_name in ("agent", "twin"):
        pkg_dir = REPO_ROOT / "src" / "twinguard" / package_name
        for py_file in pkg_dir.rglob("*.py"):
            for mod in _imports_in_file(py_file):
                if any(mod == p or mod.startswith(f"{p}.") for p in FORBIDDEN_PREFIXES):
                    offenders.append(f"{py_file.relative_to(REPO_ROOT)} imports {mod}")
    assert offenders == [], f"Forbidden imports found: {offenders}"


def test_tool_layer_public_api_exposes_no_plant() -> None:
    """The agent-facing ToolLayer interface exposes only the six documented tool methods."""
    public_methods = {
        name
        for name in dir(ToolLayer)
        if not name.startswith("_") and callable(getattr(ToolLayer, name))
    }
    expected = {
        "read_telemetry",
        "run_diagnosis",
        "get_switch_status",
        "operate_switch",
        "set_dispatch",
        "shed_load",
    }
    assert public_methods == expected
    assert "plant" not in dir(ToolLayer)
