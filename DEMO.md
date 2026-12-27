# Demo video script (max 3:00) — Cockroach AI Sandbox Manager

Record terminal full-screen, 1080p. Speak Roman Urdu or English, captions on.

- **0:00–0:20 Hook:** "AI agents run untrusted code. They need a fresh
  machine instantly, and it must die on time even if the agent crashes.
  This is a sandbox manager built on Virtax."
- **0:20–0:50 Problem + design:** show README table. Warm pool, TTL
  reaper, points for cloning, metering. Two backends, one logic.
- **0:50–1:40 Live demo:** `python3 examples/demo.py` — pool ready,
  acquire instant, run_code prints 5050, snapshot point, clone restored,
  file read back, usage metering, stats.
- **1:40–2:20 HTTP API:** start server `--mock`, curl create sandbox,
  run code, usage, delete. Show JSON responses.
- **2:20–2:45 Tests + honesty:** 5/5 tests pass. Say plainly: tested on
  mock backend because no KVM host was available; VirtaxBackend uses the
  official Python SDK and needs first run on a real cluster.
- **2:45–3:00 Close:** repo link, "built during the hackathon, MIT,
  Usman Balouch, Cockroach Cyber."

Checklist before submit: public repo, README, video ≤3 min, Discord
#virtax-hackathon joined, boxd-sh/virtax starred, registration form
(country: Pakistan — payout by bank transfer, confirm with organizer).
Deadline: 2 Jan 2027 23:59 CET = 3 Jan 2027 03:59 PKT.
