# `check` and `test` are two separate gates, mirrored by the CI jobs of the same name.

default:
    @just --list

# Every linter
check: check-python check-web

# Lint, format and typing — like the CI job python-check
check-python:
    uv run ruff format --check src tests
    uv run ruff check src tests
    uv run mypy src tests

# JavaScript and templates, with the tools of shell.nix — like the CI job web-check
check-web:
    nix-shell --run "oxlint --deny-warnings src/yourss/static"
    nix-shell --run "djlint --lint src/yourss/templates"

# Unit tests + coverage in the console — like the CI job python-test
test pytest_args="":
    uv run -- pytest --cov=yourss --cov-report=term-missing {{pytest_args}}

# Same suite against the real Youtube (CI: live.yml), or recording the answers it gives
test-live pytest_args="":
    YOURSS_TEST_YOUTUBE=live uv run -- pytest {{pytest_args}}

test-record pytest_args="":
    YOURSS_TEST_YOUTUBE=record uv run -- pytest {{pytest_args}}

# Same thing, with a browsable HTML report
test-html pytest_args="":
    uv run -- pytest --cov=yourss --cov-report=html {{pytest_args}}
    xdg-open htmlcov/index.html

# Known vulnerabilities in the dependencies actually installed (from uv.lock)
audit:
    uv run --no-sync -- pip-audit

# Format and fix what can be fixed automatically
format:
    uv run ruff format src tests
    uv run ruff check --fix src tests

# Upgrade uv.lock to the latest allowed releases and the GitHub actions (pinned by SHA)
update-dependencies:
    uv lock --upgrade
    uv sync
    GITHUB_TOKEN=$(gh auth token) uvx gha-update

# Web application with hot reload
webapp:
    xdg-open http://localhost:8000/u/alice
    uv run --env-file .env -- fastapi dev --host 0.0.0.0 src/yourss/main.py

alias run := webapp

# The CI publishes on the tag: `release` creates it, `publish` pushes it
release bump="patch":
    echo "{{bump}}" | grep -E "^(major|minor|patch)$"
    uv version --bump "{{bump}}"
    VERSION=`uv version --short` yq e '.version = strenv(VERSION)'    -i charts/yourss/Chart.yaml
    VERSION=`uv version --short` yq e '.appVersion = strenv(VERSION)' -i charts/yourss/Chart.yaml
    git add pyproject.toml uv.lock charts/yourss/Chart.yaml
    git commit --message "🔖 New release: `uv version --short`"
    git tag "`uv version --short`"

[confirm('Confirm push --tags ?')]
publish:
    git log -1 --pretty="%B" | grep '^🔖 New release: '
    git push
    git push --tags
