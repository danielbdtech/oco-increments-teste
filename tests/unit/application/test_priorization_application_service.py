"""Unit tests for PriorizationApplicationService.

Tests: application/priorization_application_service.py
"""

from unittest.mock import MagicMock

from application.priorization_application_service import PriorizationApplicationService
from domain.entities import PriorizationResult


class TestPriorizationApplicationService:
    """Tests for PriorizationApplicationService."""

    def _make_service(self, top_n: int = 30) -> tuple[PriorizationApplicationService, MagicMock]:
        repo = MagicMock()
        service = PriorizationApplicationService(priorization_repo=repo, client_id="1", top_n=top_n)
        return service, repo

    def _make_df(self, spark, rows: list):
        from pyspark.sql.types import DoubleType, IntegerType, StringType, StructField, StructType

        target_schema = StructType(
            [
                StructField("prediction", DoubleType(), nullable=True),
                StructField("y_pred", IntegerType(), nullable=True),
                StructField("purchase_probability", DoubleType(), nullable=True),
            ]
        )
        schema = StructType(
            [
                StructField("store_id", StringType(), nullable=False),
                StructField("product_id", StringType(), nullable=False),
                StructField("client_id", StringType(), nullable=False),
                StructField("target", target_schema, nullable=True),
            ]
        )
        return spark.createDataFrame(rows, schema)

    def test_execute_returns_priorization_result(self, spark) -> None:
        """Test that execute returns a valid PriorizationResult."""
        service, repo = self._make_service()
        repo.get_recommendations.return_value = self._make_df(
            spark, [("s1", "p1", "1", (0.9, 1, 0.9)), ("s1", "p2", "1", (0.8, 1, 0.8))]
        )

        result = service.execute("exec-001", pipeline_execution_id="pipe-001")

        assert isinstance(result, PriorizationResult)
        assert result.execution_id == "exec-001"
        assert result.client_id == "1"
        assert result.success is True

    def test_execute_calls_get_recommendations_with_client_id(self, spark) -> None:
        """Test that the service queries recommendations for the correct client."""
        service, repo = self._make_service()
        repo.get_recommendations.return_value = self._make_df(spark, [])

        service.execute("exec-002", pipeline_execution_id="pipe-002")

        repo.get_recommendations.assert_called_once_with("1")

    def test_execute_persists_when_records_exist(self, spark) -> None:
        """Test that save_prioritized is called when there are records after prioritization."""
        service, repo = self._make_service()
        repo.get_recommendations.return_value = self._make_df(spark, [("s1", "p1", "1", (0.9, 1, 0.9))])

        service.execute("exec-003", pipeline_execution_id="pipe-003")

        repo.save_prioritized.assert_called_once()

    def test_execute_output_includes_pipeline_execution_id(self, spark) -> None:
        """Test that the saved DataFrame includes _pipeline_execution_id column."""
        service, repo = self._make_service()
        repo.get_recommendations.return_value = self._make_df(spark, [("s1", "p1", "1", (0.9, 1, 0.9))])

        service.execute("exec-003b", pipeline_execution_id="pipe-003b")

        saved_df = repo.save_prioritized.call_args[0][0]
        assert "_pipeline_execution_id" in saved_df.columns
        assert saved_df.first()["_pipeline_execution_id"] == "pipe-003b"

    def test_execute_does_not_persist_when_no_records(self, spark) -> None:
        """Test that save_prioritized is NOT called when there are no records."""
        service, repo = self._make_service()
        repo.get_recommendations.return_value = self._make_df(spark, [])

        result = service.execute("exec-004", pipeline_execution_id="pipe-004")

        repo.save_prioritized.assert_not_called()
        assert result.records_processed == 0

    def test_execute_passes_top_n_to_aggregate(self, spark) -> None:
        """Test that top_n is passed correctly and limits per-store results."""
        service, repo = self._make_service(top_n=2)
        rows = [("store-1", f"prod-{i}", "1", (0.9, 1, float(i) / 10)) for i in range(1, 6)]
        repo.get_recommendations.return_value = self._make_df(spark, rows)

        result = service.execute("exec-005", pipeline_execution_id="pipe-005")

        # With top_n=2 and all products in the same store, only 2 records
        assert result.records_processed == 2
