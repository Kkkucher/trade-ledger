.PHONY: check lint test run

check: lint test

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .

test:
	.venv/bin/pytest -q

run:
	.venv/bin/python -m ledger --input data/ --out output/
