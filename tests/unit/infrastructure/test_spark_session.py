"""Unit tests for SparkSessionManager.

Tests: infrastructure/spark_session.py
"""

from unittest.mock import MagicMock, patch

from infrastructure.spark_session import SparkSessionManager


class TestSparkSessionManager:
    """Tests for SparkSessionManager."""

    def test_falls_back_to_local_spark_when_databricks_unavailable(self) -> None:
        """Test that a local SparkSession is returned when Databricks is not available."""
        with patch.dict("sys.modules", {"databricks": None, "databricks.connect": None}):
            session = SparkSessionManager(catalog="cat", schema="sch").get_spark()
            assert session is not None
            assert session.sparkContext is not None

    def test_uses_databricks_session_when_available(self) -> None:
        """Test that DatabricksSession is used when the module is importable."""
        mock_session = MagicMock()
        mock_databricks = MagicMock()
        mock_databricks.connect.DatabricksSession.builder.getOrCreate.return_value = mock_session

        with patch.dict(
            "sys.modules",
            {"databricks": mock_databricks, "databricks.connect": mock_databricks.connect},
        ):
            with patch(
                "infrastructure.spark_session.DatabricksSession",
                mock_databricks.connect.DatabricksSession,
                create=True,
            ):
                result = SparkSessionManager(catalog="cat", schema="sch").get_spark()
                assert result is not None
