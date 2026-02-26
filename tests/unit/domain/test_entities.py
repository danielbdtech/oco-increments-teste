"""Unit tests for domain entities.

Tests: domain/entities.py
"""

from domain.entities import PriorizationResult


class TestPriorizationResult:
    """Tests for PriorizationResult entity."""

    def test_has_records_returns_true_when_processed(self) -> None:
        """Test has_records is True when records_processed > 0."""
        result = PriorizationResult(execution_id="exec-1", client_id="1", records_processed=10, success=True)
        assert result.has_records is True

    def test_has_records_returns_false_when_empty(self) -> None:
        """Test has_records is False when records_processed == 0."""
        result = PriorizationResult(execution_id="exec-1", client_id="1", records_processed=0, success=True)
        assert result.has_records is False

    def test_result_fields_are_accessible(self) -> None:
        """Test that all result fields are correctly set."""
        result = PriorizationResult(execution_id="exec-2", client_id="42", records_processed=5, success=True)
        assert result.execution_id == "exec-2"
        assert result.client_id == "42"
        assert result.records_processed == 5
        assert result.success is True
