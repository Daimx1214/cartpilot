---
title: CartPilot - Live Demo
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Autonomous browser agent that restocks a small business and stops at checkout - watch it live.
---

# CartPilot - live demo

CartPilot is an autonomous browser agent that restocks a small
business: it signs in to each approved supplier, reads the real price,
shipping, stock and delivery, compares suppliers on landed cost per
unit, fills the winner's cart, verifies the cart by re-reading it, and
then **stops at checkout and waits for a human approval**. It has no
payment tool at all - paying is not a capability that exists in the
code.

## Try it (browser only, no terminal)

1. Press **Run demo** at the top of the page.
2. Watch the run live: the current supplier page screenshot, the
   comparison table and the audit action stream update as the agent
   works through the three sandbox shops.
3. The run ends at **AWAIT_APPROVAL - stopped at checkout, NOT PAID**.
   You can approve or reject the pending item on the page - the
   decision is written into the hash-chained audit trail, and it never
   triggers a payment.
4. Press **KILL SWITCH** during a run to halt the agent mid-action.
   Afterwards use **Reset kill switch** (an explicit operator action,
   like `cartpilot reset`) before starting another run.
5. Open **Replay** to step through any recorded run, event by event,
   with its screenshots.

## What this instance can and cannot do

Web runs on this public instance are restricted in code to the
sandbox demo (`job.yml`): the three suppliers are local test shops
inside this container. Real-shop jobs cannot be started from the web.
The full project - three real practice-store adapters, the trap pack,
the test suite and the safety design - lives in the GitHub repo:
https://github.com/Daimx1214/cartpilot
