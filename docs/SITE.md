# CartPilot — live site (this folder)

This `docs/` folder is the project's GitHub Pages site:
**https://daimx1214.github.io/cartpilot/**

Three static pages (`index.html`, `monitor.html`, `replay.html`) —
no build step, no framework. The backend is an API-only Flask
service (this same repo); the app's data (runs, approvals,
orders) lives in the backend's own database, reached only
through that API. The single file that points at the backend is
`config.js` (`window.CARTPILOT_API_BASE`) — when the backend's
public URL changes, only that file changes.

## Accounts

The page opens on a login screen. Every account sees only its
own shopping runs and orders. **Demo login (a documented sandbox
test account, not a secret):** email `demo@cartpilot.test`,
password `demo1234` — it already has shopping history. Or sign
up with your own email and start fresh.
