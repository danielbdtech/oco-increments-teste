"""SparkSession management for IncrementsPriorization."""

from pyspark.sql import SparkSession


class SparkSessionManager:
    """Manages SparkSession lifecycle for the pipeline."""

    def __init__(self, catalog: str, schema: str) -> None:
        self.catalog = catalog
        self.schema = schema

    def get_spark(self) -> SparkSession:
        """Get or create a SparkSession configured with the given catalog and schema.

        Returns:
            Active SparkSession instance.
        """
        try:
            from databricks.connect import DatabricksSession

            session: SparkSession = DatabricksSession.builder.getOrCreate()
            return session
        except ImportError:
            return (
                SparkSession.builder.appName("increments-priorization")
                .config("spark.sql.catalog.spark_catalog.default-database", f"{self.catalog}.{self.schema}")
                .getOrCreate()
            )
