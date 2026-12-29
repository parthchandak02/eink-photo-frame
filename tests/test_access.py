"""Who the server lets in. Run: .venv/bin/python -m unittest discover tests"""

import base64
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import frame_server  # noqa: E402

KEY = "test-frame-key"


class Remote(frame_server.Handler):
    """The same handler, as seen by a device on the network."""

    def setup(self):
        super().setup()
        self.client_address = ("192.0.2.10", 40000)


class Access(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(frame_server, "FRAME_KEY", KEY))
        self.enterContext(mock.patch.object(frame_server.Handler, "log_message", lambda *a: None))

    def get(self, handler=frame_server.Handler, **headers):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}/api/status",
                                         headers={k.replace("_", "-"): v for k, v in headers.items()})
            return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5).status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code
        finally:
            srv.shutdown()
            srv.server_close()

    def test_this_machine_needs_no_key(self):
        self.assertEqual(self.get(), 200)

    def test_network_needs_the_key(self):
        self.assertEqual(self.get(Remote), 401)
        self.assertEqual(self.get(Remote, X_Frame_Key="wrong"), 401)
        self.assertEqual(self.get(Remote, X_Frame_Key=KEY), 200)

    def test_proxied_requests_need_the_key(self):
        for header in frame_server.PROXY_HEADERS:
            self.assertEqual(self.get(**{header: "203.0.113.5"}), 401, header)
        self.assertEqual(self.get(CF_Ray="x", X_Frame_Key=KEY), 200)

    def test_browser_password(self):
        def basic(password):
            return "Basic " + base64.b64encode(f"me:{password}".encode()).decode()
        self.assertEqual(self.get(Remote, Authorization=basic(KEY)), 200)
        self.assertEqual(self.get(Remote, Authorization=basic("wrong")), 401)
        self.assertEqual(self.get(Remote, Authorization="Basic !!"), 401)

    def test_no_key_set_refuses_the_network(self):
        with mock.patch.object(frame_server, "FRAME_KEY", ""):
            self.assertEqual(self.get(Remote), 401)
            self.assertEqual(self.get(Remote, X_Frame_Key=""), 401)


if __name__ == "__main__":
    unittest.main()
