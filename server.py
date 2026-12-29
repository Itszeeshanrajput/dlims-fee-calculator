#!/usr/bin/env python3
"""
Lightweight HTTP server & JSON API for the DLIMS fee estimator.
Static files are allowlisted (no source/.git/tests/listings are served).
API params are strict: required params must be present, blank/duplicate/
unknown params and non-boolean booleans are 400 JSON errors - the API never
silently invents a quote. Unofficial estimate; verify before paying.
"""

import http.server
import json
import math
import os
import re
import sys
import urllib.parse

from calculator import calculate_renewal, calculate_duplicate, RATES, COURIER_FEE, FACILITATOR_FEE, PLATFORM_FEE, SYSTEM_FEE
from vehicle_calculator import calculate_new_registration, calculate_vehicle_transfer, calculate_token_renewal

WEB_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/dlims_fee_data.json": ("dlims_fee_data.json", "application/json"),
    "/manifest.json": ("manifest.json", "application/manifest+json"),
    "/icon.svg": ("icon.svg", "image/svg+xml"),
    "/sw.js": ("sw.js", "text/javascript; charset=utf-8"),
}
API_PATHS = {"/api/calculate", "/api/duplicate", "/api/vehicle/register",
             "/api/vehicle/transfer", "/api/vehicle/token", "/api/rates"}


class BadRequest(ValueError):
    pass


def _params(query_string, allowed, required=()):
    raw = urllib.parse.parse_qs(query_string, keep_blank_values=True)
    for key, values in raw.items():
        if key not in allowed:
            raise BadRequest(f"unknown parameter: {key}")
        if len(values) > 1:
            raise BadRequest(f"duplicate parameter: {key}")
        if values[0] == "":
            raise BadRequest(f"blank parameter: {key}")
    for key in required:
        if key not in raw:
            raise BadRequest(f"missing required parameter: {key}")
    return {k: v[0] for k, v in raw.items()}


def _bool(p, key, default):
    if key not in p:
        return default
    v = p[key].lower()
    if v in ("true", "1", "yes"):
        return True
    if v in ("false", "0", "no"):
        return False
    raise BadRequest(f"parameter {key} must be true or false")


_INT_RE = re.compile(r"^-?\d+$")


def _int(p, key, default=None):
    if key not in p:
        return default
    if not _INT_RE.match(p[key]):
        raise BadRequest(f"parameter {key} must be a whole number")
    return int(p[key])


def _num(p, key, default=None):
    if key not in p:
        return default
    try:
        v = float(p[key])
    except ValueError:
        raise BadRequest(f"parameter {key} must be a number") from None
    if not math.isfinite(v):
        raise BadRequest(f"parameter {key} must be a finite number")
    return v


class DLIMSRequestHandler(http.server.BaseHTTPRequestHandler):
    server_version = "DLIMSEstimator/2.0"
    timeout = 30

    def log_message(self, fmt, *args):  # keep console quiet-ish
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _headers(self, status, content_type, length):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

    def _send_json(self, status, payload):
        body = json.dumps(payload, indent=2).encode("utf-8")
        self._headers(status, "application/json", len(body))
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status, message):
        self._send_json(status, {"status": "error", "message": message})

    def _static(self, path, head_only=False):
        filename, content_type = STATIC_FILES[path]
        try:
            with open(os.path.join(WEB_DIR, filename), "rb") as f:
                body = f.read()
        except OSError:
            return self._error(404, "not found")
        self._headers(200, content_type, len(body))
        if not head_only:
            self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            if path == "/api/calculate":
                return self._api_calculate(parsed.query)
            if path == "/api/duplicate":
                return self._api_duplicate(parsed.query)
            if path == "/api/vehicle/token":
                return self._api_vehicle_token(parsed.query)
            if path == "/api/vehicle/register":
                return self._api_vehicle_reg(parsed.query)
            if path == "/api/vehicle/transfer":
                return self._api_vehicle_transfer(parsed.query)
            if path == "/api/rates":
                _params(parsed.query, allowed=set())
                return self._send_json(200, {
                    "rates": RATES, "courier_fee": COURIER_FEE,
                    "facilitator_fee": FACILITATOR_FEE, "system_fee": SYSTEM_FEE,
                    "platform_fee": PLATFORM_FEE,
                    "source": "https://dlims.punjab.gov.pk/fee_structure",
                    "disclaimer": "Unofficial estimate - verify before paying."})
            if path in STATIC_FILES:
                if parsed.query:
                    pass  # query on static page = shareable state, handled client-side
                return self._static(path)
            return self._error(404, "not found")
        except BadRequest as e:
            return self._error(400, str(e))
        except ValueError as e:
            return self._error(400, str(e))
        except Exception:  # never leak internals
            return self._error(500, "internal error")

    def do_HEAD(self):
        path = urllib.parse.urlparse(self.path).path
        if path in STATIC_FILES:
            return self._static(path, head_only=True)
        return self._error(405, "method not allowed")

    def _method_not_allowed(self):
        self._error(405, "method not allowed")

    do_POST = _method_not_allowed
    do_PUT = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_PATCH = _method_not_allowed
    do_OPTIONS = _method_not_allowed

    def _api_calculate(self, query):
        p = _params(query,
                    allowed={"service", "cat", "issue", "expiry", "years", "facilitator",
                             "courier", "duplicate", "system_fee", "platform_fee",
                             "as_of", "today"},
                    required={"cat", "expiry"})
        if "system_fee" in p and "platform_fee" in p:
            raise BadRequest("pass only one of system_fee / platform_fee")
        if "as_of" in p and "today" in p:
            raise BadRequest("pass only one of as_of / today")
        result = calculate_renewal(
            service=p.get("service", "regular"),
            category=p["cat"],
            issue_date=p.get("issue"),
            expiry_date=p["expiry"],
            years=_int(p, "years", 5),
            include_facilitator=_bool(p, "facilitator", True),
            include_courier=_bool(p, "courier", True),
            include_duplicate=_bool(p, "duplicate", False),
            system_fee=_int(p, "system_fee", _int(p, "platform_fee", None)),
            as_of=p.get("as_of", p.get("today")),
        )
        self._send_json(200, {"status": "success", "data": result})

    def _api_vehicle_reg(self, query):
        p = _params(query,
                    allowed={"type", "cc", "value", "filer", "delay_days", "ev_kw",
                             "ev_kwh", "weight", "wht_paid", "cvt_paid", "token",
                             "lump_sum", "leased", "postal", "dvrs", "dastak", "platform"},
                    required={"type"})
        vtype = p["type"]
        if vtype in ("car", "motorcycle"):
            for k in ("cc", "value"):
                if k not in p:
                    raise BadRequest(f"missing required parameter: {k}")
        elif vtype in ("ev_car", "ev_bike"):
            for k in ("ev_kw", "value"):
                if k not in p:
                    raise BadRequest(f"missing required parameter: {k}")
        elif vtype == "commercial":
            for k in ("weight", "value"):
                if k not in p:
                    raise BadRequest(f"missing required parameter: {k}")
        elif vtype in ("rickshaw", "tractor_agri", "tractor_com"):
            if "value" not in p:
                raise BadRequest("missing required parameter: value")
        result = calculate_new_registration(
            vehicle_type=vtype,
            cc=_int(p, "cc", 0),
            value=_num(p, "value", 0),
            is_filer=_bool(p, "filer", True),
            delay_days=_int(p, "delay_days", 0),
            ev_kw=_num(p, "ev_kw", 100),
            ev_kwh=_num(p, "ev_kwh", 55),
            laden_weight_kg=_int(p, "weight", 3000),
            wht_231b_paid=_bool(p, "wht_paid", False),
            cvt_paid=_bool(p, "cvt_paid", False),
            include_token=_bool(p, "token", True),
            lump_sum_1000=_bool(p, "lump_sum", False),
            is_leased=_bool(p, "leased", False),
            include_postal=_bool(p, "postal", False),
            include_dvrs=_bool(p, "dvrs", False),
            include_dastak=_bool(p, "dastak", False),
            include_platform=_bool(p, "platform", True),
        )
        self._send_json(200, {"status": "success", "data": result})

    def _api_vehicle_transfer(self, query):
        p = _params(query,
                    allowed={"type", "cc", "filer", "age", "delay_days", "ev_kw",
                             "ev_value", "to_form", "biometric", "pre_reg", "leased",
                             "postal", "dastak", "platform", "value", "cvt",
                             "duplicate_reg"},
                    required={"type", "age"})
        vtype = p["type"]
        if vtype in ("car", "motorcycle", "htv_ltv") and "cc" not in p:
            raise BadRequest("missing required parameter: cc")
        if vtype == "ev_car":
            for k in ("ev_kw", "ev_value"):
                if k not in p:
                    raise BadRequest(f"missing required parameter: {k}")
        result = calculate_vehicle_transfer(
            vehicle_type=vtype,
            cc=_int(p, "cc", 0),
            is_filer=_bool(p, "filer", True),
            vehicle_age_years=_int(p, "age"),
            delay_days=_int(p, "delay_days", 0),
            ev_kw=_num(p, "ev_kw", 100),
            ev_value=_num(p, "ev_value", 0),
            include_to_form=_bool(p, "to_form", True),
            biometric_mode=p.get("biometric", "pak_id"),
            is_pre_reg_resale=_bool(p, "pre_reg", False),
            is_leased=_bool(p, "leased", False),
            include_postal=_bool(p, "postal", False),
            include_dastak=_bool(p, "dastak", False),
            include_platform=_bool(p, "platform", True),
            vehicle_value=_num(p, "value", 0),
            include_cvt=_bool(p, "cvt", False),
            include_duplicate_reg=_bool(p, "duplicate_reg", False),
        )
        self._send_json(200, {"status": "success", "data": result})

    def _api_duplicate(self, query):
        p = _params(query,
                    allowed={"cat", "courier", "facilitator", "system_fee"},
                    required={"cat"})
        result = calculate_duplicate(
            category=p["cat"],
            include_courier=_bool(p, "courier", True),
            include_facilitator=_bool(p, "facilitator", False),
            system_fee=_int(p, "system_fee", None),
        )
        self._send_json(200, {"status": "success", "data": result})

    def _api_vehicle_token(self, query):
        p = _params(query,
                    allowed={"type", "cc", "value", "filer", "years_due",
                             "lifetime_unpaid", "rebate", "dastak", "platform"},
                    required={"type", "cc"})
        result = calculate_token_renewal(
            vehicle_type=p["type"],
            cc=_int(p, "cc"),
            value=_num(p, "value", 0),
            is_filer=_bool(p, "filer", True),
            years_due=_int(p, "years_due", 1),
            lifetime_unpaid=_bool(p, "lifetime_unpaid", False),
            apply_rebate=_bool(p, "rebate", False),
            include_dastak=_bool(p, "dastak", False),
            include_platform=_bool(p, "platform", True),
        )
        self._send_json(200, {"status": "success", "data": result})


def run_server(port, host=None):
    host = host or os.environ.get("HOST", "127.0.0.1")
    server = http.server.ThreadingHTTPServer((host, port), DLIMSRequestHandler)
    server.daemon_threads = True
    print(f"Server listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def _port(value):
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise SystemExit(f"error: invalid port {value!r}") from None
    if not 1 <= port <= 65535:
        raise SystemExit("error: port must be 1-65535")
    return port


if __name__ == "__main__":
    run_server(_port(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PORT", 8080)))
