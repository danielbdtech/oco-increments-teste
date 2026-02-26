"""Shared test fixtures for unit tests."""

import os
import shutil
import sys
from unittest.mock import MagicMock

# Mock Databricks antes de qualquer import de PySpark
sys.modules["databricks"] = MagicMock()
sys.modules["databricks.connect"] = MagicMock()
sys.modules["databricks.connect.session"] = MagicMock()

# Garante que workers Spark usam o mesmo Python do driver
os.environ["PYSPARK_PYTHON"] = sys.executable
os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable

import pytest  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402


@pytest.fixture(scope="session")
def spark() -> SparkSession:
    """Create a local SparkSession for testing."""
    warehouse_dir = "/tmp/spark-warehouse"
    if os.path.exists(warehouse_dir):
        shutil.rmtree(warehouse_dir)
    os.makedirs(warehouse_dir, exist_ok=True)

    session = (
        SparkSession.builder.appName("unit-tests")
        .master("local[2]")
        .config("spark.sql.warehouse.dir", warehouse_dir)
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture
def mock_context() -> "PriorizationContext":  # noqa: F821
    """Create a mock PriorizationContext with mocked repositories."""
    from domain.priorization_context import PriorizationContext

    return PriorizationContext(
        priorization_repo=MagicMock(),
    )
