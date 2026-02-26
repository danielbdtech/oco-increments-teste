"""Aggregate Root for IncrementsPriorization.

Encapsulates all prioritization business rules:
- Orders recommendations by purchase_probability DESC per store
- Assigns a sequential priority (1-based row_number)
- Keeps only top_n products per store
- Removes model_selector_id from the output
"""

from dataclasses import dataclass

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F


@dataclass
class IncrementsPriorization:
    """Aggregate Root that applies prioritization rules to ML recommendations."""

    name: str
    client_id: str
    top_n: int = 30
    enabled: bool = True

    def __post_init__(self) -> None:
        """Validate aggregate invariants."""
        if not self.name or not self.name.strip():
            raise ValueError("name cannot be empty")
        if not self.client_id or not self.client_id.strip():
            raise ValueError("client_id cannot be empty")
        if self.top_n <= 0:
            raise ValueError("top_n must be greater than 0")

    def prioritize(self, df: DataFrame) -> DataFrame:
        """Apply prioritization rules to the recommendations DataFrame.

        Partitions by store_id, orders by target.purchase_probability DESC,
        assigns a sequential priority column, filters top_n per store,
        and removes model_selector_id.

        Args:
            df: Input DataFrame with ML recommendations.

        Returns:
            Prioritized DataFrame with a `priority` column and without `model_selector_id`.
        """
        if not self.enabled:
            output_schema = self._output_schema(df)
            return df.sparkSession.createDataFrame([], output_schema)

        required_columns = {"store_id", "target"}
        missing = required_columns - set(df.columns)
        if missing:
            output_schema = self._output_schema(df)
            return df.sparkSession.createDataFrame([], output_schema)

        window = Window.partitionBy("store_id").orderBy(F.col("target.purchase_probability").desc())

        result = df.withColumn("priority", F.row_number().over(window)).filter(F.col("priority") <= self.top_n)

        if "model_selector_id" in result.columns:
            result = result.drop("model_selector_id")

        return result

    def _output_schema(self, df: DataFrame):  # type: ignore[return]
        """Build the expected output schema (input schema minus model_selector_id plus priority).

        Args:
            df: Input DataFrame used to derive the schema.

        Returns:
            StructType for an empty output DataFrame.
        """
        from pyspark.sql.types import IntegerType, StructField

        fields = [f for f in df.schema.fields if f.name != "model_selector_id"]
        fields.append(StructField("priority", IntegerType(), nullable=False))
        from pyspark.sql.types import StructType

        return StructType(fields)
