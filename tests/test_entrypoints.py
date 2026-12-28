import http.client
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from tracefold.engine import DEFAULT


COMMAND = [sys.executable, "-m", "tracefold"]


class EntryPoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.process = subprocess.Popen([*COMMAND, "serve", "--port", "0"],
                                       stdout=subprocess.PIPE, text=True)
        cls.port = int(cls.process.stdout.readline().strip().split(":")[-1])

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.wait(timeout=10)
        cls.process.stdout.close()

    def request(self, path, body=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("POST" if body is not None else "GET", path, body,
                         {"Content-Type": "application/json", **headers})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_invalid_requests_leave_server_usable(self):
        valid = json.dumps(DEFAULT)
        self.assertEqual(self.request("/../LICENSE")[0], 404)
        self.assertEqual(self.request("/api/config", Host="invalid.example")[0], 403)
        self.assertEqual(self.request("/api/preview", valid, Origin="null")[0], 403)
        self.assertEqual(self.request("/api/preview", "{}")[0], 400)
        self.assertEqual(self.request("/api/preview", "x"*4097)[0], 413)
        self.assertEqual(self.request("/api/preview", valid, **{"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.request("/api/missing", valid)[0], 404)
        self.assertEqual(self.request("/api/preview", valid)[0], 200)

    def test_replay_tuned_preset_via_cli(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "preset.json"
            file.write_bytes(subprocess.check_output([*COMMAND, "tune", "--preset-only"]))
            status, body = self.request("/api/benchmark", file.read_bytes())
            self.assertEqual(status, 200)
            cli = subprocess.check_output([*COMMAND, "benchmark", "--preset", file])
            self.assertEqual(json.loads(body), json.loads(cli))
            self.assertAlmostEqual(json.loads(body)["summary"]["ridge"]["snr"], 12.75947, places=4)
            file.write_text('{"seed":-1}')
            error = subprocess.run([*COMMAND, "preview", "--preset", file], capture_output=True)
            self.assertEqual(error.returncode, 2)
            self.assertNotIn(b"Traceback", error.stderr)
