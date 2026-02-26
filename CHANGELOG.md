# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-02-26

### Added
- `IncrementsPriorization` aggregate root (`domain/increments_priorization.py`) com método `prioritize()`: window por `store_id`, `row_number` sobre `target.purchase_probability` DESC, filtro `priority <= top_n` e remoção de `model_selector_id`
- `_output_schema()` no aggregate: garante schema consistente (adiciona `priority: IntegerType`, remove `model_selector_id`) em DataFrames vazios retornados por guarda defensiva
- Guarda defensiva no `prioritize()`: retorna DataFrame vazio com schema correto se `store_id` ou `target` estiverem ausentes
- `PriorizationConfig` com campo `top_n: int = 30` e validação `top_n > 0` em `__post_init__`
- `PriorizationApplicationService.execute()` aceita dois IDs: `execution_id` (rastreabilidade desta execução) e `pipeline_execution_id` (linhagem upstream, persistido como `_pipeline_execution_id`)
- Injeção de `_pipeline_execution_id` via `F.lit()` na camada de aplicação (não no domain)
- `SparkPriorizationRepository.save_prioritized` usa `mode("overwrite")` — tabela de saída é substituída integralmente a cada execução
- Suite de testes unitários com helpers `_make_row()` para construção de dados com struct aninhado `target`
- Testes específicos para: particionamento por `store_id`, limite `top_n`, comportamento desabilitado, colunas ausentes, linhagem `_pipeline_execution_id`, modo de escrita `overwrite`
- `README.md`: documentados schema de entrada (struct aninhado `target`), passo 6 (linhagem), passo 7 (overwrite), passo 8 (sem persistência com 0 registros), parâmetros CLI completos e mapa detalhado de arquivos

### Changed
- `.github/copilot-instructions.md`: adicionada seção project-specific no topo do arquivo com contexto acionável para agentes de IA, cobrindo arquitetura do projeto, convenções de nomenclatura (`priorization`), acesso ao struct aninhado `target.purchase_probability`, modo de escrita `overwrite`, injeção da coluna de linhagem `_pipeline_execution_id` na camada de aplicação, os dois execution IDs do `execute()`, fluxo do `top_n` entre camadas, schema de entrada com struct aninhado, padrões de teste (conftest, `_make_row`, mock de `DataFrame.write`) e parâmetros do CLI

## [0.0.1] - 2026-02-26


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
