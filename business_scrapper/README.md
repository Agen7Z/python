# Business Lead Intelligence Platform

> Internal tool for discovering trekking, adventure, expedition and travel businesses worldwide; extracting publicly available business contact information from official websites; validating, deduplicating, scoring and storing leads; and exporting qualified records by country and city.

## Quick Start

### Prerequisites

- Python 3.13+
- PostgreSQL 15+
- Serper API key (for Places discovery)

### Installation

```bash
# Clone and enter the repository
cd business_scrapper

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -e ".[dev]"

# Copy environment template and configure
cp .env.example .env
# Edit .env with your settings (SECRET_KEY, DATABASE_URL, SERPER_API_KEY, etc.)

# Run database migrations (once DB is available)
alembic upgrade head

# Run tests
pytest

# Lint and format
ruff check .
ruff format --check .
```

### Development Commands

```bash
# Run all tests with coverage
pytest --cov=src/lead_intelligence

# Run only unit tests
pytest tests/unit

# Run linting
ruff check .

# Auto-fix linting issues
ruff check . --fix

# Format code
ruff format .

# Type checking (when mypy is added)
# mypy src/
```

### Project Structure

```
business_scrapper/
├── src/lead_intelligence/       # Main application package
│   ├── config/                  # Configuration & settings
│   ├── models/                  # Domain models (Pydantic)
│   ├── search/                  # Serper Places search provider
│   ├── scraping/                # Safe website fetching
│   ├── extractors/              # Contact extraction (email, phone)
│   ├── services/                # Business logic orchestration
│   ├── exporters/               # Excel/CSV export
│   ├── persistence/             # Database models & repositories
│   ├── api/                     # FastAPI routes & schemas
│   └── workers/                 # Background job workers
├── tests/
│   ├── unit/                    # Unit tests (mocked, no network)
│   ├── integration/             # Integration tests (real DB, fixtures)
│   └── e2e/                     # End-to-end tests
├── docs/                        # Documentation
├── migrations/                  # Alembic database migrations
├── frontend/                    # React frontend (Phase H)
├── .env.example                 # Environment template
├── .gitignore
├── pyproject.toml
├── MASTER_ROADMAP.md
└── README.md
```

## Configuration

All configuration is via environment variables. See `.env.example` for all options.

**Required variables:**
- `SECRET_KEY` — Generate with: `python -c "import secrets; print(secrets.token_urlsafe(32))"`
- `API_SECRET_KEY` — Separate key for API tokens
- `DATABASE_URL` — PostgreSQL connection string
- `SERPER_API_KEY` — Your Serper Places API key

## Security

- **Never commit `.env` or any secrets**
- All external calls are rate-limited and budget-capped
- SSRF protection is mandatory for any website fetching
- Spreadsheet formula injection is prevented in exports
- See `docs/SECURITY.md` for threat model (when created)

## Roadmap

See [MASTER_ROADMAP.md](MASTER_ROADMAP.md) for the complete phased implementation plan.

Current phase: **Phase A — Repository and engineering foundation**

## License

Proprietary — Internal use only.