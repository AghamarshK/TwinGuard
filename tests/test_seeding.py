"""Tests for deterministic child seed derivation and split classification."""

import pytest

from twinguard.seeding import (
    COMPONENT_NAMES,
    classify_seed_split,
    derive_component_seeds,
    derive_seed,
)


def test_derive_seed_is_reproducible() -> None:
    """Same scenario seed and component name always produce the same child seed."""
    assert derive_seed(42, "sensors") == derive_seed(42, "sensors")
    assert derive_seed(0, "traces") == derive_seed(0, "traces")


def test_derive_component_seeds_are_distinct() -> None:
    """All standard component seeds derived from one scenario seed are distinct."""
    seeds = derive_component_seeds(123)
    assert set(seeds.keys()) == set(COMPONENT_NAMES)
    assert len(set(seeds.values())) == len(COMPONENT_NAMES)


def test_changing_scenario_seed_changes_child_seeds() -> None:
    """Different scenario seeds yield different child seeds for each component."""
    seeds_a = derive_component_seeds(1)
    seeds_b = derive_component_seeds(2)
    for name in COMPONENT_NAMES:
        assert seeds_a[name] != seeds_b[name]


def test_derive_seed_rejects_invalid_inputs() -> None:
    """Negative scenario seed and empty component name raise ValueError."""
    with pytest.raises(ValueError, match="non-negative"):
        derive_seed(-1, "sensors")
    with pytest.raises(ValueError, match="non-empty"):
        derive_seed(1, "")


def test_classify_seed_split() -> None:
    """Seed ranges match the dev, tuning, and eval splits in AI_BUILDER_GUIDE."""
    assert classify_seed_split(0) == "dev"
    assert classify_seed_split(999) == "dev"
    assert classify_seed_split(1000) == "tuning"
    assert classify_seed_split(1999) == "tuning"
    assert classify_seed_split(10000) == "eval"
    assert classify_seed_split(12345) == "eval"
    with pytest.raises(ValueError, match="unassigned"):
        classify_seed_split(5000)
