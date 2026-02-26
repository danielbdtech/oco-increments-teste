"""Repository interface for priorization recommendations."""

from abc import ABC, abstractmethod

from pyspark.sql import DataFrame


class PriorizationRepository(ABC):
    """Repository interface for ML recommendations."""

    @abstractmethod
    def get_recommendations(self, client_id: str) -> DataFrame:
        """Get ML recommendation records for a client.

        Args:
            client_id: The client identifier.

        Returns:
            Spark DataFrame with ML recommendations.
        """
        pass

    @abstractmethod
    def save_prioritized(self, df: DataFrame, client_id: str) -> None:
        """Persist prioritized recommendations.

        Args:
            df: DataFrame with prioritized records to persist.
            client_id: The client identifier.
        """
        pass
