"""Browser extension se links lene wala local server (sirf is PC par)."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

PORT = 47653
EXTENSION_ORIGINS = ("chrome-extension://", "moz-extension://")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _allowed(self):
        # Web pages Origin badal nahi sakti; Host check DNS rebinding rokta hai.
        host = self.headers.get("Host", "").split(":")[0]
        origin = self.headers.get("Origin", "")
        return (host == "127.0.0.1" and self.headers.get("X-MyDownloader") == "1"
                and (not origin or origin.startswith(EXTENSION_ORIGINS)))

    def _reply(self, code):
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self._reply(200 if self.path == "/ping" and self._allowed() else 403)

    def do_POST(self):
        if self.path != "/add" or not self._allowed():
            return self._reply(403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 65536:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            url = data["url"]
            referer = data.get("referer") or ""
            if urlparse(url).scheme not in ("http", "https") or any(c in url + referer for c in "\r\n"):
                raise ValueError
            if urlparse(referer).scheme not in ("http", "https"):
                referer = ""
        except (ValueError, KeyError, TypeError, AttributeError):
            return self._reply(400)
        self.server.callback({"url": url, "referer": referer})
        self._reply(200)


class _Server(ThreadingHTTPServer):
    allow_reuse_address = sys.platform != "win32"  # Windows par do app ek port na lein
    daemon_threads = True


def start_server(callback, port=PORT):
    """Server shuru karta hai. Port masroof ho to OSError."""
    server = _Server(("127.0.0.1", port), _Handler)
    server.callback = callback
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
