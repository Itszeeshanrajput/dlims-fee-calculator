#!/usr/bin/env python3
"""Server allowlist + strict API validation tests (in-process, ephemeral port)."""
import http.client
import http.server
import json
import threading
import unittest
import urllib.parse

import server


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.DLIMSRequestHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path)
        res = conn.getresponse()
        body = res.read().decode("utf-8", "replace")
        conn.close()
        return res.status, dict(res.getheaders()), body

    def test_static_allowlist(self):
        for path in ("/", "/index.html", "/dlims_fee_data.json", "/manifest.json",
                     "/icon.svg", "/sw.js"):
            status, headers, _ = self.req("GET", path)
            self.assertEqual(status, 200, path)
            self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        for path in ("/.git/config", "/calculator.py", "/server.py",
                     "/test_calculator.py", "/README.md", "/__pycache__/",
                     "/vehicle_calculator.py", "/../calculator.py"):
            status, _, _ = self.req("GET", path)
            self.assertEqual(status, 404, path)

    def test_ground_truth_api(self):
        q = urllib.parse.urlencode({"cat": "M/Cycle+Car/Jeep", "expiry": "2024-10-15",
                                    "as_of": "2026-12-30", "years": 5})
        status, _, body = self.req("GET", "/api/calculate?" + q)
        self.assertEqual(status, 200)
        data = json.loads(body)["data"]
        self.assertEqual(data["fine_amount"], 7425)
        self.assertEqual(data["system_fee"], 15)
        self.assertEqual(data["total_fee"], 15620)

    def test_strict_params(self):
        bad = [
            "/api/calculate",
            "/api/calculate?cat=&expiry=2024-10-15",
            "/api/calculate?cat=Car/Jeep",  # missing expiry
            "/api/calculate?cat=Car/Jeep&expiry=2024-10-15&facilitator=banana",
            "/api/calculate?cat=Car/Jeep&expiry=2024-10-15&years=5.0",
            "/api/calculate?cat=Car/Jeep&expiry=2024-10-15&years=1&years=5",
            "/api/calculate?cat=Car/Jeep&expiry=2024-10-15&bogus=1",
            "/api/calculate?cat=Foo&expiry=2024-10-15",
            "/api/vehicle/register",
            "/api/vehicle/register?type=foo&cc=1300&value=1000",
            "/api/vehicle/register?type=car&cc=1300&value=4500000&filer=banana",
            "/api/vehicle/register?type=car&value=4500000",  # missing cc
            "/api/vehicle/transfer?type=car&cc=1300",  # missing age
            "/api/vehicle/transfer?type=car&cc=1300&age=2&biometric=banana",
            "/api/calculate/",
        ]
        for path in bad:
            with self.subTest(path=path):
                status, headers, body = self.req("GET", path)
                self.assertIn(status, (400, 404), path)
                self.assertIn("application/json", headers.get("Content-Type", ""))
                self.assertEqual(json.loads(body)["status"], "error")

    def test_duplicate_and_token_api(self):
        status, _, body = self.req("GET", "/api/duplicate?cat=Car%2FJeep")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["data"]["total_fee"], 645)
        status, _, body = self.req("GET", "/api/vehicle/token?type=motorcycle&cc=125")
        self.assertEqual(json.loads(body)["data"]["total_fee"], 0)
        q = urllib.parse.urlencode({"type": "car", "cc": 1300, "value": 4500000})
        status, _, body = self.req("GET", "/api/vehicle/token?" + q)
        self.assertEqual(json.loads(body)["data"]["total_fee"], 16215)
        for path in ("/api/duplicate", "/api/duplicate?cat=Foo",
                     "/api/vehicle/token?type=car", "/api/vehicle/token?type=car&cc=1300",
                     "/api/vehicle/token?type=rickshaw&cc=200"):
            status, _, body = self.req("GET", path)
            self.assertEqual(status, 400, path)

    def test_methods_405_json(self):
        for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
            status, _, body = self.req(method, "/api/calculate?cat=Car/Jeep&expiry=2024-10-15")
            self.assertEqual(status, 405, method)
            self.assertEqual(json.loads(body)["status"], "error")
        status, _, _ = self.req("HEAD", "/")
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
