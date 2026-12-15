.PHONY: install backend frontend demo test lint build docker

install:            ## Python venv + npm packages
	python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
	cd frontend && npm ci

backend:            ## Django API on :8000 (real APIs)
	cd backend && ../.venv/bin/python manage.py runserver 8000

demo:               ## Django API on :8000 with synthetic roads and weather (no network)
	cd backend && DEMO_MODE=1 ../.venv/bin/python manage.py runserver 8000

frontend:           ## Vite dev server on :5173, proxies /api to :8000
	cd frontend && npm run dev

test:               ## All tests
	cd backend && ../.venv/bin/python -m pytest
	cd frontend && npm test

lint:
	cd backend && ../.venv/bin/ruff check . && ../.venv/bin/ruff format --check .
	cd frontend && npm run typecheck

build:              ## Production build of the React app (served by Django)
	cd frontend && npm run build

docker:
	docker build -t weather-truck-routing . && docker run --rm -p 8000:8000 weather-truck-routing
