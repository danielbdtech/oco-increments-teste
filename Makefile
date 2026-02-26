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
	@echo "$(GREEN)  IncrementsPriorization - Makefile$(NC)"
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
