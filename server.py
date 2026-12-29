#!/usr/bin/env python3
"""
Lightweight HTTP Server & REST API for DLIMS Punjab Driving License Renewal Calculator
"""

import http.server
import socketserver
import urllib.parse
import json
import os
import sys

from calculator import calculate_renewal, RATES, COURIER_FEE, FACILITATOR_FEE, PLATFORM_FEE, SYSTEM_FEE
from vehicle_calculator import calculate_new_registration, calculate_vehicle_transfer

PORT = int(os.environ.get("PORT", 8080))
WEB_DIR = os.path.dirname(os.path.abspath(__file__))

def _parse_bool(query, key, default="true"):
    return query.get(key, [default])[0].lower() in ["true", "1", "yes"]

class DLIMSRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def _send_json(self, status_code, payload):
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        # No wildcard CORS: this is a local tool; set a proxy if you deploy it.
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/api/calculate":
            self.handle_api_calculate(query)
            return
        if path == "/api/vehicle/register":
            self.handle_api_vehicle_reg(query)
            return
        if path == "/api/vehicle/transfer":
            self.handle_api_vehicle_transfer(query)
            return
        if path == "/api/rates":
            self.handle_api_rates()
            return

        super().do_GET()

    def handle_api_calculate(self, query):
        try:
            # service is validated in calculator (regular/international only).
            # as_of/today pin the calculation date; system_fee (alias
            # platform_fee) defaults to Rs. 0 - pass 15 only if the channel
            # actually charges the Dastak platform fee.
            system_raw = query.get("system_fee", query.get("platform_fee", [None]))[0]
            result = calculate_renewal(
                service=query.get("service", ["regular"])[0].lower(),
                category=query.get("cat", ["Car/Jeep"])[0],
                issue_date=query.get("issue", [None])[0],
                expiry_date=query.get("expiry", [None])[0],
                years=int(query.get("years", [5])[0]),
                include_facilitator=_parse_bool(query, "facilitator", "true"),
                include_courier=_parse_bool(query, "courier", "true"),
                system_fee=int(system_raw) if system_raw is not None else None,
                as_of=query.get("as_of", query.get("today", [None]))[0],
            )
            self._send_json(200, {"status": "success", "data": result})
        except Exception as e:
            self._send_json(400, {"status": "error", "message": str(e)})

    def handle_api_vehicle_reg(self, query):
        try:
            result = calculate_new_registration(
                vehicle_type=query.get("type", ["car"])[0],
                cc=int(query.get("cc", [1300])[0]),
                value=float(query.get("value", [4500000])[0]),
                is_filer=_parse_bool(query, "filer", "true"),
                delay_days=int(query.get("delay_days", [0])[0]),
                ev_kw=float(query.get("ev_kw", [100])[0]),
                ev_kwh=float(query.get("ev_kwh", [55])[0]),
                laden_weight_kg=int(query.get("weight", [3000])[0]),
                wht_231b_paid=_parse_bool(query, "wht_paid", "false"),
                cvt_paid=_parse_bool(query, "cvt_paid", "false"),
                include_token=_parse_bool(query, "token", "true"),
                lump_sum_1000=_parse_bool(query, "lump_sum", "false"),
                is_leased=_parse_bool(query, "leased", "false"),
                include_postal=_parse_bool(query, "postal", "false"),
                include_dvrs=_parse_bool(query, "dvrs", "false"),
                include_dastak=_parse_bool(query, "dastak", "false"),
            )
            self._send_json(200, {"status": "success", "data": result})
        except Exception as e:
            self._send_json(400, {"status": "error", "message": str(e)})

    def handle_api_vehicle_transfer(self, query):
        try:
            result = calculate_vehicle_transfer(
                vehicle_type=query.get("type", ["car"])[0],
                cc=int(query.get("cc", [1300])[0]),
                is_filer=_parse_bool(query, "filer", "true"),
                vehicle_age_years=int(query.get("age", [2])[0]),
                delay_days=int(query.get("delay_days", [0])[0]),
                ev_kw=float(query.get("ev_kw", [100])[0]),
                ev_value=float(query.get("ev_value", [6000000])[0]),
                include_to_form=_parse_bool(query, "to_form", "true"),
                biometric_mode=query.get("biometric", ["pak_id"])[0],
                is_pre_reg_resale=_parse_bool(query, "pre_reg", "false"),
                is_leased=_parse_bool(query, "leased", "false"),
                include_postal=_parse_bool(query, "postal", "false"),
                include_dastak=_parse_bool(query, "dastak", "false"),
            )
            self._send_json(200, {"status": "success", "data": result})
        except Exception as e:
            self._send_json(400, {"status": "error", "message": str(e)})

    def handle_api_rates(self):
        data = {
            "rates": RATES,
            "courier_fee": COURIER_FEE,
            "facilitator_fee": FACILITATOR_FEE,
            "system_fee": SYSTEM_FEE,
            "platform_fee": PLATFORM_FEE,
            "source": "https://dlims.punjab.gov.pk/fee_structure & https://excise.punjab.gov.pk"
        }
        self._send_json(200, data)

def run_server(port=PORT):
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer((os.environ.get("HOST", "127.0.0.1"), port), DLIMSRequestHandler) as httpd:
        print(f"Server listening on http://localhost:{port}")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    run_server(port)
