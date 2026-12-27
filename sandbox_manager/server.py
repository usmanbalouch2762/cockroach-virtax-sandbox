"""Zero-dependency HTTP API over the sandbox manager.

  POST /sandboxes                 {owner?, ttl?}        -> sandbox
  GET  /sandboxes                                       -> list + stats
  POST /sandboxes/<id>/exec       {argv:[...]}          -> result
  POST /sandboxes/<id>/run        {code:"..."}          -> result
  POST /sandboxes/<id>/snapshot                         -> {point}
  POST /restore                   {point}               -> sandbox
  GET  /sandboxes/<id>/usage                            -> metering
  DELETE /sandboxes/<id>                                -> released
Auth: optional Bearer token via SANDBOX_API_KEY.
Run:  python3 -m sandbox_manager.server --mock --port 8080
      VIRTAX_API=... VIRTAX_API_KEY=... python3 -m sandbox_manager.server
"""
import argparse, json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .backends import MockBackend, VirtaxBackend
from .manager import SandboxManager

MANAGER = None
API_KEY = os.environ.get("SANDBOX_API_KEY")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def _auth(self):
        return not API_KEY or self.headers.get("Authorization") == f"Bearer {API_KEY}"

    def do_GET(self):
        if not self._auth():
            return self._send(401, {"error": "unauthorized"})
        parts = self.path.strip("/").split("/")
        try:
            if parts == ["sandboxes"]:
                return self._send(200, {"sandboxes": MANAGER.list(),
                                        "stats": MANAGER.stats,
                                        "backend": MANAGER.backend.name})
            if len(parts) == 3 and parts[2] == "usage":
                return self._send(200, MANAGER.usage(parts[1]))
            if parts == ["health"]:
                return self._send(200, {"ok": True, "backend": MANAGER.backend.name})
        except KeyError as e:
            return self._send(404, {"error": str(e)})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._auth():
            return self._send(401, {"error": "unauthorized"})
        parts = self.path.strip("/").split("/")
        body = self._body()
        try:
            if parts == ["sandboxes"]:
                sb = MANAGER.acquire(body.get("owner", "default"), body.get("ttl"))
                return self._send(201, sb.public())
            if parts == ["restore"]:
                return self._send(201, MANAGER.restore(body["point"]).public())
            if len(parts) == 3 and parts[0] == "sandboxes":
                sid, action = parts[1], parts[2]
                if action == "exec":
                    r = MANAGER.exec(sid, body["argv"], body.get("timeout", 30))
                    return self._send(200, vars(r))
                if action == "run":
                    r = MANAGER.run_code(sid, body["code"], body.get("timeout", 30))
                    return self._send(200, vars(r))
                if action == "snapshot":
                    return self._send(200, {"point": MANAGER.snapshot(sid)})
                if action == "extend":
                    return self._send(200, MANAGER.extend(sid, body["seconds"]).public())
        except KeyError as e:
            return self._send(404, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": f"{type(e).__name__}: {e}"})
        self._send(404, {"error": "not found"})

    def do_DELETE(self):
        if not self._auth():
            return self._send(401, {"error": "unauthorized"})
        parts = self.path.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "sandboxes":
            return self._send(200, {"released": MANAGER.release(parts[1])})
        self._send(404, {"error": "not found"})


def main():
    global MANAGER
    ap = argparse.ArgumentParser()
    ap.add_argument("--mock", action="store_true", help="no cluster needed (demo)")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--pool", type=int, default=2)
    args = ap.parse_args()
    backend = MockBackend() if args.mock else VirtaxBackend()
    MANAGER = SandboxManager(backend, pool_size=args.pool)
    print(f"Cockroach Sandbox Manager backend={backend.name} "
          f"pool={args.pool} http://127.0.0.1:{args.port}")
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
