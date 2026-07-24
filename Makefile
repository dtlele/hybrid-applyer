# Hybrid Applyer — Makefile
# Convenience targets for dev, test, and deployment

.PHONY: help install install-dev install-playwright lint format typecheck test test-unit test-integration coverage clean run profile setup docker-build docker-run release branch-push auto-commit

# ---- Help ----
help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ---- Install ----
install:  ## Install production deps
	uv pip install -e .
	@echo ""
	@echo "Installing browsers..."
	@echo "(run \`make install-playwright\` separately - it downloads ~150MB)"

install-dev:  ## Install dev deps + pre-commit
	uv pip install -e ".[dev]"
	pre-commit install

install-playwright:  ## Download Chromium for Playwright
	patchright install chromium

# ---- Quality ----
lint:  ## Run ruff linter
	ruff check src tests

format:  ## Run ruff formatter
	ruff format src tests
	ruff check --fix src tests

typecheck:  ## Run mypy
	mypy src

check: lint typecheck test-unit  ## Run all fast checks (CI parity)

# ---- Tests ----
test:  ## Run all tests
	pytest

test-unit:  ## Run unit tests only (fast)
	pytest -m unit

test-integration:  ## Run integration tests
	pytest -m integration -v

test-e2e:  ## Run end-to-end tests (real browser, slow)
	pytest -m e2e -v --no-cov

coverage:  ## Generate coverage report + open HTML
	pytest --cov=src --cov-report=html
	@echo "Open: htmlcov/index.html"

# ---- Run ----
run:  ## Run hybrid agent (default config)
	python -m src.cli run

run-headful:  ## Run with visible browser
	python -m src.cli run --mode headful

run-dry:  ## Dry run (no browser, no API)
	python -m src.cli run --mode dry

profile:  ## Interactive profile setup
	python -m src.cli profile setup

setup: install install-playwright profile  ## Full first-time setup

# ---- Docker ----
docker-build:  ## Build Docker image
	docker build -t hybrid-applyer:latest .

docker-run:  ## Run in Docker (with mounted data dir)
	docker run -it --rm \
		--env-file .env \
		-v $(PWD)/data:/app/data \
		-v $(PWD)/logs:/app/logs \
		hybrid-applyer:latest

# ---- Auto-branch workflow ----
auto-commit:  ## Auto-commit staged changes to a timestamped branch
	@echo "Creating auto-branch with current changes..."
	@bash scripts/auto_branch.sh commit

branch-push:  ## Push current branch to origin
	git push -u origin HEAD

# ---- Cleanup ----
clean:  ## Remove build artifacts
	rm -rf build/ dist/ *.egg-info .pytest_cache .ruff_cache .mypy_cache .coverage htmlcov/
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete

clean-data:  ## Remove all runtime data (PROFILE, KB, TRACKER)
	@echo "⚠️  This will delete your profile, knowledge base, and application history!"
	@read -p "Type 'yes' to confirm: " confirm && [ "$$confirm" = "yes" ]
	rm -rf data/chrome_profile/ data/knowledge.sqlite data/applications.sqlite
	rm -f data/user_data.json data/linkedin_knowledge.json data/jobs_results.xlsx

# ---- Release ----
release:  ## Bump version + tag
	@read -p "Version (e.g. 2.0.1): " version && \
		uv version $$version && \
		git add pyproject.toml && \
		git commit -m "chore: bump version to $$version" && \
		git tag -a v$$version -m "Release $$version" && \
		git push origin main --tags

.DEFAULT_GOAL := help
