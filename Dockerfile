# CartPilot live demo - Hugging Face Spaces (Docker SDK).
# One container runs everything the demo needs: the dashboard, the
# three sandbox shops (in-process, ports 8101-8103) and a headless
# Chromium for the agent. Nothing external is contacted by a web run:
# the demo job's suppliers are the local shops only.
FROM mcr.microsoft.com/playwright/python:v1.49.0-jammy

WORKDIR /app
COPY . /app

# Editable install keeps the source tree importable exactly as in the
# repo (the dashboard reads its HTML from the package directory, and
# sandbox_shops is imported from the repo root). The browser download
# matches whatever Playwright version pip resolved.
RUN pip install --no-cache-dir -e . \
 && python -m playwright install chromium

# The app writes its run evidence (audit/, approvals/, traces/,
# screenshots/, state/) and the kill-switch STOP file under /app;
# Spaces containers do not run as root, so make the tree writable.
RUN chmod -R a+rwX /app

ENV CARTPILOT_WEB_RUN=1 \
    CARTPILOT_ROOT=/app \
    PYTHONPATH=/app:/app/src \
    PORT=7860

EXPOSE 7860
CMD ["python", "webapp.py"]
