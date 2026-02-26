"""Unit tests for ConfigLoader.

Tests: infrastructure/config_loader.py
"""

import tempfile

import pytest
import yaml

from infrastructure.config_loader import ConfigLoader


class TestConfigLoader:
    """Tests for ConfigLoader."""

    def test_load_from_file_returns_valid_config(self) -> None:
        """Test loading a valid YAML file returns a correct config."""
        raw = {
            "client_id": "1",
            "priorization": {
                "input_table": "catalog.schema.input",
                "output_table": "catalog.schema.output",
                "top_n": 30,
            },
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            yaml.dump(raw, f)
            tmp_path = f.name

        config = ConfigLoader().load_from_file(tmp_path)

        assert config.client_id == "1"
        assert config.priorization.input_table == "catalog.schema.input"
        assert config.priorization.output_table == "catalog.schema.output"
        assert config.priorization.top_n == 30

    def test_load_from_file_uses_default_top_n(self) -> None:
        """Test that top_n defaults to 30 when not specified in YAML."""
        raw = {
            "client_id": "1",
            "priorization": {
                "input_table": "catalog.schema.input",
                "output_table": "catalog.schema.output",
            },
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            yaml.dump(raw, f)
            tmp_path = f.name

        config = ConfigLoader().load_from_file(tmp_path)

        assert config.priorization.top_n == 30

    def test_parse_s3_path(self) -> None:
        """Test S3 path parsing into bucket and key."""
        bucket, key = ConfigLoader._parse_s3_path("s3://my-bucket/path/to/config.yml")
        assert bucket == "my-bucket"
        assert key == "path/to/config.yml"

    def test_missing_client_id_raises(self) -> None:
        """Test that a config with empty client_id raises an error."""
        raw = {
            "client_id": "",
            "priorization": {
                "input_table": "catalog.schema.input",
                "output_table": "catalog.schema.output",
            },
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            yaml.dump(raw, f)
            tmp_path = f.name

        with pytest.raises(ValueError, match="client_id cannot be empty"):
            ConfigLoader().load_from_file(tmp_path)
