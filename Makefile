PYTHON := python3.12

.PHONY: run test
run: test
	$(PYTHON) -m src.benchmark

test:
	$(PYTHON) -m unittest discover -s tests -v
