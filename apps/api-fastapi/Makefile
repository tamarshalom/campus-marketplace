# Campus Market FastAPI Makefile
# Note: Makefile commands must be indented with TAB characters, not spaces

.PHONY: dev db-up db-rev worker ingest-docs lint help

# Default target
help:
	@echo "Available targets:"
	@echo "  dev     - Run uvicorn server with live reload on port 8000"
	@echo "  db-up   - Run alembic upgrade head"
	@echo "  db-rev  - Run alembic revision --autogenerate with message"
	@echo "  worker  - Run the event processor worker"
	@echo "  ingest-docs - Ingest university documents for AI search"
	@echo "  lint    - Run ruff and black to format code"

# Run development server with live reload
dev:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Run database migrations
db-up:
	alembic upgrade head

# Create new database migration
db-rev:
	@read -p "Enter migration message: " msg; \
	alembic revision --autogenerate -m "$$msg"

# Run the event processor worker
worker:
	python workers/event_processor.py

# Ingest university documents for AI search
ingest-docs:
	@echo "Ingesting university documents..."
	@python -m rag.ingest
	@echo "Ingestion complete."

# Lint and format code
lint:
	ruff check --fix .
	black .
