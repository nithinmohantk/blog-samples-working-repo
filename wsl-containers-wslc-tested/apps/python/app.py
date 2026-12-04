"""Small HTTP service used by the wslc lab. Standard library only, so the image build tests the tool and not pip."""
import json
import platform
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/healthz":
            body = {"status": "ok"}
        elif self.path == "/":
            body = {"app": "python", "python": platform.python_version(), "os": platform.platform(), "arch": platform.machine()}
        else:
            self.send_error(404)
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:
        sys.stdout.write("%s %s\n" % (self.address_string(), fmt % args))
        sys.stdout.flush()


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", 8000), Handler)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # stop cleanly on "container stop"
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
