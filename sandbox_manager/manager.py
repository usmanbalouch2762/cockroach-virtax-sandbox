"""Sandbox manager: warm pool, TTL reaper, metering, snapshots.

Built for AI agents that need a fresh, isolated machine per task:
acquire() is instant when the pool is warm, every sandbox dies at its
TTL even if the agent crashes, and every exec is metered.
"""
import time, threading, uuid
from dataclasses import dataclass, field, asdict


@dataclass
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int


@dataclass
class Sandbox:
    id: str
    machine_id: str
    image: str
    cpus: int
    memory_gib: int
    created_at: float
    expires_at: float
    state: str = "running"
    exec_count: int = 0
    exec_ms_total: int = 0
    owner: str = "default"

    def public(self):
        d = asdict(self)
        d["ttl_seconds_left"] = max(0, int(self.expires_at - time.time()))
        return d


class SandboxManager:
    def __init__(self, backend, pool_size=2, default_ttl=600,
                 image="python:3.12", cpus=1, memory_gib=1):
        self.backend = backend
        self.pool_size = pool_size
        self.default_ttl = default_ttl
        self.image, self.cpus, self.memory_gib = image, cpus, memory_gib
        self.sandboxes = {}
        self._pool = []          # pre-booted machine ids
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.stats = {"created": 0, "pool_hits": 0, "expired": 0, "execs": 0}
        self._refill()
        self._reaper = threading.Thread(target=self._reap_loop, daemon=True)
        self._reaper.start()

    # ---------- pool ----------
    def _refill(self):
        while len(self._pool) < self.pool_size:
            self._pool.append(self.backend.create_machine(
                self.image, self.cpus, self.memory_gib))

    # ---------- lifecycle ----------
    def acquire(self, owner="default", ttl=None, image=None) -> Sandbox:
        ttl = ttl or self.default_ttl
        with self._lock:
            if self._pool and (image is None or image == self.image):
                mid = self._pool.pop()
                self.stats["pool_hits"] += 1
                threading.Thread(target=self._refill, daemon=True).start()
            else:
                mid = self.backend.create_machine(image or self.image,
                                                  self.cpus, self.memory_gib)
            now = time.time()
            sb = Sandbox(id="sbx_" + uuid.uuid4().hex[:12], machine_id=mid,
                         image=image or self.image, cpus=self.cpus,
                         memory_gib=self.memory_gib, created_at=now,
                         expires_at=now + ttl, owner=owner)
            self.sandboxes[sb.id] = sb
            self.stats["created"] += 1
            return sb

    def get(self, sbx_id) -> Sandbox:
        sb = self.sandboxes.get(sbx_id)
        if not sb or sb.state != "running":
            raise KeyError(f"sandbox {sbx_id} not running")
        return sb

    def release(self, sbx_id):
        with self._lock:
            sb = self.sandboxes.pop(sbx_id, None)
        if sb:
            sb.state = "released"
            self.backend.stop(sb.machine_id)
            self.backend.remove(sb.machine_id)
        return bool(sb)

    def extend(self, sbx_id, seconds):
        sb = self.get(sbx_id)
        sb.expires_at += seconds
        return sb

    # ---------- work ----------
    def exec(self, sbx_id, argv, timeout=30) -> ExecResult:
        sb = self.get(sbx_id)
        t0 = time.time()
        code, out, err = self.backend.exec(sb.machine_id, argv, timeout)
        ms = int((time.time() - t0) * 1000)
        sb.exec_count += 1
        sb.exec_ms_total += ms
        self.stats["execs"] += 1
        return ExecResult(code, out, err, ms)

    def run_code(self, sbx_id, code: str, timeout=30) -> ExecResult:
        """Write agent code to /workspace/main.py and run it."""
        sb = self.get(sbx_id)
        self.backend.write_file(sb.machine_id, "/workspace/main.py", code.encode())
        return self.exec(sbx_id, ["python3", "/workspace/main.py"], timeout)

    def write_file(self, sbx_id, path, data: bytes):
        self.backend.write_file(self.get(sbx_id).machine_id, path, data)

    def read_file(self, sbx_id, path) -> bytes:
        return self.backend.read_file(self.get(sbx_id).machine_id, path)

    def snapshot(self, sbx_id) -> str:
        """Capture a Virtax point; restore() boots a clone from it."""
        return self.backend.capture(self.get(sbx_id).machine_id)

    def restore(self, point_id, owner="default", ttl=None) -> Sandbox:
        mid = self.backend.restore(point_id, self.cpus, self.memory_gib)
        now = time.time()
        sb = Sandbox(id="sbx_" + uuid.uuid4().hex[:12], machine_id=mid,
                     image="point:" + point_id, cpus=self.cpus,
                     memory_gib=self.memory_gib, created_at=now,
                     expires_at=now + (ttl or self.default_ttl), owner=owner)
        self.sandboxes[sb.id] = sb
        self.stats["created"] += 1
        return sb

    # ---------- metering / reaper ----------
    def usage(self, sbx_id):
        sb = self.get(sbx_id)
        alive = time.time() - sb.created_at
        return {"sandbox": sb.id, "owner": sb.owner,
                "alive_seconds": round(alive, 1),
                "cpu_seconds_reserved": round(alive * sb.cpus, 1),
                "memory_gib_seconds": round(alive * sb.memory_gib, 1),
                "exec_count": sb.exec_count, "exec_ms_total": sb.exec_ms_total}

    def list(self):
        return [s.public() for s in self.sandboxes.values()]

    def _reap_loop(self):
        while not self._stop.wait(1.0):
            now = time.time()
            dead = [sid for sid, s in list(self.sandboxes.items())
                    if s.expires_at <= now]
            for sid in dead:
                if self.release(sid):
                    self.stats["expired"] += 1

    def shutdown(self):
        self._stop.set()
        for sid in list(self.sandboxes):
            self.release(sid)
        for mid in self._pool:
            self.backend.remove(mid)
        self._pool.clear()
