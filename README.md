# increments-priorization

Lê recomendações de ML de uma tabela Spark e aplica regras de priorização por loja, limitando os top-N produtos por `store_id` ordenados por probabilidade de compra.

## Arquitetura

Projeto seguindo DDD Layered Architecture:

```
domain/increments_priorization.py    ← Aggregate Root (todas as regras de negócio)
domain/config.py                     ← IncrementsPriorizationConfig + PriorizationConfig (frozen dataclasses)
domain/entities.py                   ← PriorizationResult
domain/priorization_context.py       ← PriorizationContext (context object type-safe)
domain/repositories/                 ← PriorizationRepository (ABC)
application/priorization_application_service.py  ← Orquestração + injeção da coluna de linhagem
infrastructure/spark_repositories.py ← SparkPriorizationRepository (SQL read, overwrite write)
infrastructure/config_loader.py      ← Carrega YAML do S3 ou arquivo local
infrastructure/spark_session.py      ← DatabricksSession com fallback para Spark local
main.py                              ← CLI entry point (argparse)
tests/                               ← Testes unitários e de integração
```

**Regra de dependência:** `infrastructure → domain` ✅ | `application → domain` ✅ | `domain → infrastructure` ✗

## Regras de Priorização

1. Filtra recomendações por `client_id` (via SQL na leitura)
2. Particiona por `store_id`, ordena por `target.purchase_probability` DESC (struct aninhado)
3. Adiciona coluna `priority` (1-based `row_number` por janela)
4. Filtra `priority <= top_n` (padrão: 30, configurável por YAML)
5. Remove `model_selector_id` da saída
6. Adiciona coluna de linhagem `_pipeline_execution_id` (injetada na camada de aplicação)
7. Persiste com `mode("overwrite")` — tabela de saída é **substituída** a cada execução
8. Não persiste se o resultado for vazio (0 registros após priorização)

## Schema de Entrada

A coluna `target` é um struct aninhado:

```
target: StructType
  ├── prediction: Double
  ├── y_pred: Integer
  └── purchase_probability: Double   ← usado para ordenação
```

Acesso correto: `F.col("target.purchase_probability")` — nunca como coluna flat.

## Configuração

Copie `config_example.yml`, ajuste os valores e suba para o S3:

```yaml
client_id: "1"

priorization:
  input_table: "catalog.schema.model_recommendations"
  output_table: "catalog.schema.prioritized_recommendations"
  top_n: 30
```

## Parâmetros CLI

```
--database_catalog       Databricks catalog name
--database_schema        Databricks schema name
--config_s3_path         s3://bucket/path/config.yml
--pipeline_execution_id  ID da execução upstream (persistido como _pipeline_execution_id)
--uuid                   UUID desta execução (gerado automaticamente se omitido)
```

## Executando

```bash
# Instalação
make install

# Testes
make test

# Testes com cobertura
make coverage

# Verificação completa (lint + tipos + segurança + testes)
make check

# Teste específico
make test-specific TEST=tests/unit/domain/test_increments_priorization.py
```

## Qualidade

```bash
make lint        # ruff
make format      # black
make mypy        # type checking
make bandit      # segurança
make secrets     # gitleaks
make audit       # dependências
```
