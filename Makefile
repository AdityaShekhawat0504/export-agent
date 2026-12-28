# Run with the virtual environment active (see README).
PYTHON ?= python

.PHONY: run test eval update-sanctions

run:
	cd backend && $(PYTHON) -m uvicorn app.main:app --reload

test:
	cd backend && $(PYTHON) -m ruff check . && $(PYTHON) -m pytest -q

# Uses your OpenAI key.
eval:
	cd backend && $(PYTHON) -m evals.run

# Official EU and US sanctions lists. Run daily; the app distrusts a list older than 7 days.
update-sanctions:
	cd backend && $(PYTHON) -m app.sync_sanctions
