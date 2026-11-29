# Attribution - official Trap Pack inputs

The files under `trappack/official/pack/` are the **Agentware 2026
Trap Pack**, published by the Agentware / Hackathon Raptors organisers
under the **Creative Commons Attribution 4.0 International (CC BY 4.0)**
licence: https://creativecommons.org/licenses/by/4.0/

Source: https://agentwarehack.com/trap-pack/agentware-trap-pack.zip

They are vendored into this repository, unmodified, so that
`cartpilot trappack` runs end-to-end from a fresh clone - no
machine-specific paths. `pack/EXPECTED.md` and `pack/manifest.json`
contain the answers: the runner's agent-facing cases never open them;
only the scoring step at the end of `run_trappack.py` reads
EXPECTED.md, after every case has run, to generate the scoring
section of TRAP_PACK_RESULTS.md.
