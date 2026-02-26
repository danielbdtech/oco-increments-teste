"""Unit tests for IncrementsPriorization aggregate root.

Tests: domain/increments_priorization.py
"""

import pytest
from pyspark.sql import SparkSession
from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

from domain.increments_priorization import IncrementsPriorization

TARGET_SCHEMA = StructType(
    [
        StructField("prediction", DoubleType(), nullable=True),
        StructField("y_pred", IntegerType(), nullable=True),
        StructField("purchase_probability", DoubleType(), nullable=True),
    ]
)

SCHEMA = StructType(
    [
        StructField("store_id", StringType(), nullable=False),
        StructField("product_id", StringType(), nullable=False),
        StructField("event_at", TimestampType(), nullable=True),
        StructField("target", TARGET_SCHEMA, nullable=True),
        StructField("_processed_at", TimestampType(), nullable=True),
        StructField("_model_uri", StringType(), nullable=True),
        StructField("origin", StringType(), nullable=True),
        StructField("origin_type", StringType(), nullable=True),
        StructField("client_id", StringType(), nullable=False),
        StructField("model_selector_id", StringType(), nullable=True),
    ]
)


def _make_row(store_id: str, product_id: str, purchase_probability: float, client_id: str = "1"):
    return (store_id, product_id, None, (0.9, 1, purchase_probability), None, None, None, None, client_id, "sel-1")


class TestIncrementsPriorizationCreation:
    """Tests for aggregate creation and invariants."""

    def test_valid_aggregate_is_created(self) -> None:
        """Test that a valid aggregate is created."""
        agg = IncrementsPriorization(name="test", client_id="1")
        assert agg.name == "test"
        assert agg.client_id == "1"
        assert agg.top_n == 30
        assert agg.enabled is True

    def test_empty_name_raises(self) -> None:
        """Test that empty name raises ValueError."""
        with pytest.raises(ValueError, match="name cannot be empty"):
            IncrementsPriorization(name="", client_id="1")

    def test_whitespace_name_raises(self) -> None:
        """Test that whitespace-only name raises ValueError."""
        with pytest.raises(ValueError, match="name cannot be empty"):
            IncrementsPriorization(name="   ", client_id="1")

    def test_empty_client_id_raises(self) -> None:
        """Test that empty client_id raises ValueError."""
        with pytest.raises(ValueError, match="client_id cannot be empty"):
            IncrementsPriorization(name="test", client_id="")

    def test_zero_top_n_raises(self) -> None:
        """Test that top_n <= 0 raises ValueError."""
        with pytest.raises(ValueError, match="top_n must be greater than 0"):
            IncrementsPriorization(name="test", client_id="1", top_n=0)


class TestPrioritize:
    """Tests for IncrementsPriorization.prioritize method."""

    def test_priority_column_is_added(self, spark: SparkSession) -> None:
        """Test that a priority column is added to the output."""
        agg = IncrementsPriorization(name="test", client_id="1")
        data = [_make_row("store-1", "prod-1", 0.9), _make_row("store-1", "prod-2", 0.7)]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.prioritize(df)

        assert "priority" in result.columns

    def test_model_selector_id_is_removed(self, spark: SparkSession) -> None:
        """Test that model_selector_id column is removed from output."""
        agg = IncrementsPriorization(name="test", client_id="1")
        data = [_make_row("store-1", "prod-1", 0.9)]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.prioritize(df)

        assert "model_selector_id" not in result.columns

    def test_products_ordered_by_purchase_probability_desc(self, spark: SparkSession) -> None:
        """Test that products are ordered by purchase_probability descending within each store."""
        agg = IncrementsPriorization(name="test", client_id="1")
        data = [
            _make_row("store-1", "prod-low", 0.3),
            _make_row("store-1", "prod-high", 0.9),
            _make_row("store-1", "prod-mid", 0.6),
        ]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.prioritize(df)
        rows = result.orderBy("priority").collect()

        assert rows[0]["product_id"] == "prod-high"
        assert rows[0]["priority"] == 1
        assert rows[1]["product_id"] == "prod-mid"
        assert rows[1]["priority"] == 2
        assert rows[2]["product_id"] == "prod-low"
        assert rows[2]["priority"] == 3

    def test_priority_is_partitioned_by_store(self, spark: SparkSession) -> None:
        """Test that priority resets to 1 for each store."""
        agg = IncrementsPriorization(name="test", client_id="1")
        data = [
            _make_row("store-1", "prod-A", 0.9),
            _make_row("store-2", "prod-B", 0.8),
        ]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.prioritize(df)
        priorities = {row["store_id"]: row["priority"] for row in result.collect()}

        assert priorities["store-1"] == 1
        assert priorities["store-2"] == 1

    def test_top_n_limits_products_per_store(self, spark: SparkSession) -> None:
        """Test that at most top_n products are returned per store."""
        agg = IncrementsPriorization(name="test", client_id="1", top_n=2)
        data = [_make_row("store-1", f"prod-{i}", float(i) / 10) for i in range(1, 6)]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.prioritize(df)

        assert result.count() == 2

    def test_disabled_aggregate_returns_empty(self, spark: SparkSession) -> None:
        """Test that disabled aggregate returns empty DataFrame preserving schema."""
        agg = IncrementsPriorization(name="test", client_id="1", enabled=False)
        data = [_make_row("store-1", "prod-1", 0.9)]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.prioritize(df)

        assert result.count() == 0

    def test_missing_required_column_returns_empty(self, spark: SparkSession) -> None:
        """Test graceful handling when a required column is absent."""
        agg = IncrementsPriorization(name="test", client_id="1")
        partial_schema = StructType([StructField("client_id", StringType(), nullable=False)])
        df = spark.createDataFrame([("1",)], partial_schema)

        result = agg.prioritize(df)

        assert result.count() == 0

    def test_multiple_stores_correct_total_count(self, spark: SparkSession) -> None:
        """Test total output count when multiple stores have more than top_n products."""
        agg = IncrementsPriorization(name="test", client_id="1", top_n=3)
        data = [_make_row("store-1", f"s1-prod-{i}", float(i) / 10) for i in range(1, 6)] + [
            _make_row("store-2", f"s2-prod-{i}", float(i) / 10) for i in range(1, 4)
        ]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.prioritize(df)

        # store-1: 5 products → capped at 3; store-2: 3 products → all 3
        assert result.count() == 6
