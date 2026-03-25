.PHONY: dev test lint migrate eval bench clean help frontend

# Default
help:
	@echo "ATL — AI Tech Lead"
	@echo ""
	@echo "Available commands:"
	@echo "  make dev        Start all services (docker-compose up)"
	@echo "  make test       Run all backend tests"
	@echo "  make lint       Run ruff + mypy"
	@echo "  make migrate    Run Alembic migrations"
	@echo "  make eval       Run benchmark evaluation"
	@echo "  make bench      Alias for eval"
	@echo "  make clean      Stop and remove containers"
	@echo "  make frontend   Install and start frontend dev server"

dev:
	docker-compose up -d
	@echo "Backend running at http://localhost:8000"
	@echo "Docs at http://localhost:8000/docs"

test:
	cd backend && python3 -m pytest tests/ -v --tb=short

lint:
	cd backend && python3 -m ruff check atl/
	cd backend && python3 -m mypy atl/ --ignore-missing-imports

migrate:
	docker exec atl_backend python -m alembic upgrade head

eval:
	cd backend && python3 -m atl.eval.benchmark --cases atl/eval/fixtures/ --output reports/

bench: eval

frontend:
	cd frontend && npm install && npm run dev

clean:
	docker-compose down -v
