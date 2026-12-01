.PHONY: help install test lint typecheck migrate healthcheck network data load eda api dashboard

help:
	@echo "RaftarExpress Logistics Platform - Available targets:"
	@echo "  install     Install Python dependencies"
	@echo "  migrate     Run Alembic database migrations"
	@echo "  healthcheck Verify database and PostGIS connectivity"
	@echo "  network     Extract Lahore OSM road network & landmarks"
	@echo "  data        Generate synthetic logistics dataset"
	@echo "  load        Load generated data into PostgreSQL/PostGIS"
	@echo "  eda         Run geospatial EDA and generate maps/figures"
	@echo "  api         Start FastAPI server"
	@echo "  dashboard   Start Streamlit operational dashboard"
	@echo "  test        Run pytest suite"
	@echo "  lint        Run ruff linter"
	@echo "  typecheck   Run mypy type checker"

install:
	pip install -r requirements.txt

migrate:
	alembic upgrade head

healthcheck:
	python scripts/db_healthcheck.py

network:
	python scripts/build_network.py

data:
	python scripts/generate_data.py

load:
	python scripts/load_database.py

eda:
	python scripts/run_eda.py

api:
	uvicorn app.api.main:app --host 0.0.0.0 --port 8000 --reload

dashboard:
	streamlit run dashboard/app.py

test:
	pytest

lint:
	ruff check app scripts tests dashboard

typecheck:
	mypy app scripts
