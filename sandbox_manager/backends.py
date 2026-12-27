"""Backends: MockBackend (no KVM, for demo/tests) and VirtaxBackend (real cluster).

Both expose the same small surface the manager needs:
  create_machine(image, cpus, memory_gib) -> machine_id
  exec(machine_id, argv, timeout) -> (exit_code, stdout, stderr)
  write_file / read_file
  capture(machine_id) -> point_id ; restore(point_id) -> machine_id
  stop(machine_id); remove(machine_id)
"""
import subprocess, sys, tempfile, os, uuid, shutil


class MockBackend:
    """Runs each 'machine' as an isolated temp dir + subprocess.

    NOT a security boundary - only for local demo and tests when no
    Virtax cluster / KVM host is available. The manager logic above it
    (pooling, TTL, metering, API) is identical for both backends.
    """
    name = "mock"

    def __init__(self):
        self.machines = {}
        self.points = {}

    def create_machine(self, image="python:3.12", cpus=1, memory_gib=1):
        mid = "mch_" + uuid.uuid4().hex[:16]
        root = tempfile.mkdtemp(prefix="sandbox-")
        self.machines[mid] = {"root": root, "image": image, "cpus": cpus,
                              "memory_gib": memory_gib, "state": "running"}
        return mid

    def _root(self, mid):
        return self.machines[mid]["root"]

    def exec(self, mid, argv, timeout=30):
        # Map a few guest paths so demo commands look the same as on Virtax.
        argv = [a.replace("/workspace", self._root(mid)) for a in argv]
        if argv and argv[0] in ("python3", "python"):
            argv[0] = sys.executable
        try:
            p = subprocess.run(argv, cwd=self._root(mid), capture_output=True,
                               text=True, timeout=timeout)
            return p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired as e:
            return 124, (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or ""), "timeout"

    def write_file(self, mid, path, data: bytes):
        full = os.path.join(self._root(mid), path.lstrip("/").replace("workspace/", "", 1))
        os.makedirs(os.path.dirname(full) or self._root(mid), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)

    def read_file(self, mid, path) -> bytes:
        full = os.path.join(self._root(mid), path.lstrip("/").replace("workspace/", "", 1))
        with open(full, "rb") as f:
            return f.read()

    def capture(self, mid):
        pid = "pnt_" + uuid.uuid4().hex[:16]
        snap = tempfile.mkdtemp(prefix="point-")
        shutil.copytree(self._root(mid), snap, dirs_exist_ok=True)
        self.points[pid] = snap
        return pid

    def restore(self, pid, cpus=1, memory_gib=1):
        mid = self.create_machine(cpus=cpus, memory_gib=memory_gib)
        shutil.copytree(self.points[pid], self._root(mid), dirs_exist_ok=True)
        return mid

    def stop(self, mid):
        self.machines[mid]["state"] = "stopped"

    def remove(self, mid):
        m = self.machines.pop(mid, None)
        if m:
            shutil.rmtree(m["root"], ignore_errors=True)


class VirtaxBackend:
    """Real backend using the official `virtax` Python SDK (PyPI).

    Requires a Virtax cluster: VIRTAX_API + VIRTAX_API_KEY env vars,
    exactly as documented at docs.virtax.dev/reference/python-sdk.
    Import is lazy so the mock demo needs no SDK installed.
    """
    name = "virtax"

    def __init__(self, api=None, api_key=None):
        import virtax  # noqa - official SDK
        self._v = virtax
        kwargs = {}
        if api: kwargs["api"] = api
        if api_key: kwargs["api_key"] = api_key
        self.client = virtax.Client(**kwargs)
        self._disks = {}

    def create_machine(self, image="python:3.12", cpus=1, memory_gib=1):
        disk = self.client.image.oci(image)          # boot disk, waits until ready
        machine = self.client.machine.create(
            disk, cpus=cpus, memory=memory_gib * self._v.GiB, wait=True)
        mid = getattr(machine, "id", str(machine))
        self._disks[mid] = disk
        return mid

    def exec(self, mid, argv, timeout=30):
        from datetime import timedelta
        out, err = [], []
        stream = self.client.inside.exec(mid, argv, timeout=timedelta(seconds=timeout))
        code = 0
        for chunk in stream:
            data = getattr(chunk, "data", b"") or b""
            if getattr(chunk, "stderr", False):
                err.append(data)
            else:
                out.append(data)
            if getattr(chunk, "exit_code", None) is not None:
                code = chunk.exit_code
        return code, b"".join(out).decode(errors="replace"), b"".join(err).decode(errors="replace")

    def write_file(self, mid, path, data: bytes):
        self.client.fs.write(mid, path, data)

    def read_file(self, mid, path) -> bytes:
        return self.client.fs.read(mid, path)

    def capture(self, mid):
        point = self.client.machine.capture(mid, wait=True)
        return getattr(point, "id", str(point))

    def restore(self, pid, cpus=1, memory_gib=1):
        disk = self.client.image.point(pid)
        machine = self.client.machine.create(
            disk, cpus=cpus, memory=memory_gib * self._v.GiB, wait=True)
        return getattr(machine, "id", str(machine))

    def stop(self, mid):
        self.client.machine.stop(mid, wait=True)

    def remove(self, mid):
        self.client.machine.remove(mid, disks="all")
