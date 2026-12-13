.PHONY: check lint test run reproduce

check: lint test

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .

test:
	.venv/bin/pytest -q

run:
	.venv/bin/python -m ledger --input data/ --out output/

reproduce:
	.venv/bin/python -m ledger --input data/ --out output/ --fx-file rates/ecb_eur_2026-03-25_2026-05-29.json
	git diff --exit-code output/
