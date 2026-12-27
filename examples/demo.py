"""Demo: python3 examples/demo.py   (mock backend, no cluster needed)
On a real cluster: set VIRTAX_API + VIRTAX_API_KEY and pass --virtax."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sandbox_manager import SandboxManager, MockBackend, VirtaxBackend

backend = VirtaxBackend() if "--virtax" in sys.argv else MockBackend()
m = SandboxManager(backend, pool_size=2)
print(f"backend={backend.name} warm pool ready")

sb = m.acquire(owner="ai-agent", ttl=300)
print("acquired", sb.id, "machine", sb.machine_id)

r = m.run_code(sb.id, "print('hello from inside the sandbox')\nprint(sum(range(101)))")
print("run_code ->", r.exit_code, repr(r.stdout.strip()))

point = m.snapshot(sb.id)
print("snapshot point", point)
clone = m.restore(point, owner="ai-agent-clone")
print("restored clone", clone.id)
print("clone file:", m.read_file(clone.id, "/workspace/main.py")[:40])

print("usage:", m.usage(sb.id))
m.release(sb.id); m.release(clone.id)
print("stats:", m.stats)
m.shutdown()
print("done")
