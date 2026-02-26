"""Application Service for IncrementsPriorization.

Application layer: Orchestrates use cases without business logic.
"""

import logging

from pyspark.sql import functions as F

from domain.entities import PriorizationResult
from domain.increments_priorization import IncrementsPriorization
from domain.repositories import PriorizationRepository

logger = logging.getLogger(__name__)


class PriorizationApplicationService:
    """Application service for orchestrating the priorization pipeline.

    Responsibilities:
    - Coordinate workflow between repositories and domain
    - Handle transaction boundaries
    - No business logic (delegates to domain)
    """

    def __init__(
        self,
        priorization_repo: PriorizationRepository,
        client_id: str,
        top_n: int = 30,
    ) -> None:
        self.priorization_repo = priorization_repo
        self.client_id = client_id
        self.top_n = top_n

    def execute(self, execution_id: str, pipeline_execution_id: str) -> PriorizationResult:
        """Execute the priorization use case.

        Reads ML recommendations, applies prioritization rules, adds lineage columns,
        and persists the result if any records are produced.

        Args:
            execution_id: Unique identifier for this run (UUID).
            pipeline_execution_id: Upstream pipeline execution ID for lineage tracking.

        Returns:
            PriorizationResult with execution outcome.
        """
        logger.info(f"Starting execution: {execution_id} for client: {self.client_id}")

        aggregate = IncrementsPriorization(
            name=f"priorization-{execution_id}",
            client_id=self.client_id,
            top_n=self.top_n,
        )

        recommendations_df = self.priorization_repo.get_recommendations(self.client_id)
        prioritized_df = aggregate.prioritize(recommendations_df)
        records_processed = prioritized_df.count()

        if records_processed > 0:
            output_df = prioritized_df.withColumn("_pipeline_execution_id", F.lit(pipeline_execution_id))
            self.priorization_repo.save_prioritized(output_df, self.client_id)

        logger.info(f"Execution {execution_id} completed. Records processed: {records_processed}")

        return PriorizationResult(
            execution_id=execution_id,
            client_id=self.client_id,
            records_processed=records_processed,
            success=True,
        )
