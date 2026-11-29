.PHONY: demo-logins install dev backend frontend test test-backend test-frontend typecheck build seed demo-reset reset-db admin-pin e2e verify docker-up docker-down clean

install:
	cd backend && uv sync
	cd frontend && npm install --no-fund --no-audit
	cd e2e && npm install --no-fund --no-audit

# Runs backend (:8000) and frontend (:5173) together. Ctrl+C stops both.
dev:
	@trap 'kill 0' INT TERM EXIT; \
	$(MAKE) --no-print-directory backend & \
	$(MAKE) --no-print-directory frontend & \
	wait

# The backend listens on localhost only, so the only local peer is the Vite proxy: trust its X-Forwarded-For.
backend:
	cd backend && TRUSTED_PROXIES=$${TRUSTED_PROXIES-127.0.0.1,::1} uv run uvicorn app.main:app --reload --no-proxy-headers --host 127.0.0.1 --port 8000

frontend:
	cd frontend && npm run dev

test: test-backend typecheck test-frontend

test-backend:
	cd backend && uv run pytest -o addopts="" -q

test-frontend:
	cd frontend && npm test

typecheck:
	cd frontend && npm run typecheck

build:
	cd frontend && npm run build

# Insert missing sample complaints (safe to run repeatedly; also runs on API startup).
seed:
	cd backend && uv run python -m app.seed

# DELETE all complaints and conversations, then reseed. Asks you to type RESET and backs up first.
# Works while `make dev` is running. Non-interactive: make demo-reset YES=1
demo-reset:
	cd backend && uv run python -m app.seed --reset $(if $(YES),--yes,)

reset-db: demo-reset

# Show the admin PIN (generated on first start unless ADMIN_PIN is set).
admin-pin:
	@cd backend && uv run python -m app.admin_pin

# Show the demo console logins (super admin, state nodal officers, district officers).
demo-logins:
	@cd backend && uv run python -m app.demo_accounts

# End-to-end tests: real Chrome against a real backend and the production frontend build,
# on separate ports (8100/5180) with a throwaway database. Needs Google Chrome or CHROME_PATH.
e2e:
	./e2e/run.sh

# Everything: unit + integration tests, type-check, production build, E2E.
verify: test build e2e

docker-up:
	docker compose up --build

docker-down:
	docker compose down

# Removes build output only. Use `make demo-reset` to clear demo data.
clean:
	rm -rf frontend/dist
