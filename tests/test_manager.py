import time, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from sandbox_manager import SandboxManager, MockBackend


def make(pool=1):
    return SandboxManager(MockBackend(), pool_size=pool, default_ttl=60)


def test_acquire_exec_release():
    m = make()
    sb = m.acquire(owner="agent-1")
    r = m.run_code(sb.id, "print(6*7)")
    assert r.exit_code == 0 and r.stdout.strip() == "42"
    assert m.usage(sb.id)["exec_count"] == 1
    assert m.release(sb.id)
    m.shutdown()


def test_pool_hit_and_files():
    m = make(pool=2)
    sb = m.acquire()
    assert m.stats["pool_hits"] == 1
    m.write_file(sb.id, "/workspace/data.txt", b"hello virtax")
    assert m.read_file(sb.id, "/workspace/data.txt") == b"hello virtax"
    m.shutdown()


def test_snapshot_restore_clone():
    m = make()
    sb = m.acquire()
    m.write_file(sb.id, "/workspace/state.txt", b"checkpoint")
    point = m.snapshot(sb.id)
    clone = m.restore(point)
    assert m.read_file(clone.id, "/workspace/state.txt") == b"checkpoint"
    m.shutdown()


def test_ttl_reaper():
    m = make(pool=0)
    sb = m.acquire(ttl=1)
    time.sleep(2.2)
    assert sb.id not in m.sandboxes
    assert m.stats["expired"] == 1
    m.shutdown()


def test_timeout():
    m = make()
    sb = m.acquire()
    r = m.run_code(sb.id, "import time; time.sleep(5)", timeout=1)
    assert r.exit_code == 124
    m.shutdown()
