"""Context object for IncrementsPriorization domain."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain.repositories import PriorizationRepository


@dataclass(frozen=True)
class PriorizationContext:
    """Type-safe context carrying repository dependencies."""

    priorization_repo: "PriorizationRepository"
