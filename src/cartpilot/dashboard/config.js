// CartPilot frontend configuration — the ONLY file that knows
// where the API lives.
//
// Same-origin default (this copy): empty base. When the Flask
// backend serves the pages itself, every API call stays relative
// and nothing here matters.
//
// Split deployment: the static frontend (GitHub Pages, this
// repo's docs/ folder) ships its OWN copy of this file with
// CARTPILOT_API_BASE set to the API-only backend's public URL.
// When the backend's tunnel URL changes, only that copy is edited
// and pushed — the pages themselves never change.
window.CARTPILOT_API_BASE = "";
