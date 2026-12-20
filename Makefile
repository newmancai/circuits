PYTHON ?= python3
export PYTHONDONTWRITEBYTECODE := 1

.PHONY: help check test test-cpu test-gpu reports reports-check cpu cpu-system gpu
help:
	@echo "check (offline), cpu-system, cpu, gpu, test-cpu, test-gpu, reports, reports-check"
test:
	$(PYTHON) -m unittest discover -s tests -v
reports-check:
	$(PYTHON) tools/results.py --check
check: test reports-check
	$(PYTHON) task1/restore.py
	$(PYTHON) tools/check_tree.py
reports:
	$(PYTHON) tools/results.py --write
cpu-system:
	$(PYTHON) spicex install --system-cpu
cpu:
	$(PYTHON) spicex install --cpu-only
gpu:
	$(PYTHON) spicex install
test-cpu:
	$(PYTHON) -m unittest -v tests.native_cpu
test-gpu:
	$(PYTHON) -m unittest -v tests.native_gpu
