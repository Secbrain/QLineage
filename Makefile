PYTHON ?= python3
export PYTHONPATH := $(CURDIR)/src
.PHONY: demo test benchmark check

demo:
	$(PYTHON) -m qlineage demo

test:
	$(PYTHON) -m unittest discover -s tests -v

benchmark:
	$(PYTHON) -m qlineage benchmark --config configs/smoke.json

check: test demo benchmark
