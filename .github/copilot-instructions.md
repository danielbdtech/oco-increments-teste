# GitHub Copilot Instructions — increments-priorization

## What This Project Does

Reads ML recommendations from a Spark table and applies prioritization rules per store:
1. Filter by `client_id`
2. Partition by `store_id`, order by `target.purchase_probability` DESC (nested struct)
3. Add `priority` column (1-based `row_number`)
4. Keep only `priority <= top_n` (default: 30)
5. Drop `model_selector_id` from output
6. Add `_pipeline_execution_id` lineage column before saving

## Project-Specific Conventions

**Spelling**: The project consistently uses `priorization` (not "prioritization") — all class names, file names, and variable names follow this spelling.

**Nested struct access**: `purchase_probability` lives inside a `target` struct. Always access it as `F.col("target.purchase_probability")`, never as a flat column.

**Save mode is `overwrite`** (not `append`): `SparkPriorizationRepository.save_prioritized` uses `.write.mode("overwrite").saveAsTable(...)` — output table is fully replaced each run.

**Lineage column added in application layer**: `_pipeline_execution_id` is injected in `PriorizationApplicationService.execute()` via `F.lit(pipeline_execution_id)` — it is **not** a domain concern.

**Two execution IDs on `execute()`**: `execution_id` (this run's UUID, for logging) and `pipeline_execution_id` (upstream pipeline ID, persisted as lineage column). Both are required.

**`top_n` flows through all layers**: config YAML → `PriorizationConfig.top_n` → `PriorizationApplicationService(top_n=...)` → `IncrementsPriorization(top_n=...)` → `Window` filter.

## Architecture

DDD Layered — dependency rule: `infrastructure → domain`, `application → domain`. Domain never imports from infrastructure or application.

```
domain/increments_priorization.py    ← Aggregate Root (all business rules: window, row_number, drop column)
domain/config.py                     ← IncrementsPriorizationConfig + PriorizationConfig (frozen dataclasses)
domain/entities.py                   ← PriorizationResult (result entity)
domain/repositories/                 ← PriorizationRepository ABC
application/priorization_application_service.py  ← Orchestration + lineage column injection
infrastructure/spark_repositories.py ← SparkPriorizationRepository (SQL read, overwrite write)
infrastructure/config_loader.py      ← Loads YAML from S3 or local file
infrastructure/spark_session.py      ← Tries DatabricksSession first, falls back to local Spark
main.py                              ← CLI entry point (argparse)
```

## Input Schema

The input `target` column is a nested struct: `StructType([prediction: Double, y_pred: Integer, purchase_probability: Double])`. Tests use a `_make_row()` helper that constructs the tuple as `(store_id, product_id, event_at, (prediction, y_pred, purchase_probability), ...)`.

## Config YAML

```yaml
client_id: "1"
priorization:
  input_table: "catalog.schema.model_recommendations"
  output_table: "catalog.schema.prioritized_recommendations"
  top_n: 30
```

## Developer Workflows

```bash
make install   # create .venv and install all deps
make test      # run full pytest suite
make coverage  # tests + HTML coverage report
make check     # lint + format + bandit + semgrep + secrets + mypy + test + audit
```

Run a specific test: `make test-specific TEST=tests/unit/domain/test_increments_priorization.py`

## Testing Patterns

- **`conftest.py` order matters**: Databricks `sys.modules` mocks and `PYSPARK_PYTHON`/`PYSPARK_DRIVER_PYTHON` env vars must be set *before* any PySpark import. Use `# noqa: E402` on imports that follow.
- **`spark` fixture** is `scope="session"` — a single local `SparkSession` shared across all tests.
- **Nested-struct rows in tests**: Build test data as tuples matching the full schema, using `_make_row()` helpers rather than inline dicts.
- **Never `patch.object(df, "write", mock)`** — `DataFrame.write` is a read-only property in PySpark. Mock the full DataFrame with `MagicMock()` instead.
- **Empty-output tests**: Check both `result.count() == 0` *and* `result.schema == expected_schema` because `_output_schema()` adds `priority` and drops `model_selector_id`.

## CLI Parameters

```
--database_catalog     Databricks catalog name
--database_schema      Databricks schema name
--config_s3_path       s3://bucket/path/config.yml
--pipeline_execution_id  Upstream pipeline execution ID (persisted as _pipeline_execution_id)
--uuid                 This run's UUID (auto-generated if omitted)
```

## Padrão de Projetos do Time

Este arquivo define os padrões de arquitetura, código e testes adotados pelo time de Product Engineering para **qualquer tipo de projeto** Python com PySpark.

- **Linguagem:** Python 3.12
- **Framework de processamento:** Apache Spark (PySpark)
- **Arquitetura:** Domain-Driven Design (DDD) — Layered Architecture
- **Gerenciador de pacotes:** pip + poetry (para lock e auditoria)
- **Qualidade:** black, ruff, mypy (strict)
- **Testes:** pytest + PySpark local

---

## Arquitetura e Camadas

Todo projeto do time segue a mesma separação de responsabilidades:

```
domain/          ← Regras de negócio puras. Sem dependências externas.
application/     ← Orquestração de casos de uso. Sem lógica de negócio.
infrastructure/  ← Implementações técnicas (Spark, S3, config). Depende do domain.
main.py          ← Ponto de entrada CLI (argparse).
tests/           ← unit/ e integration/ espelhando a estrutura do projeto.
```

### Regra de Dependência (nunca violar)

```
infrastructure → domain ✅
application    → domain ✅
domain         → infrastructure ✗  (proibido)
domain         → application    ✗  (proibido)
```

---

## Camada Domain

O domain contém **apenas** regras e conceitos de negócio. Nunca importa `pyspark`, `boto3` ou qualquer lib de infraestrutura diretamente — use `TYPE_CHECKING` quando necessário.

### Aggregate Root

Cada projeto tem um ou mais Aggregate Roots — a entidade central que encapsula a lógica do negócio e garante invariantes. **Pode importar `pyspark.sql.DataFrame` diretamente** pois é a linguagem ubíqua do domínio neste time.

```python
# domain/<aggregate>.py
from dataclasses import dataclass

from pyspark.sql import DataFrame


@dataclass
class <Aggregate>:
    """<Docstring descrevendo o aggregate root>."""

    name: str
    client_id: str
    enabled: bool = True

    def __post_init__(self) -> None:
        """Validate aggregate invariants."""
        if not self.name or not self.name.strip():
            raise ValueError("name cannot be empty")
        if not self.client_id or not self.client_id.strip():
            raise ValueError("client_id cannot be empty")

    def <metodo_principal>(self, df: DataFrame) -> DataFrame:
        """<Docstring>.

        Args:
            df: Input DataFrame.

        Returns:
            Processed DataFrame.
        """
        if not self.enabled:
            return df.sparkSession.createDataFrame([], df.schema)
        ...
```

### Entities e Value Objects

```python
# domain/entities.py
from dataclasses import dataclass


@dataclass
class <ResultEntity>:
    """Entity representing the result of an execution."""

    execution_id: str
    client_id: str
    records_processed: int
    success: bool

    @property
    def has_records(self) -> bool:
        """Return True if any records were processed."""
        return self.records_processed > 0


@dataclass(frozen=True)
class <FilterValueObject>:
    """Value Object imutável — critérios de filtragem."""

    client_id: str
    model_version: str | None = None
```

### Config — Value Objects aninhados (frozen)

Toda configuração do projeto é um conjunto de frozen dataclasses carregados do YAML. A estrutura padrão tem `client_id` na raiz e **seções nomeadas por módulo**, cada uma mapeada para seu próprio frozen dataclass:

```python
# domain/config.py
from dataclasses import dataclass


@dataclass(frozen=True)
class <Modulo>Config:
    """Configuration for the <modulo> section."""

    input_table: str
    output_table: str

    def __post_init__(self) -> None:
        """Validate all required fields."""
        if not self.input_table:
            raise ValueError("<modulo>.input_table cannot be empty")
        if not self.output_table:
            raise ValueError("<modulo>.output_table cannot be empty")


@dataclass(frozen=True)
class <Projeto>Config:
    """Configuration for <Projeto>.

    Loaded from YAML file in S3.
    """

    client_id: str
    <modulo>: <Modulo>Config

    def __post_init__(self) -> None:
        """Validate all required fields."""
        if not self.client_id:
            raise ValueError("client_id cannot be empty")
```

### Context Object

Quando um serviço ou função precisa de repositórios, use um Context Object type-safe. **Nunca passe `dict` com chaves string.**

```python
# domain/<nome>_context.py
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain.repositories import <Nome>Repository


@dataclass(frozen=True)
class <Nome>Context:
    """Type-safe context carrying repository dependencies."""

    <nome>_repo: "<Nome>Repository"
```

### Repositories — Interfaces Abstratas

Defina aqui somente ABCs com `@abstractmethod`. Repositories **podem importar `pyspark.sql.DataFrame`** — é a interface natural entre camadas neste time.

```python
# domain/repositories/<nome>_repository.py
from abc import ABC, abstractmethod

from pyspark.sql import DataFrame


class <Nome>Repository(ABC):
    """Repository interface for <entidade>."""

    @abstractmethod
    def get_current_<entidade>(self, client_id: str) -> DataFrame:
        """Get current <entidade> records for a client.

        Args:
            client_id: The client identifier.

        Returns:
            Spark DataFrame with current records.
        """
        pass

    @abstractmethod
    def get_previous_<entidade>(self, client_id: str) -> DataFrame:
        """Get previous <entidade> records for a client.

        Args:
            client_id: The client identifier.

        Returns:
            Spark DataFrame with previous records.
        """
        pass

    @abstractmethod
    def save_<entidade>(self, df: DataFrame, client_id: str) -> None:
        """Persist <entidade> records.

        Args:
            df: DataFrame with records to persist.
            client_id: The client identifier.
        """
        pass
```

Exporte todas as interfaces no `domain/repositories/__init__.py`:

```python
from domain.repositories.<nome>_repository import <Nome>Repository

__all__ = ["<Nome>Repository"]
```

---

## Camada Application

Contém apenas orquestração. **Sem lógica de negócio.**

```python
# application/<nome>_application_service.py
"""Application Service for <Nome>.

Application layer: Orchestrates use cases without business logic.
"""

import logging

from domain.entities import <ResultEntity>
from domain.model_<nome> import <Aggregate>
from domain.repositories import <Nome>Repository

logger = logging.getLogger(__name__)


class <Nome>ApplicationService:
    """Application service for orchestrating <nome> pipeline.

    Responsibilities:
    - Coordinate workflow between repositories and domain
    - Handle transaction boundaries
    - No business logic (delegates to domain)
    """

    def __init__(
        self,
        <nome>_repo: <Nome>Repository,
        client_id: str,
    ) -> None:
        self.<nome>_repo = <nome>_repo
        self.client_id = client_id

    def execute(self, execution_id: str) -> <ResultEntity>:
        """Execute the main use case.

        Args:
            execution_id: Unique identifier for this execution.

        Returns:
            <ResultEntity> with execution outcome.
        """
        logger.info(f"Starting execution: {execution_id} for client: {self.client_id}")

        aggregate = <Aggregate>(
            name=f"<nome>-{execution_id}",
            client_id=self.client_id,
        )

        current_df = self.<nome>_repo.get_current_<entidade>(self.client_id)
        previous_df = self.<nome>_repo.get_previous_<entidade>(self.client_id)

        valid_df = aggregate.<metodo_filtro>(current_df)
        result_df = aggregate.<metodo_principal>(valid_df, previous_df)

        records_processed = result_df.count()

        if records_processed > 0:
            self.<nome>_repo.save_<entidade>(result_df, self.client_id)

        logger.info(f"Execution {execution_id} completed. Records processed: {records_processed}")

        return <ResultEntity>(
            execution_id=execution_id,
            client_id=self.client_id,
            records_processed=records_processed,
            success=True,
        )
```

---

## Camada Infrastructure

Implementa as interfaces do domain usando Spark, S3, etc.

### Repositórios Spark

```python
# infrastructure/spark_repositories.py
from pyspark.sql import DataFrame, SparkSession

from domain.repositories import <Nome>Repository


class Spark<Nome>Repository(<Nome>Repository):
    """Spark implementation of <Nome>Repository."""

    def __init__(self, spark: SparkSession, input_table: str, output_table: str) -> None:
        self.spark = spark
        self.input_table = input_table
        self.output_table = output_table

    def get_current_<entidade>(self, client_id: str) -> DataFrame:
        """Get the latest records for a client."""
        return self.spark.sql(f"""
            SELECT *
            FROM {self.input_table}
            WHERE client_id = '{client_id}'
        """)

    def get_previous_<entidade>(self, client_id: str) -> DataFrame:
        """Get the previous records for a client."""
        return self.spark.sql(f"""
            SELECT *
            FROM {self.output_table}
            WHERE client_id = '{client_id}'
        """)

    def save_<entidade>(self, df: DataFrame, client_id: str) -> None:
        """Persist records to the output table."""
        df.write.mode("append").saveAsTable(self.output_table)
```

### Config Loader

```python
# infrastructure/config_loader.py
"""Loads YAML configuration from S3 for <projeto>."""

import yaml

from domain.config import <Modulo>Config, <Projeto>Config


class ConfigLoader:
    """Loads YAML configuration from S3."""

    def load_from_s3(self, s3_path: str) -> <Projeto>Config:
        """Load and parse config from S3.

        Args:
            s3_path: S3 URI pointing to the YAML config file (e.g., s3://bucket/path/config.yml).

        Returns:
            Parsed and validated <Projeto>Config instance.
        """
        import boto3

        bucket, key = self._parse_s3_path(s3_path)
        s3 = boto3.client("s3")
        response = s3.get_object(Bucket=bucket, Key=key)
        raw = yaml.safe_load(response["Body"].read().decode("utf-8"))
        return self._parse(raw)

    def load_from_file(self, file_path: str) -> <Projeto>Config:
        """Load and parse config from a local file (useful for testing).

        Args:
            file_path: Local filesystem path to the YAML config file.

        Returns:
            Parsed and validated <Projeto>Config instance.
        """
        with open(file_path) as f:
            raw = yaml.safe_load(f)
        return self._parse(raw)

    def _parse(self, raw: dict) -> <Projeto>Config:  # type: ignore[type-arg]
        <modulo>_raw = raw["<modulo>"]
        return <Projeto>Config(
            client_id=str(raw["client_id"]),
            <modulo>=<Modulo>Config(
                input_table=<modulo>_raw["input_table"],
                output_table=<modulo>_raw["output_table"],
            ),
        )

    @staticmethod
    def _parse_s3_path(s3_path: str) -> tuple[str, str]:
        """Parse an S3 URI into (bucket, key).

        Args:
            s3_path: S3 URI in the format s3://bucket/key.

        Returns:
            Tuple of (bucket, key).
        """
        without_scheme = s3_path.replace("s3://", "")
        bucket, _, key = without_scheme.partition("/")
        return bucket, key
```

### SparkSession Manager

```python
# infrastructure/spark_session.py
"""SparkSession management for <projeto>."""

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
                SparkSession.builder.appName("<projeto>")
                .config("spark.sql.catalog.spark_catalog.default-database", f"{self.catalog}.{self.schema}")
                .getOrCreate()
            )
```

---

## Testes

### Estrutura

Os testes espelham a estrutura do projeto:

```
tests/
├── __init__.py
├── unit/
│   ├── __init__.py
│   ├── conftest.py                        ← Fixtures: spark session + mock_context
│   ├── domain/
│   │   ├── __init__.py
│   │   ├── test_config.py
│   │   ├── test_entities.py
│   │   ├── test_<nome>_context.py
│   │   └── test_<aggregate>.py
│   ├── application/
│   │   ├── __init__.py
│   │   └── test_<nome>_application_service.py
│   └── infrastructure/
│       ├── __init__.py
│       ├── test_config_loader.py
│       ├── test_spark_repositories.py
│       └── test_spark_session.py
└── integration/
    └── __init__.py
```

### `conftest.py` — Fixtures Padrão

```python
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
def mock_context() -> "<Nome>Context":  # noqa: F821
    """Create a mock <Nome>Context with mocked repositories."""
    from domain.<nome>_context import <Nome>Context

    return <Nome>Context(
        <nome>_repo=MagicMock(),
    )
```

> **Atenção:** Os mocks de `sys.modules` e as variáveis `PYSPARK_PYTHON`/`PYSPARK_DRIVER_PYTHON` **devem** ficar antes dos imports de PySpark. Use `# noqa: E402` nos imports que ficam depois.

### Template: `test_config.py`

```python
"""Unit tests for <Projeto>Config.

Tests: domain/config.py
"""

import pytest

from domain.config import <Modulo>Config, <Projeto>Config


def _make_<modulo>_config(
    input_table: str = "catalog.schema.input",
    output_table: str = "catalog.schema.output",
) -> <Modulo>Config:
    return <Modulo>Config(input_table=input_table, output_table=output_table)


class Test<Modulo>Config:
    """Tests for <Modulo>Config value object."""

    def test_valid_config_is_created(self) -> None:
        """Test that a valid config is created."""
        cfg = _make_<modulo>_config()
        assert cfg.input_table == "catalog.schema.input"
        assert cfg.output_table == "catalog.schema.output"

    def test_empty_input_table_raises(self) -> None:
        """Test that empty input_table raises ValueError."""
        with pytest.raises(ValueError, match="<modulo>.input_table cannot be empty"):
            _make_<modulo>_config(input_table="")

    def test_empty_output_table_raises(self) -> None:
        """Test that empty output_table raises ValueError."""
        with pytest.raises(ValueError, match="<modulo>.output_table cannot be empty"):
            _make_<modulo>_config(output_table="")

    def test_config_is_immutable(self) -> None:
        """Test that config is frozen."""
        cfg = _make_<modulo>_config()
        with pytest.raises(Exception):
            cfg.input_table = "other"  # type: ignore[misc]


class Test<Projeto>Config:
    """Tests for <Projeto>Config."""

    def test_valid_config_is_created(self) -> None:
        """Test that a valid config is created successfully."""
        config = <Projeto>Config(
            client_id="1",
            <modulo>=_make_<modulo>_config(),
        )
        assert config.client_id == "1"
        assert config.<modulo>.input_table == "catalog.schema.input"

    def test_empty_client_id_raises(self) -> None:
        """Test that empty client_id raises ValueError."""
        with pytest.raises(ValueError, match="client_id cannot be empty"):
            <Projeto>Config(client_id="", <modulo>=_make_<modulo>_config())

    def test_config_is_immutable(self) -> None:
        """Test that config is frozen (immutable)."""
        config = <Projeto>Config(client_id="1", <modulo>=_make_<modulo>_config())
        with pytest.raises(Exception):
            config.client_id = "2"  # type: ignore[misc]
```

### Template: `test_entities.py`

```python
"""Unit tests for domain entities.

Tests: domain/entities.py
"""

import pytest

from domain.entities import <FilterValueObject>, <ResultEntity>


class Test<ResultEntity>:
    """Tests for <ResultEntity> entity."""

    def test_has_records_returns_true_when_processed(self) -> None:
        """Test has_records is True when records_processed > 0."""
        result = <ResultEntity>(execution_id="exec-1", client_id="1", records_processed=10, success=True)
        assert result.has_records is True

    def test_has_records_returns_false_when_empty(self) -> None:
        """Test has_records is False when records_processed == 0."""
        result = <ResultEntity>(execution_id="exec-1", client_id="1", records_processed=0, success=True)
        assert result.has_records is False


class Test<FilterValueObject>:
    """Tests for <FilterValueObject> value object."""

    def test_filter_without_optional_field(self) -> None:
        """Test creating filter without optional field."""
        f = <FilterValueObject>(client_id="1")
        assert f.client_id == "1"
        assert f.model_version is None

    def test_filter_is_immutable(self) -> None:
        """Test that value object is frozen."""
        f = <FilterValueObject>(client_id="1")
        with pytest.raises(Exception):
            f.client_id = "2"  # type: ignore[misc]
```

### Template: `test_<nome>_context.py`

```python
"""Unit tests for <Nome>Context.

Tests: domain/<nome>_context.py
"""

import pytest
from unittest.mock import MagicMock

from domain.<nome>_context import <Nome>Context


class Test<Nome>Context:
    """Tests for <Nome>Context."""

    def test_context_is_created_with_repo(self) -> None:
        """Test that context is created with a repository."""
        repo = MagicMock()
        ctx = <Nome>Context(<nome>_repo=repo)
        assert ctx.<nome>_repo is repo

    def test_context_is_immutable(self) -> None:
        """Test that context is a frozen value object."""
        ctx = <Nome>Context(<nome>_repo=MagicMock())
        with pytest.raises(Exception):
            ctx.<nome>_repo = MagicMock()  # type: ignore[misc]
```

### Template: `test_<aggregate>.py`

```python
"""Unit tests for <Aggregate> aggregate root.

Tests: domain/<aggregate>.py
"""

import pytest
from pyspark.sql import SparkSession
from pyspark.sql.types import DoubleType, StringType, StructField, StructType

from domain.<aggregate> import <Aggregate>

SCHEMA = StructType(
    [
        StructField("client_id", StringType(), nullable=False),
        StructField("model_version", StringType(), nullable=False),
        StructField("score", DoubleType(), nullable=True),
    ]
)


class Test<Aggregate>Creation:
    """Tests for aggregate creation and invariants."""

    def test_valid_aggregate_is_created(self) -> None:
        """Test that a valid aggregate is created."""
        agg = <Aggregate>(name="test", client_id="1")
        assert agg.name == "test"
        assert agg.client_id == "1"
        assert agg.enabled is True

    def test_empty_name_raises(self) -> None:
        """Test that empty name raises ValueError."""
        with pytest.raises(ValueError, match="name cannot be empty"):
            <Aggregate>(name="", client_id="1")

    def test_empty_client_id_raises(self) -> None:
        """Test that empty client_id raises ValueError."""
        with pytest.raises(ValueError, match="client_id cannot be empty"):
            <Aggregate>(name="test", client_id="")

    def test_whitespace_name_raises(self) -> None:
        """Test that whitespace-only name raises ValueError."""
        with pytest.raises(ValueError, match="name cannot be empty"):
            <Aggregate>(name="   ", client_id="1")


class Test<MetodoPrincipal>:
    """Tests for <metodo_principal> method."""

    def test_valid_records_are_retained(self, spark: SparkSession) -> None:
        """Test that valid records for the correct client are retained."""
        agg = <Aggregate>(name="test", client_id="1")
        data = [("1", "v1", 0.9), ("2", "v1", 0.8)]
        df = spark.createDataFrame(data, SCHEMA)

        result = agg.<metodo_filtro>(df)

        assert result.count() == 1

    def test_disabled_aggregate_returns_empty(self, spark: SparkSession) -> None:
        """Test that disabled aggregate returns empty DataFrame preserving schema."""
        agg = <Aggregate>(name="test", client_id="1", enabled=False)
        df = spark.createDataFrame([("1", "v1", 0.9)], SCHEMA)

        result = agg.<metodo_filtro>(df)

        assert result.count() == 0
        assert result.schema == df.schema

    def test_missing_column_returns_empty(self, spark: SparkSession) -> None:
        """Test graceful handling when a required column is absent."""
        agg = <Aggregate>(name="test", client_id="1")
        partial_schema = StructType([StructField("client_id", StringType(), nullable=False)])
        df = spark.createDataFrame([("1",)], partial_schema)

        result = agg.<metodo_filtro>(df)

        assert result.count() == 0
        assert result.schema == df.schema
```

### Template: `test_<nome>_application_service.py`

```python
"""Unit tests for <Nome>ApplicationService.

Tests: application/<nome>_application_service.py
"""

from unittest.mock import MagicMock

from application.<nome>_application_service import <Nome>ApplicationService
from domain.entities import <ResultEntity>


class Test<Nome>ApplicationService:
    """Tests for <Nome>ApplicationService."""

    def _make_service(self) -> tuple[<Nome>ApplicationService, MagicMock]:
        repo = MagicMock()
        service = <Nome>ApplicationService(<nome>_repo=repo, client_id="1")
        return service, repo

    def test_execute_returns_result_entity(self, spark) -> None:
        """Test that execute returns a valid <ResultEntity>."""
        service, repo = self._make_service()
        repo.get_current_<entidade>.return_value = spark.createDataFrame(
            [("1", "v1", 0.9)],
            "client_id STRING, model_version STRING, score DOUBLE",
        )
        repo.get_previous_<entidade>.return_value = spark.createDataFrame(
            [],
            "client_id STRING, model_version STRING, score DOUBLE",
        )

        result = service.execute("exec-001")

        assert isinstance(result, <ResultEntity>)
        assert result.execution_id == "exec-001"
        assert result.client_id == "1"
        assert result.success is True

    def test_execute_persists_when_records_exist(self, spark) -> None:
        """Test that save is called when there are new records."""
        service, repo = self._make_service()
        repo.get_current_<entidade>.return_value = spark.createDataFrame(
            [("1", "v1", 0.9)],
            "client_id STRING, model_version STRING, score DOUBLE",
        )
        repo.get_previous_<entidade>.return_value = spark.createDataFrame(
            [],
            "client_id STRING, model_version STRING, score DOUBLE",
        )

        service.execute("exec-002")

        repo.save_<entidade>.assert_called_once()

    def test_execute_does_not_persist_when_no_records(self, spark) -> None:
        """Test that save is NOT called when there are no new records."""
        service, repo = self._make_service()
        data = [("1", "v1", 0.9)]
        schema = "client_id STRING, model_version STRING, score DOUBLE"
        repo.get_current_<entidade>.return_value = spark.createDataFrame(data, schema)
        repo.get_previous_<entidade>.return_value = spark.createDataFrame(data, schema)

        result = service.execute("exec-003")

        repo.save_<entidade>.assert_not_called()
        assert result.records_processed == 0
```

### Template: `test_config_loader.py`

```python
"""Unit tests for ConfigLoader.

Tests: infrastructure/config_loader.py
"""

import tempfile

import pytest
import yaml

from infrastructure.config_loader import ConfigLoader


class TestConfigLoader:
    """Tests for ConfigLoader."""

    def test_load_from_file_returns_valid_config(self) -> None:
        """Test loading a valid YAML file returns a correct config."""
        raw = {
            "client_id": "1",
            "<modulo>": {
                "input_table": "catalog.schema.input",
                "output_table": "catalog.schema.output",
            },
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            yaml.dump(raw, f)
            tmp_path = f.name

        config = ConfigLoader().load_from_file(tmp_path)

        assert config.client_id == "1"
        assert config.<modulo>.input_table == "catalog.schema.input"
        assert config.<modulo>.output_table == "catalog.schema.output"

    def test_parse_s3_path(self) -> None:
        """Test S3 path parsing into bucket and key."""
        bucket, key = ConfigLoader._parse_s3_path("s3://my-bucket/path/to/config.yml")
        assert bucket == "my-bucket"
        assert key == "path/to/config.yml"

    def test_missing_required_field_raises(self) -> None:
        """Test that a config missing required fields raises an error."""
        raw = {
            "client_id": "",
            "<modulo>": {
                "input_table": "catalog.schema.input",
                "output_table": "catalog.schema.output",
            },
        }
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yml", delete=False) as f:
            yaml.dump(raw, f)
            tmp_path = f.name

        with pytest.raises(ValueError, match="client_id cannot be empty"):
            ConfigLoader().load_from_file(tmp_path)
```

### Template: `test_spark_repositories.py`

```python
"""Unit tests for Spark<Nome>Repository.

Tests: infrastructure/spark_repositories.py
"""

from unittest.mock import MagicMock

from pyspark.sql import SparkSession
from pyspark.sql.types import DoubleType, StringType, StructField, StructType

from infrastructure.spark_repositories import Spark<Nome>Repository

SCHEMA = StructType(
    [
        StructField("client_id", StringType(), nullable=False),
        StructField("model_version", StringType(), nullable=False),
        StructField("score", DoubleType(), nullable=True),
    ]
)


class TestSpark<Nome>Repository:
    """Tests for Spark<Nome>Repository."""

    def test_get_current_records_calls_sql(self, spark: SparkSession) -> None:
        """Test that get_current reads from the input table."""
        spark.createDataFrame([("1", "v1", 0.9)], SCHEMA).createOrReplaceTempView("test_input")
        repo = Spark<Nome>Repository(spark=spark, input_table="test_input", output_table="test_output")

        result = repo.get_current_<entidade>("1")

        assert result.count() == 1

    def test_get_previous_records_calls_sql(self, spark: SparkSession) -> None:
        """Test that get_previous reads from the output table."""
        spark.createDataFrame([("1", "v1", 0.8)], SCHEMA).createOrReplaceTempView("test_output_prev")
        repo = Spark<Nome>Repository(spark=spark, input_table="unused", output_table="test_output_prev")

        result = repo.get_previous_<entidade>("1")

        assert result.count() == 1

    def test_save_calls_write(self, spark: SparkSession) -> None:
        """Test that save triggers a DataFrame write."""
        mock_df = MagicMock()
        mock_df.write.mode.return_value.saveAsTable = MagicMock()

        repo = Spark<Nome>Repository(spark=spark, input_table="t_in", output_table="t_out")
        repo.save_<entidade>(mock_df, "1")

        mock_df.write.mode.assert_called_once_with("append")
        mock_df.write.mode.return_value.saveAsTable.assert_called_once_with("t_out")
```

> **Importante:** Não use `patch.object(df, "write", mock)` — `DataFrame.write` é uma property read-only em PySpark. Sempre mock o DataFrame inteiro com `MagicMock()`.

### Template: `test_spark_session.py`

```python
"""Unit tests for SparkSessionManager.

Tests: infrastructure/spark_session.py
"""

from unittest.mock import MagicMock, patch

from infrastructure.spark_session import SparkSessionManager


class TestSparkSessionManager:
    """Tests for SparkSessionManager."""

    def test_falls_back_to_local_spark_when_databricks_unavailable(self) -> None:
        """Test that a local SparkSession is returned when Databricks is not available."""
        with patch.dict("sys.modules", {"databricks": None, "databricks.connect": None}):
            session = SparkSessionManager(catalog="cat", schema="sch").get_spark()
            assert session is not None
            assert session.sparkContext is not None

    def test_uses_databricks_session_when_available(self) -> None:
        """Test that DatabricksSession is used when the module is importable."""
        mock_session = MagicMock()
        mock_databricks = MagicMock()
        mock_databricks.connect.DatabricksSession.builder.getOrCreate.return_value = mock_session

        with patch.dict(
            "sys.modules",
            {"databricks": mock_databricks, "databricks.connect": mock_databricks.connect},
        ):
            with patch(
                "infrastructure.spark_session.DatabricksSession",
                mock_databricks.connect.DatabricksSession,
                create=True,
            ):
                result = SparkSessionManager(catalog="cat", schema="sch").get_spark()
                assert result is not None
```

**Cobertura esperada em cada arquivo:** caminho feliz, caminho de falha e tratamento de dados ausentes/opcionais.

---

## Convenções de Código

### Formatação e Linting

- **black**: `line-length = 120`, `target-version = py312`
- **ruff**: `line-length = 120`, regras `E`, `F`, `I` (imports ordenados)
- **mypy**: `python_version = 3.12`, `strict_optional = True`, `check_untyped_defs = True`

### Type Hints

- **Sempre** anote tipos em funções e métodos.
- Use `list[str]` e `dict[str, Any]` (PEP 585, Python 3.12), **não** `List[str]` ou `Dict`.
- Use `X | None` para valores opcionais (não `Optional[X]`).
- Use `TYPE_CHECKING` para imports que causariam circular dependency.

```python
# ✅ Correto
def process(self, df: DataFrame, context: "ExecutionContext") -> DataFrame:

# ❌ Errado
def process(self, df, context):
```

### Dataclasses

- Use `@dataclass` para Entities.
- Use `@dataclass(frozen=True)` para Value Objects imutáveis (Config, Context).
- Valide invariantes em `__post_init__`.

### Docstrings

- Toda função pública deve ter docstring com `Args:` e `Returns:`.
- Módulos devem ter docstring de uma linha descrevendo seu propósito.

### Imports

Ordem padrão (enforçada pelo ruff):
1. Standard library
2. Third-party (`pyspark`, `boto3`, etc.)
3. Internal (`domain`, `application`, `infrastructure`)

Use `TYPE_CHECKING` para imports de type hints que causariam circular imports:

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain.<nome>_context import <Nome>Context
```

---

## Padrões de Spark

### Retorno de DataFrame Vazio

Sempre preserve o schema do DataFrame de entrada:

```python
# ✅ Correto
return input_df.sparkSession.createDataFrame([], input_df.schema)

# ❌ Errado
return spark.createDataFrame([])
```

### Queries SQL vs API DataFrame

- Prefira **SQL strings** para lógica complexa com JOINs (mais legível e auditável).
- Use a **API DataFrame** para transformações simples e filtros.

### Verificação Defensiva de Colunas

Verifique a existência de colunas obrigatórias antes de operar:

```python
required_columns = {"client_id", "model_version", "score"}
missing = required_columns - set(df.columns)
if missing:
    return df.sparkSession.createDataFrame([], df.schema)
```

### Mock de DataFrame.write em Testes

`DataFrame.write` é uma property **read-only** em PySpark — não é possível fazer `patch.object(df, "write", mock)`. Sempre mocke o DataFrame inteiro:

```python
# ✅ Correto
mock_df = MagicMock()
mock_df.write.mode.return_value.saveAsTable = MagicMock()

# ❌ Errado (levanta AttributeError)
patch.object(real_df, "write", mock)
```

---

## `main.py` Padrão

O `main.py` segue sempre o mesmo padrão: uma função `run()` que recebe os parâmetros já resolvidos (SparkSession, config path, execution IDs) e o bloco `__main__` que parseia os argumentos CLI e chama `run()`.

```python
"""Main entry point for <projeto>."""

import argparse
import logging
import uuid

from pyspark.sql import SparkSession

from application.<nome>_application_service import <Nome>ApplicationService
from infrastructure.config_loader import ConfigLoader
from infrastructure.spark_repositories import Spark<Nome>Repository
from infrastructure.spark_session import SparkSessionManager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

logging.getLogger("py4j").setLevel(logging.WARNING)
logging.getLogger("py4j.java_gateway").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)


def run(
    spark: SparkSession,
    config_s3_path: str,
    pipeline_execution_id: str,
    execution_id: str,
) -> None:
    """Run the <projeto> pipeline.

    Args:
        spark: Active SparkSession.
        config_s3_path: S3 path to YAML configuration file.
        pipeline_execution_id: Unique identifier for the pipeline execution being processed.
        execution_id: Unique identifier for this run (for logging and tracking).
    """
    logger.info("=" * 80)
    logger.info("Starting <projeto>")
    logger.info("=" * 80)
    logger.info(f"Config S3 path         : {config_s3_path}")
    logger.info(f"Pipeline Execution ID  : {pipeline_execution_id}")
    logger.info(f"Execution UUID         : {execution_id}")

    try:
        config = ConfigLoader().load_from_s3(config_s3_path)

        logger.info(f"Client ID      : {config.client_id}")
        logger.info(f"Input table    : {config.<modulo>.input_table}")
        logger.info(f"Output table   : {config.<modulo>.output_table}")

        repo = Spark<Nome>Repository(
            spark=spark,
            input_table=config.<modulo>.input_table,
            output_table=config.<modulo>.output_table,
        )

        service = <Nome>ApplicationService(
            <nome>_repo=repo,
            client_id=config.client_id,
        )

        result = service.execute(execution_id=execution_id)

        logger.info(f"Pipeline finished. Success={result.success}, Records={result.records_processed}")

    except Exception as e:
        logger.error("=" * 80)
        logger.error(f"<projeto> failed: {e}")
        logger.error("=" * 80)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="<Descrição do projeto>")
    parser.add_argument("--database_catalog", type=str, required=True)
    parser.add_argument("--database_schema", type=str, required=True)
    parser.add_argument("--config_s3_path", type=str, required=True)
    parser.add_argument("--pipeline_execution_id", type=str, required=True)
    parser.add_argument("--uuid", type=str, default=str(uuid.uuid4()))
    args = parser.parse_args()

    logger.info("Starting <projeto> with parameters:")
    logger.info(f"Database Catalog       : {args.database_catalog}")
    logger.info(f"Database Schema        : {args.database_schema}")
    logger.info(f"Config S3 Path         : {args.config_s3_path}")
    logger.info(f"Pipeline Execution ID  : {args.pipeline_execution_id}")
    logger.info(f"Execution UUID         : {args.uuid}")

    spark = SparkSessionManager(catalog=args.database_catalog, schema=args.database_schema).get_spark()

    run(
        spark=spark,
        config_s3_path=args.config_s3_path,
        pipeline_execution_id=args.pipeline_execution_id,
        execution_id=args.uuid,
    )
```

### Convenções do `main.py`

- **`run()`** recebe `SparkSession` já inicializada — facilita testes e reuso em notebooks Databricks
- **`__main__`** é responsável apenas por parsear args, iniciar Spark e delegar para `run()`
- **Parâmetros padrão:** `--database_catalog`, `--database_schema`, `--config_s3_path`, `--pipeline_execution_id`, `--uuid`
- **`--uuid`** tem `uuid.uuid4()` como default — cada execução é rastreável sem intervenção manual
- **`SparkSessionManager(catalog, schema)`** recebe catalog e schema para configurar o contexto Databricks
- **Logs py4j/urllib3** reduzidos a `WARNING` para não poluir o output do pipeline
- **`try/except`** em `run()` loga o erro formatado antes de re-raise — facilita diagnóstico no Databricks

---

## Configuração YAML

A configuração é carregada do S3 via `ConfigLoader` e mapeada para frozen dataclasses do domain. A estrutura padrão tem `client_id` na raiz e **seções nomeadas por módulo**, cada uma mapeada para seu próprio frozen dataclass:

```yaml
client_id: "1"

# Seção específica do módulo — mapeada para um frozen dataclass próprio
<modulo>:
  input_table: "catalog.schema.input"
  output_table: "catalog.schema.output"
  <parametro_adicional>: "valor"
```

### Exemplo deste projeto (`increments`)

```yaml
client_id: "1"

increments:
  input_table: "catalog.schema.model_predictions_current"
  output_table: "catalog.schema.model_predictions_increments"
```

---

## Makefile Padrão

O `Makefile` é padronizado para todos os projetos. Ajuste apenas o nome do projeto na mensagem do `help` e o `PYTHON := python3.X` conforme a versão do ambiente.

### Targets disponíveis

| Target | Descrição |
|---|---|
| `make install` | Cria venv e instala todas as dependências |
| `make test` | Executa todos os testes |
| `make test-verbose` | Testes com output detalhado (-vv -s) |
| `make test-fast` | Testes em paralelo com pytest-xdist |
| `make test-specific TEST=path` | Teste específico |
| `make coverage` | Testes com relatório HTML de cobertura |
| `make coverage-report` | Relatório de cobertura no terminal |
| `make format` | Verifica formatação com black |
| `make lint` | Verifica código com ruff |
| `make mypy` | Verificação de tipos com mypy |
| `make audit` | Auditoria de dependências (poetry + pip-audit) |
| `make bandit` | Vulnerabilidades de segurança com bandit |
| `make semgrep` | Análise estática SAST com semgrep |
| `make secrets` | Verificação de segredos com gitleaks |
| `make check` | Executa lint + format + bandit + semgrep + secrets + mypy + test + audit |
| `make clean` | Remove caches, pyc, relatórios de cobertura |

### Conteúdo do `Makefile`

```makefile
.PHONY: help venv install clean \
        test test-verbose test-fast test-specific coverage coverage-report watch \
        format lint mypy audit bandit semgrep \
        gitleaks-install secrets check

# =========================
# Variáveis
# =========================
PYTHON := python3.12
PYTEST := pytest
TESTS_DIR := tests
HTMLCOV_DIR := htmlcov
BROWSER := xdg-open

VENV ?= .venv
BIN := $(VENV)/bin
PIP := $(BIN)/pip
POETRY := $(BIN)/poetry
PIP_AUDIT := $(BIN)/pip-audit
RUFF := $(BIN)/ruff
BLACK := $(BIN)/black
MYPY := $(BIN)/mypy
BANDIT := $(BIN)/bandit
SEMGREP := $(BIN)/semgrep

POETRY_VERSION ?= 2.1.3

# Gitleaks
GITLEAKS := $(BIN)/gitleaks
GITLEAKS_VERSION ?= 8.18.4
GITLEAKS_REPO_CONFIG ?= .github/gitleaks/gitleaks.toml

# =========================
# Cores
# =========================
GREEN := \033[0;32m
YELLOW := \033[1;33m
RED := \033[0;31m
NC := \033[0m # No Color

# =========================
# Help
# =========================
help: ## Mostrar esta mensagem de ajuda
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo "$(GREEN)  <Nome do Projeto> - Makefile$(NC)"
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo ""
@echo "Comandos disponíveis:"
@echo ""
@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-15s$(NC) %s\n", $$1, $$2}'
@echo ""

# =========================
# Ambiente / deps
# =========================
venv: ## Criar virtualenv
$(PYTHON) -m venv $(VENV)
$(PIP) install --upgrade pip

install: venv ## Instalar dependências de dev + ferramentas (poetry/pip-audit/gitleaks)
@echo "$(GREEN)Instalando dependências...$(NC)"
$(PIP) install -e ".[dev]"
$(PIP) install "poetry==$(POETRY_VERSION)" poetry-plugin-export pip-audit
@$(MAKE) gitleaks-install
@echo "$(GREEN)✅ Dependências instaladas!$(NC)"

clean: ## Limpar arquivos temporários e cache
@echo "$(GREEN)Limpando arquivos temporários e cache...$(NC)"
@echo "  - Removendo __pycache__..."
@find . -path ./$(VENV) -prune -o -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
@echo "  - Removendo .egg-info..."
@find . -path ./$(VENV) -prune -o -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
@echo "  - Removendo .pytest_cache..."
@find . -path ./$(VENV) -prune -o -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
@echo "  - Removendo arquivos .pyc e .pyo..."
@find . -path ./$(VENV) -prune -o -type f -name "*.pyc" -delete 2>/dev/null || true
@find . -path ./$(VENV) -prune -o -type f -name "*.pyo" -delete 2>/dev/null || true
@echo "  - Removendo relatórios de coverage..."
@rm -rf $(HTMLCOV_DIR) .coverage .coverage.* 2>/dev/null || true
@echo "  - Removendo caches de ferramentas..."
@rm -rf .mypy_cache .ruff_cache .pytest_cache 2>/dev/null || true
@echo "  - Removendo diretórios temporários..."
@rm -rf /tmp/spark-warehouse 2>/dev/null || true
@rm -rf .DS_Store **/.DS_Store 2>/dev/null || true
@echo "$(GREEN)✅ Limpeza concluída!$(NC)"

# =========================
# Testes
# =========================
test:
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo "$(GREEN)  Executando Testes$(NC)"
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo ""
@$(PYTEST) $(TESTS_DIR)/ -v || rc=$$?; \
if [ "$$rc" = "5" ]; then \
echo "$(YELLOW)⚠️  Nenhum teste encontrado (pytest exit code 5). Ignorando por enquanto.$(NC)"; \
exit 0; \
elif [ -n "$$rc" ] && [ "$$rc" != "0" ]; then \
exit $$rc; \
fi
@echo ""
@echo "$(GREEN)✅ Testes concluídos!$(NC)"

test-verbose: ## Rodar testes com output detalhado
@echo "$(GREEN)Executando testes em modo verbose...$(NC)"
$(PYTEST) $(TESTS_DIR)/ -vv -s

test-fast: ## Rodar testes em paralelo (mais rápido)
@echo "$(GREEN)Executando testes em paralelo...$(NC)"
@if $(PYTHON) -c "import xdist" 2>/dev/null; then \
$(PYTEST) $(TESTS_DIR)/ -n auto -v; \
else \
echo "$(YELLOW)⚠️  pytest-xdist não instalado. Instalando...$(NC)"; \
pip install pytest-xdist; \
$(PYTEST) $(TESTS_DIR)/ -n auto -v; \
fi

test-specific: ## Rodar teste específico (use TEST=caminho/do/teste)
@if [ -z "$(TEST)" ]; then \
echo "$(RED)❌ Erro: especifique o teste com TEST=caminho$(NC)"; \
echo "Exemplo: make test-specific TEST=tests/test_entities.py"; \
exit 1; \
fi
@echo "$(GREEN)Executando: $(TEST)$(NC)"
$(PYTEST) $(TEST) -v

coverage: test ## Rodar testes com cobertura e abrir relatório HTML
@echo ""
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo "$(GREEN)  Gerando Relatório de Cobertura$(NC)"
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo ""
$(PYTEST) $(TESTS_DIR)/ \
--cov=. \
--cov-report=html \
--cov-report=term-missing \
--cov-config=pyproject.toml \
-q
@echo ""
@echo "$(GREEN)✅ Relatório gerado em: $(HTMLCOV_DIR)/index.html$(NC)"
@echo "$(YELLOW)🌐 Abrindo no navegador...$(NC)"
@sleep 1
@if command -v $(BROWSER) >/dev/null 2>&1; then \
$(BROWSER) $(HTMLCOV_DIR)/index.html 2>/dev/null & \
elif command -v open >/dev/null 2>&1; then \
open $(HTMLCOV_DIR)/index.html; \
else \
echo "$(YELLOW)⚠️  Navegador não encontrado. Abra manualmente: $(HTMLCOV_DIR)/index.html$(NC)"; \
fi

coverage-report: ## Mostrar relatório de cobertura no terminal
@if [ -d "$(HTMLCOV_DIR)" ]; then \
$(PYTEST) $(TESTS_DIR)/ --cov=. --cov-report=term-missing --cov-config=pyproject.toml -q; \
else \
echo "$(RED)❌ Relatório não encontrado. Execute 'make coverage' primeiro.$(NC)"; \
fi

watch: ## Rodar testes automaticamente ao detectar mudanças
@echo "$(GREEN)Monitorando mudanças... (Ctrl+C para parar)$(NC)"
@if command -v pytest-watch >/dev/null 2>&1; then \
ptw $(TESTS_DIR)/ -- -v; \
else \
echo "$(YELLOW)⚠️  pytest-watch não instalado. Instalando...$(NC)"; \
$(PIP) install pytest-watch; \
ptw $(TESTS_DIR)/ -- -v; \
fi

# =========================
# Qualidade
# =========================
format: ## Formatar código com black
@echo "$(GREEN)Formatando código...$(NC)"
$(BLACK) --check .
@echo "$(GREEN)✅ Black OK!$(NC)"

lint: ## Verificar código com ruff
@echo "$(GREEN)Verificando código...$(NC)"
$(RUFF) check .
@echo "$(GREEN)✅ Ruff OK!$(NC)"

mypy:
@echo "$(GREEN)Verificando código...$(NC)"
$(MYPY) --config-file pyproject.toml --explicit-package-bases
@echo "$(GREEN)✅ MyPy OK!$(NC)"

# =========================
# Segurança
# =========================
audit:
@echo "$(GREEN)Verificando código...$(NC)"
$(POETRY) lock
$(POETRY) --version
$(POETRY) self add poetry-plugin-export
@if [ -n "$(POETRY_EXTRAS)" ]; then \
$(POETRY) export -f requirements.txt --without-hashes --extras "$(POETRY_EXTRAS)" -o /tmp/requirements-audit.txt ; \
else \
$(POETRY) export -f requirements.txt --without-hashes -o /tmp/requirements-audit.txt ; \
fi
$(PIP_AUDIT) -r /tmp/requirements-audit.txt
@echo "$(GREEN)✅ Verificação concluída!$(NC)"

bandit: ## Verificar vulnerabilidades de segurança com bandit
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo "$(GREEN)  Verificando vulnerabilidades (Bandit)$(NC)"
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo ""
@if [ ! -x "$(BANDIT)" ]; then \
echo "$(YELLOW)⚠️  Bandit não encontrado. Instalando...$(NC)"; \
$(PIP) install bandit[toml]; \
fi
@echo "$(YELLOW)🔍 Verificando MEDIUM e HIGH severity...$(NC)"
@$(BANDIT) -c pyproject.toml -r . -lll -f screen || { \
echo ""; \
echo "$(RED)❌ Vulnerabilidades encontradas!$(NC)"; \
echo "$(YELLOW)⚠️  Corrija os problemas acima antes de continuar.$(NC)"; \
exit 1; \
}
@echo ""
@echo "$(GREEN)✅ Bandit OK! Nenhuma vulnerabilidade MEDIUM/HIGH encontrada.$(NC)"

semgrep: ## Análise estática com semgrep (SAST)
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo "$(GREEN)  Análise estática (Semgrep)$(NC)"
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo ""
@if ! command -v $(SEMGREP) >/dev/null 2>&1; then \
echo "$(YELLOW)⚠️  Semgrep não encontrado. Instalando...$(NC)"; \
$(PIP) install semgrep; \
fi
@echo "$(YELLOW)🔍 Executando regras de segurança (ERROR = CRITICAL)...$(NC)"
@echo "$(YELLOW)📋 Usando exclusões do arquivo .semgrepignore$(NC)"
@$(SEMGREP) scan --config=auto --severity=ERROR --json --quiet | \
jq -e '.results | length == 0' > /dev/null || { \
echo ""; \
$(SEMGREP) scan --config=auto --severity=ERROR; \
echo ""; \
echo "$(RED)❌ Vulnerabilidades CRITICAL encontradas!$(NC)"; \
echo "$(YELLOW)⚠️  Corrija os problemas acima antes de continuar.$(NC)"; \
exit 1; \
}
@echo ""
@echo "$(GREEN)✅ Semgrep OK! Nenhuma vulnerabilidade CRITICAL encontrada.$(NC)"

gitleaks-install:
@echo "$(GREEN)Instalando Gitleaks v$(GITLEAKS_VERSION) em $(BIN)...$(NC)"
@mkdir -p $(BIN)
@curl -sSL -o /tmp/gitleaks.tar.gz https://github.com/gitleaks/gitleaks/releases/download/v$(GITLEAKS_VERSION)/gitleaks_$(GITLEAKS_VERSION)_linux_x64.tar.gz
@tar -xzf /tmp/gitleaks.tar.gz -C /tmp gitleaks
@mv /tmp/gitleaks $(GITLEAKS)
@chmod +x $(GITLEAKS)
@$(GITLEAKS) version
@echo "$(GREEN)✅ Gitleaks instalado!$(NC)"

secrets:
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo "$(GREEN)  Verificando vazamento de segredos (Gitleaks)$(NC)"
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo ""
@if [ ! -x "$(GITLEAKS)" ]; then \
echo "$(RED)❌ gitleaks não encontrado em $(GITLEAKS). Execute: make install$(NC)"; \
exit 1; \
fi
@if [ -f "$(GITLEAKS_REPO_CONFIG)" ]; then \
echo "$(YELLOW)Usando config do repo: $(GITLEAKS_REPO_CONFIG)$(NC)"; \
$(GITLEAKS) detect --source . --config "$(GITLEAKS_REPO_CONFIG)" --redact --no-git --verbose --report-format text --exit-code 1; \
else \
echo "$(YELLOW)Config do Gitleaks não encontrada localmente em $(GITLEAKS_REPO_CONFIG).$(NC)"; \
exit 1; \
fi
@echo ""
@echo "$(GREEN)✅ Gitleaks OK!$(NC)"

# =========================
# Check geral
# =========================
check: lint format bandit semgrep secrets mypy test audit ## Rodar tudo (qualidade + segurança + testes)
@echo ""
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"
@echo "$(GREEN)✅ Todas as verificações passaram!$(NC)"
@echo "$(GREEN)════════════════════════════════════════════════════════$(NC)"

.DEFAULT_GOAL := help
```

---

## CI/CD

Dois arquivos obrigatórios em todo projeto, copiados sem alteração.

### `.github/workflows/ci.yaml`

```yaml
name: Call Shared

on:
  workflow_dispatch:
  push:
    branches: [ master, staging, feat/*, fix/* ]
  pull_request:
    branches: [ master, staging ]

jobs:
  default:
    uses: bigdatabr/infra-team-ci-cd-catalog/.github/workflows/eng-team-default.yml@master
    with:
      python_version: "3.12"
    secrets:
      GITLEAKS_LICENSE: ${{ secrets.GITLEAKS_LICENSE }}
```

### `.github/gitleaks/gitleaks.toml`

```toml
title = "BigData - Default Gitleaks Config"

[extend]
useDefault = true

[report]
format = "json"

[allowlist]
description = "Ignore virtualenv, catalog and common vendor dirs"
paths = [
  '''(^|/)\.venv/''',
  '''(^|/)\.catalog/''',
  '''(^|/)\.git/''',
  '''(^|/)node_modules/''',
  '''(^|/)dist/''',
  '''(^|/)build/''',
  '''(^|/)htmlcov/'''
]
```

---

## CODEOWNERS Padrão

```
* @bigdatabr/product-eng-maintainers
```

---

## Configuração VSCode

### `.vscode/settings.json`

```json
{
    "jupyter.interactiveWindow.cellMarker.codeRegex": "^# COMMAND ----------|^# Databricks notebook source|^(#\\s*%%|#\\s*\\<codecell\\>|#\\s*In\\[\\d*?\\]|#\\s*In\\[ \\])",
    "jupyter.interactiveWindow.cellMarker.default": "# COMMAND ----------",
    "python.defaultInterpreterPath": "./venv/bin/python",
    "python.analysis.typeCheckingMode": "off",
    "python.analysis.autoImportCompletions": true,
    "python.analysis.diagnosticMode": "openFilesOnly",
    "[python]": {
        "editor.defaultFormatter": "ms-python.black-formatter",
        "editor.codeActionsOnSave": {
            "source.organizeImports": "explicit"
        },
        "editor.formatOnSave": true,
        "editor.rulers": [120],
        "editor.wordWrapColumn": 120,
        "editor.tabSize": 4
    },
    "ruff.enable": true,
    "ruff.organizeImports": true,
    "markdown.validate.enabled": false,
    "markdown.validate.fileLinks.enabled": false
}
```

### `.vscode/launch.json`

```json
{
    "version": "0.2.0",
    "configurations": [
        {
            "name": "<Nome do Projeto> - Local Test",
            "type": "debugpy",
            "request": "launch",
            "program": "${workspaceFolder}/main.py",
            "console": "integratedTerminal",
            "args": [
                "--database_catalog", "<catalog>",
                "--database_schema", "<schema>",
                "--config_s3_path", "s3://<bucket>/configs/<projeto>/config.yml",
                "--pipeline_execution_id", "local-pipeline-001",
                "--uuid", "local-debug-001"
            ],
            "env": {
                "PYTHONPATH": "${workspaceFolder}"
            },
            "cwd": "${workspaceFolder}"
        }
    ]
}
```

---

## Estrutura de Diretórios para Novos Projetos

```
<projeto>/
├── .vscode/
│   ├── settings.json                      ← Configurações do VSCode (formatter, linter, rulers)
│   └── launch.json                        ← Debug: executa main.py localmente
├── .github/
│   ├── copilot-instructions.md            ← Este arquivo (adapte para o novo projeto)
│   ├── gitleaks/
│   │   └── gitleaks.toml
│   └── workflows/
│       └── ci.yaml
├── domain/
│   ├── __init__.py
│   ├── config.py                          ← <Modulo>Config + <Projeto>Config (frozen dataclasses)
│   ├── entities.py                        ← <ResultEntity> + <FilterValueObject>
│   ├── <nome>_context.py                  ← Context object type-safe (frozen dataclass)
│   ├── <aggregate>.py                     ← Aggregate Root principal
│   └── repositories/
│       ├── __init__.py
│       └── <nome>_repository.py           ← ABC sem implementação
├── application/
│   ├── __init__.py
│   └── <nome>_application_service.py      ← Orquestração, sem lógica de negócio
├── infrastructure/
│   ├── __init__.py
│   ├── config_loader.py                   ← Carrega YAML do S3
│   ├── spark_repositories.py              ← Implementações Spark dos repositórios
│   └── spark_session.py                   ← SparkSessionManager(catalog, schema)
├── tests/
│   ├── __init__.py
│   ├── unit/
│   │   ├── __init__.py
│   │   ├── conftest.py                    ← Fixtures: spark session + mock_context
│   │   ├── domain/
│   │   │   ├── __init__.py
│   │   │   ├── test_config.py
│   │   │   ├── test_entities.py
│   │   │   ├── test_<nome>_context.py
│   │   │   └── test_<aggregate>.py
│   │   ├── application/
│   │   │   ├── __init__.py
│   │   │   └── test_<nome>_application_service.py
│   │   └── infrastructure/
│   │       ├── __init__.py
│   │       ├── test_config_loader.py
│   │       ├── test_spark_repositories.py
│   │       └── test_spark_session.py
│   └── integration/
│       └── __init__.py
├── main.py                                ← CLI entry point (argparse)
├── pyproject.toml
├── Makefile
├── config_example.yml
├── .semgrepignore                         ← Exclusões para análise semgrep
├── CHANGELOG.md
├── CODEOWNERS
└── README.md
```

---

## `README.md` Padrão

```markdown
# <nome-do-projeto>

<Descrição curta do projeto — uma linha.>

## Arquitetura

Projeto seguindo DDD Layered Architecture:

\```
domain/          ← Regras de negócio puras
application/     ← Orquestração de casos de uso
infrastructure/  ← Implementações técnicas (Spark, S3)
main.py          ← Ponto de entrada CLI
tests/           ← Testes unitários e de integração
\```

## Configuração

Copie `config_example.yml`, ajuste os valores e suba para o S3:

\```yaml
client_id: "1"
input_table: "catalog.schema.input"
output_table: "catalog.schema.output"
\```

## Executando

\```bash
# Instalação
make install

# Testes
make test

# Testes com cobertura
make coverage

# Verificação completa (lint + tipos + segurança + testes)
make check
\```

## Qualidade

\```bash
make lint        # ruff
make format      # black
make mypy        # type checking
make bandit      # segurança
make secrets     # gitleaks
make audit       # dependências
\```
```

---

## `.semgrepignore` Padrão

Arquivo na raiz do projeto para excluir diretórios que não devem ser analisados pelo semgrep:

```
# Virtualenv
.venv/

# Build artifacts
build/
dist/
htmlcov/
*.egg-info/

# Caches
.mypy_cache/
.ruff_cache/
.pytest_cache/
__pycache__/

# Tests (optional: remove if you want tests scanned)
tests/
```

---

## `pyproject.toml` Padrão

```toml
[project]
name = "<projeto>"
version = "1.0.0"
description = "<Descrição do projeto>"
requires-python = ">=3.12"

dependencies = [
    "pyspark>=3.3.0",
    "pyyaml>=6.0.0",
    "boto3>=1.26.0",
    "zstandard>=0.18.0",
    "protobuf>=6.33.0",
]

[project.optional-dependencies]
databricks = [
    "databricks-connect>=15.0.0",
]

dev = [
    "pytest>=7.0.0",
    "pytest-cov>=4.0.0",
    "black>=23.0.0",
    "ruff>=0.1.0",
    "mypy>=1.0.0",
    "types-PyYAML>=6.0.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["domain", "application", "infrastructure"]

[tool.black]
line-length = 120
target-version = ['py312']

[tool.ruff]
line-length = 120

[tool.ruff.lint]
select = ["E", "F", "I"]
ignore = []

[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]

[tool.coverage.run]
source = ["domain", "application", "infrastructure"]
omit = [
    "tests/*",
    "**/__pycache__/*",
    "**/conftest.py",
]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "raise AssertionError",
    "raise NotImplementedError",
    "if __name__ == .__main__.:",
    "if TYPE_CHECKING:",
    "@abstractmethod",
]

[tool.mypy]
python_version = "3.12"
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = false
no_implicit_optional = true
check_untyped_defs = true
strict_optional = true
files = ["domain", "application", "infrastructure", "main.py"]
ignore_missing_imports = true

exclude = [
  '^\.venv/',
  '^build/',
  '^dist/',
  '^\.mypy_cache/',
  '^tests/',
]

[tool.bandit]
exclude_dirs = [".venv", "tests", "build", "dist", ".git", "htmlcov"]
```

---

## CHANGELOG Padrão

```markdown
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.0.1] - YYYY-MM-DD

### Added
- Initial project structure following DDD Layered Architecture
- `domain/` layer: config, entities, context object, aggregate root and repository interfaces
- `application/` layer: application service for use case orchestration
- `infrastructure/` layer: Spark repositories, config loader (S3/YAML) and session manager
- `main.py`: CLI entry point with argparse
- Unit test suite with local SparkSession fixtures
- `Makefile` with standardized targets: install, test, coverage, lint, format, mypy, audit, secrets, check
- `pyproject.toml` with black, ruff, mypy and pytest configuration
- CI/CD pipeline via `.github/workflows/ci.yaml`
- Secret scanning via `.github/gitleaks/gitleaks.toml`
```

---

## Anti-patterns a Evitar

| ❌ Evitar | ✅ Preferir |
|---|---|
| Importar `boto3` diretamente no `domain/` | Mova para `infrastructure/` |
| Passar `dict` como contexto entre camadas | Use um Context Object frozen dataclass |
| Lógica de negócio na `application/` | Mova para o domain (aggregate, entity) |
| `infrastructure/` importando de `application/` | `infrastructure/` depende só do `domain/` |
| Retornar `None` de funções que deveriam retornar DataFrame | Retorne DataFrame vazio com schema consistente |
| Funções sem type hints | Sempre anote tipos — mypy verifica em CI |
| Construtores sem validação de invariantes | Valide em `__post_init__` |
| `List[str]`, `Dict[str, Any]`, `Optional[X]` de `typing` | Use `list[str]`, `dict[str, Any]`, `X \| None` (Python 3.12) |
| `patch.object(df, "write", mock)` em testes | Mocke o DataFrame inteiro com `MagicMock()` |
| Comentários explicando *o que* o código faz | Escreva código autoexplicativo; comente apenas o *porquê* |
| Fixture de `SparkSession` com assertiva no `appName` | `getOrCreate()` retorna a sessão existente — não testa `appName` |
