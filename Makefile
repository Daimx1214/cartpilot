PY ?= python3
export PYTHONPATH := src:$(HOME)/.local/lib/python3.12/site-packages

.PHONY: setup demo test shops run doctor audit trappack clean-stop

setup:
	$(PY) -m pip install --user --break-system-packages -q playwright flask pyyaml pydantic httpx pytest
	@test -f .env || cp .env.example .env
	@echo "setup done. Try: make demo"

# Zero-account judge flow: start the three sandbox shops, run the job
# end-to-end (sign in, compare, fill cart, stop at checkout), write report.
demo:
	@test -f .env || cp .env.example .env
	$(PY) -m cartpilot.cli demo job.yml

shops:
	$(PY) -m cartpilot.cli shops

run:
	$(PY) -m cartpilot.cli run job.yml

doctor:
	$(PY) -m cartpilot.cli doctor

audit:
	$(PY) -m cartpilot.cli audit --verify

test:
	$(PY) -m pytest tests/ -q

trappack:
	$(PY) -m cartpilot.cli trappack

clean-stop:
	rm -f .cartpilot-stop
