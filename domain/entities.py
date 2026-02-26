"""Domain entities for IncrementsPriorization."""

from dataclasses import dataclass


@dataclass
class PriorizationResult:
    """Entity representing the result of a priorization execution."""

    execution_id: str
    client_id: str
    records_processed: int
    success: bool

    @property
    def has_records(self) -> bool:
        """Return True if any records were processed."""
        return self.records_processed > 0
