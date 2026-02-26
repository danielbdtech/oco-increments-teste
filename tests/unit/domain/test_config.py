"""Unit tests for IncrementsPriorizationConfig.

Tests: domain/config.py
"""

import pytest

from domain.config import IncrementsPriorizationConfig, PriorizationConfig


def _make_priorization_config(
    input_table: str = "catalog.schema.input",
    output_table: str = "catalog.schema.output",
    top_n: int = 30,
) -> PriorizationConfig:
    return PriorizationConfig(input_table=input_table, output_table=output_table, top_n=top_n)


class TestPriorizationConfig:
    """Tests for PriorizationConfig value object."""

    def test_valid_config_is_created(self) -> None:
        """Test that a valid config is created."""
        cfg = _make_priorization_config()
        assert cfg.input_table == "catalog.schema.input"
        assert cfg.output_table == "catalog.schema.output"
        assert cfg.top_n == 30

    def test_empty_input_table_raises(self) -> None:
        """Test that empty input_table raises ValueError."""
        with pytest.raises(ValueError, match="priorization.input_table cannot be empty"):
            _make_priorization_config(input_table="")

    def test_empty_output_table_raises(self) -> None:
        """Test that empty output_table raises ValueError."""
        with pytest.raises(ValueError, match="priorization.output_table cannot be empty"):
            _make_priorization_config(output_table="")

    def test_zero_top_n_raises(self) -> None:
        """Test that top_n <= 0 raises ValueError."""
        with pytest.raises(ValueError, match="priorization.top_n must be greater than 0"):
            _make_priorization_config(top_n=0)

    def test_negative_top_n_raises(self) -> None:
        """Test that negative top_n raises ValueError."""
        with pytest.raises(ValueError, match="priorization.top_n must be greater than 0"):
            _make_priorization_config(top_n=-5)

    def test_config_is_immutable(self) -> None:
        """Test that config is frozen."""
        cfg = _make_priorization_config()
        with pytest.raises(Exception):
            cfg.input_table = "other"  # type: ignore[misc]


class TestIncrementsPriorizationConfig:
    """Tests for IncrementsPriorizationConfig."""

    def test_valid_config_is_created(self) -> None:
        """Test that a valid config is created successfully."""
        config = IncrementsPriorizationConfig(
            client_id="1",
            priorization=_make_priorization_config(),
        )
        assert config.client_id == "1"
        assert config.priorization.input_table == "catalog.schema.input"
        assert config.priorization.top_n == 30

    def test_empty_client_id_raises(self) -> None:
        """Test that empty client_id raises ValueError."""
        with pytest.raises(ValueError, match="client_id cannot be empty"):
            IncrementsPriorizationConfig(client_id="", priorization=_make_priorization_config())

    def test_config_is_immutable(self) -> None:
        """Test that config is frozen (immutable)."""
        config = IncrementsPriorizationConfig(client_id="1", priorization=_make_priorization_config())
        with pytest.raises(Exception):
            config.client_id = "2"  # type: ignore[misc]
