// CartPilot frontend configuration — the ONLY file that knows
// where the API lives. These pages are static files in this
// repo's docs/ folder, served by GitHub Pages; the API-only
// backend runs elsewhere behind a free tunnel whose URL changes
// whenever the tunnel restarts.
//
// The pages fetch this file at runtime with cache:'no-store'
// (GitHub Pages serves it with Cache-Control: max-age=600, and a
// cached copy once pinned browsers to dead tunnel URLs), then
// fail over across the bases below: a base counts only when it
// returns a real API response, never a tunnel error/warning page.
// The watchdog keeps the FIRST entry pointed at the live tunnel.
window.CARTPILOT_API_BASES = [
  "https://455cd952b23c81.app.lhr.life",
  "https://14ba6c99717802.app.lhr.life"
];
window.CARTPILOT_API_BASE = window.CARTPILOT_API_BASES[0];
