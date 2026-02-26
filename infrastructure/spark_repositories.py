"""Spark implementation of PriorizationRepository."""

from pyspark.sql import DataFrame, SparkSession

from domain.repositories import PriorizationRepository


class SparkPriorizationRepository(PriorizationRepository):
    """Spark implementation of PriorizationRepository."""

    def __init__(self, spark: SparkSession, input_table: str, output_table: str) -> None:
        self.spark = spark
        self.input_table = input_table
        self.output_table = output_table

    def get_recommendations(self, client_id: str) -> DataFrame:
        """Get ML recommendation records for a client.

        Args:
            client_id: The client identifier.

        Returns:
            Spark DataFrame with ML recommendations for the given client.
        """
        return self.spark.sql(f"""
            SELECT *
            FROM {self.input_table}
            WHERE client_id = '{client_id}'
        """)

    def save_prioritized(self, df: DataFrame, client_id: str) -> None:
        """Persist prioritized recommendations to the output table.

        Args:
            df: DataFrame with prioritized records to persist.
            client_id: The client identifier.
        """
        df.write.mode("overwrite").saveAsTable(self.output_table)
