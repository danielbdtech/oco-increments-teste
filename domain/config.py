"""Domain configuration for IncrementsPriorization.

Loaded from YAML file in S3.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PriorizationConfig:
    """Configuration for the priorization section."""

    input_table: str
    output_table: str
    top_n: int = 30

    def __post_init__(self) -> None:
        """Validate all required fields."""
        if not self.input_table:
            raise ValueError("priorization.input_table cannot be empty")
        if not self.output_table:
            raise ValueError("priorization.output_table cannot be empty")
        if self.top_n <= 0:
            raise ValueError("priorization.top_n must be greater than 0")


@dataclass(frozen=True)
class IncrementsPriorizationConfig:
    """Configuration for IncrementsPriorization.

    Loaded from YAML file in S3.
    """

    client_id: str
    priorization: PriorizationConfig

    def __post_init__(self) -> None:
        """Validate all required fields."""
        if not self.client_id:
            raise ValueError("client_id cannot be empty")
