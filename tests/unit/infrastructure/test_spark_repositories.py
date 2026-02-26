"""Unit tests for SparkPriorizationRepository.

Tests: infrastructure/spark_repositories.py
"""

from unittest.mock import MagicMock

from pyspark.sql import SparkSession
from pyspark.sql.types import StringType, StructField, StructType

from infrastructure.spark_repositories import SparkPriorizationRepository

SCHEMA = StructType(
    [
        StructField("store_id", StringType(), nullable=False),
        StructField("product_id", StringType(), nullable=False),
        StructField("client_id", StringType(), nullable=False),
    ]
)


class TestSparkPriorizationRepository:
    """Tests for SparkPriorizationRepository."""

    def test_get_recommendations_returns_records_for_client(self, spark: SparkSession) -> None:
        """Test that get_recommendations reads from the input table filtered by client_id."""
        spark.createDataFrame([("store-1", "prod-1", "1"), ("store-1", "prod-2", "2")], SCHEMA).createOrReplaceTempView(
            "test_input"
        )
        repo = SparkPriorizationRepository(spark=spark, input_table="test_input", output_table="unused")

        result = repo.get_recommendations("1")

        assert result.count() == 1
        assert result.collect()[0]["client_id"] == "1"

    def test_get_recommendations_returns_empty_when_no_match(self, spark: SparkSession) -> None:
        """Test that get_recommendations returns empty DataFrame when no records match."""
        spark.createDataFrame([("store-1", "prod-1", "2")], SCHEMA).createOrReplaceTempView("test_input_empty")
        repo = SparkPriorizationRepository(spark=spark, input_table="test_input_empty", output_table="unused")

        result = repo.get_recommendations("99")

        assert result.count() == 0

    def test_save_prioritized_calls_write(self, spark: SparkSession) -> None:
        """Test that save_prioritized triggers a DataFrame write."""
        mock_df = MagicMock()
        mock_df.write.mode.return_value.saveAsTable = MagicMock()

        repo = SparkPriorizationRepository(spark=spark, input_table="t_in", output_table="t_out")
        repo.save_prioritized(mock_df, "1")

        mock_df.write.mode.assert_called_once_with("overwrite")
        mock_df.write.mode.return_value.saveAsTable.assert_called_once_with("t_out")
