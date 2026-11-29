PY ?= python3
USER_SITE := $(shell $(PY) -c "import site; print(site.getusersitepackages())" 2>/dev/null)
export PYTHONPATH := src:$(USER_SITE)

.PHONY: setup demo test shops run doctor audit trappack clean-stop

setup:
	$(PY) -m pip install --user --break-system-packages -q playwright flask pyyaml pydantic httpx pytest
	@$(PY) -c "from cartpilot.browser.session import chromium_status; raise SystemExit(0 if chromium_status()['path'] else 1)" \
		&& echo ">> usable Chromium already present (expected, cached or system) - download skipped" \
		|| for attempt in 1 2 3; do \
			$(PY) -m playwright install chromium && break; \
			echo ">> 'playwright install chromium' attempt $$attempt failed (download/network) - retrying"; \
			sleep 2; \
		done
	$(PY) -c "from cartpilot.browser.session import require_usable_browser; require_usable_browser()"
	@test -f .env || cp .env.example .env
	@$(PY) -c "import re, secrets, pathlib; p = pathlib.Path('.env'); t = p.read_text(); m = re.search(r'^AUDIT_HMAC_KEY=(\S+)', t, re.M); print('>> audit HMAC key already set in .env') if m else (p.open('a').write('\nAUDIT_HMAC_KEY=' + secrets.token_hex(32) + '\n'), print('>> audit HMAC key auto-generated into .env (local only, never committed)'))"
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
