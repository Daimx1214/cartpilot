PY ?= python3
USER_SITE := $(shell $(PY) -c "import site; print(site.getusersitepackages())" 2>/dev/null)
export PYTHONPATH := src:$(USER_SITE)

.PHONY: setup demo test shops run doctor audit trappack clean-stop

setup:
	$(PY) -m pip install --user --break-system-packages -q playwright flask pyyaml pydantic httpx pytest
	@$(PY) -m playwright install chromium || echo ">> 'playwright install chromium' failed (download/network) - checking for a usable cached Chromium instead"
	$(PY) -c "from cartpilot.browser.session import require_usable_browser; require_usable_browser()"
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
	$(PY) -m cartpilot.cli reset
