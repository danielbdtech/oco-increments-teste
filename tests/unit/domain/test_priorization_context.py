"""Unit tests for PriorizationContext.

Tests: domain/priorization_context.py
"""

from unittest.mock import MagicMock

import pytest

from domain.priorization_context import PriorizationContext


class TestPriorizationContext:
    """Tests for PriorizationContext."""

    def test_context_is_created_with_repo(self) -> None:
        """Test that context is created with a repository."""
        repo = MagicMock()
        ctx = PriorizationContext(priorization_repo=repo)
        assert ctx.priorization_repo is repo

    def test_context_is_immutable(self) -> None:
        """Test that context is a frozen value object."""
        ctx = PriorizationContext(priorization_repo=MagicMock())
        with pytest.raises(Exception):
            ctx.priorization_repo = MagicMock()  # type: ignore[misc]
