# Cockroach AI Sandbox Manager for Virtax

**Instant, disposable microVM sandboxes for AI agents — warm pool, TTL
reaper, snapshot cloning and metering, on top of Virtax.**

Built for the Virtax Holiday Hackathon (boxd). Developer: Usman Balouch |
Cockroach Cyber.

## The problem
AI agents need to run untrusted code. Booting a machine per task is slow,
leaked machines burn money when an agent crashes, and there is no easy
"checkpoint this sandbox and clone it" button.

## What this adds on top of Virtax
Virtax already gives fast microVMs, disks, networks and **points**
(snapshots with memory) behind one API, with official TypeScript, Rust
and Python SDKs. This project is the agent-facing layer:

| Feature | How |
|---|---|
| **Warm pool** | Machines pre-booted from an OCI image; `acquire()` is instant, pool refills in background |
| **TTL reaper** | Every sandbox has an expiry; a reaper thread stops+removes it even if the agent dies |
| **Run code** | `run_code()` writes `/workspace/main.py` via `fs.write` and execs it with a timeout |
| **Snapshot / clone** | `snapshot()` = Virtax point capture; `restore(point)` boots a clone from that point |
| **Metering** | Per-sandbox alive seconds, CPU-seconds, GiB-seconds, exec count/time — ready for billing |
| **HTTP API** | Zero-dependency JSON API (stdlib only) with optional Bearer auth |
| **Two backends, one logic** | `VirtaxBackend` (official `virtax` Python SDK) and `MockBackend` (local subprocess, demo/tests) |

## Honest status (hackathon transparency)
- **Built during the hackathon:** everything in this repo.
- **Tested:** manager logic, pool, TTL reaper, timeout, snapshot/restore,
  HTTP API — 5/5 tests pass against `MockBackend`, demo runs end-to-end.
- **Not yet tested on a real cluster:** we had no KVM host available
  (`/dev/kvm` absent). `VirtaxBackend` follows the documented Python SDK
  surface (`image.oci`, `machine.create(wait=True)`, `inside.exec`,
  `fs.write/read`, `machine.capture(wait=True)`, `image.point`,
  `machine.remove(disks="all")`) and is lazy-imported. First run on a
  cluster may need small field-name adjustments in `exec()` stream parsing.
- `MockBackend` is **not** a security boundary. Real isolation comes
  from Virtax microVMs.

## Run the demo (no cluster, no card, 30 seconds)
```bash
python3 examples/demo.py
python3 -m pytest tests -q        # or run tests/test_manager.py functions
python3 -m sandbox_manager.server --mock --port 8080
curl -X POST localhost:8080/sandboxes -d '{"owner":"agent","ttl":120}'
```

## Run on a real Virtax cluster
```bash
pip install virtax
export VIRTAX_API=https://api.your-cluster.example
export VIRTAX_API_KEY=...        # vx key create
python3 examples/demo.py --virtax
python3 -m sandbox_manager.server --port 8080   # SANDBOX_API_KEY optional
```

## API
```
POST   /sandboxes                  {owner?, ttl?}
POST   /sandboxes/<id>/run         {code, timeout?}
POST   /sandboxes/<id>/exec        {argv, timeout?}
POST   /sandboxes/<id>/snapshot    -> {point}
POST   /restore                    {point}
GET    /sandboxes/<id>/usage
DELETE /sandboxes/<id>
GET    /health , GET /sandboxes
```

## Layout
```
sandbox_manager/manager.py    pool, TTL, metering, snapshot/clone
sandbox_manager/backends.py   MockBackend + VirtaxBackend (official SDK)
sandbox_manager/server.py     stdlib HTTP API
examples/demo.py              end-to-end demo
tests/test_manager.py         5 tests
DEMO.md                       3-minute demo video script
```
License: MIT.
