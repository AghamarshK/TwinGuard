"""Tests for YAML config loading, validation, and deterministic hashing."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from twinguard.config import TwinGuardConfig, compute_config_hash, load_config

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_load_default_yaml_config() -> None:
    """The checked-in default config loads and validates cleanly."""
    cfg = load_config(REPO_ROOT / "configs" / "default.yaml")
    assert cfg.experiment_name == "default_dev"
    assert cfg.scenario_seed == 42
    assert cfg.system_id == "B5"
    assert cfg.ablation.use_verifier is True
    assert cfg.limits.v_min_pu == 0.95
    assert cfg.limits.v_max_pu == 1.05


def test_config_hash_is_stable_and_order_independent() -> None:
    """Identical configs produce identical SHA-256 digests regardless of dict key order."""
    cfg_a = load_config(REPO_ROOT / "configs" / "default.yaml")
    cfg_b = TwinGuardConfig.model_validate(cfg_a.model_dump())

    hash_a = compute_config_hash(cfg_a)
    hash_b = compute_config_hash(cfg_b)
    assert hash_a == hash_b
    assert len(hash_a) == 64

    dict_a = {"b": 2, "a": 1, "nested": {"y": True, "x": False}}
    dict_b = {"nested": {"x": False, "y": True}, "a": 1, "b": 2}
    assert compute_config_hash(dict_a) == compute_config_hash(dict_b)


def test_config_hash_changes_when_value_changes() -> None:
    """Changing a single config field must change the config hash."""
    cfg = load_config(REPO_ROOT / "configs" / "default.yaml")
    modified = cfg.model_copy(update={"scenario_seed": 43})
    assert compute_config_hash(cfg) != compute_config_hash(modified)


def test_load_config_rejects_non_mapping_yaml(tmp_path: Path) -> None:
    """A YAML file containing a list rather than a mapping raises ValueError."""
    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text("- item1\n- item2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapping"):
        load_config(bad_file)


def test_load_config_rejects_unknown_field(tmp_path: Path) -> None:
    """Unknown top-level keys are rejected by Pydantic validation."""
    bad_file = tmp_path / "extra.yaml"
    bad_file.write_text(
        "experiment_name: x\nscenario_seed: 1\nbogus_key: 123\n",
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_config(bad_file)
