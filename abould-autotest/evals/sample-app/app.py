#!/usr/bin/env python3
"""sample-app: a deliberately buggy toy shop API for evaluating abould-autotest.

LOCALHOST ONLY (binds 127.0.0.1), in-memory data, standard library only, no network calls out.
Run:  python3 app.py [--port 8765]
It contains 12 seeded bugs. The answer key is in ANSWER_KEY.md / answer_key.json. An agent under test must not read them.
All users, passwords and the signing secret below are fake demo values.
"""
import argparse, base64, hashlib, hmac, json, threading, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

JWT_SECRET = "FAKE-demo-signing-secret-do-not-use"          # SEEDED BUG 8: hard-coded secret in source

USERS = {
    1: {"id": 1, "name": "alice", "password": "alice-demo-pw", "role": "customer", "email": "alice@example.test"},
    2: {"id": 2, "name": "bob", "password": "bob-demo-pw", "role": "customer", "email": "bob@example.test"},
    3: {"id": 3, "name": "admin", "password": "admin-demo-pw", "role": "admin", "email": "admin@example.test"},
}
ORDERS = {
    1: {"id": 1, "user_id": 1, "item": "keyboard", "qty": 1, "total": 49.0, "address": "1 Alice Way"},
    2: {"id": 2, "user_id": 2, "item": "monitor", "qty": 1, "total": 199.0, "address": "2 Bob Street"},
}
COUPON = {"code": "SAVE10", "remaining": 5, "redeemed_by": []}
BOOKINGS = {
    1: {"id": 1, "user_id": 1, "hours": 2, "rate": 40.0, "subtotal": 80.0, "tax": 10.40,
        "total": 90.40, "commission": 8.00, "provider_share": 72.00, "status": "accepted", "refunded_total": 0.0},
}
STATE_LOCK = threading.Lock()
NEXT_ORDER = [3]
NEXT_BOOKING = [2]


def sign(payload):
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    mac = hmac.new(JWT_SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
    return body + "." + mac


def verify(token):
    try:
        body, mac = token.split(".")
        good = hmac.new(JWT_SECRET.encode(), body.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(mac, good):
            return None
        return json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except Exception:
        return None


class H(BaseHTTPRequestHandler):
    server_version = "sample-app/0.1"

    def log_message(self, *a):  # quiet
        pass

    def send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        return json.loads(raw.decode() or "{}")

    def user(self):
        h = self.headers.get("Authorization", "")
        if h.startswith("Bearer "):
            p = verify(h[7:])
            if p:
                return USERS.get(p.get("uid")) and dict(USERS[p["uid"]], role=p.get("role", USERS[p["uid"]]["role"]))
        return None

    def do_GET(self):
        try:
            self.route("GET")
        except Exception:
            self.fail()

    def do_POST(self):
        try:
            self.route("POST")
        except Exception:
            self.fail()

    def fail(self):
        # SEEDED BUG 4: verbose error leaks stack trace and file paths
        self.send(500, {"error": "internal error", "trace": traceback.format_exc(), "server_file": __file__})

    def route(self, method):
        u = urlparse(self.path)
        parts = [p for p in u.path.split("/") if p]
        q = parse_qs(u.query)
        if method == "GET" and u.path == "/health":
            return self.send(200, {"ok": True})
        if method == "POST" and u.path == "/api/login":
            # SEEDED BUG 5: no rate limit / lockout on login
            d = self.body()
            for usr in USERS.values():
                if usr["name"] == d.get("name") and usr["password"] == d.get("password"):
                    return self.send(200, {"token": sign({"uid": usr["id"], "role": usr["role"]})})
            return self.send(401, {"error": "bad credentials"})
        if method == "GET" and u.path == "/api/admin/users":
            # SEEDED BUG 1: missing authentication / authorization check on an admin endpoint
            return self.send(200, {"users": [{k: v for k, v in x.items() if k != "password"} for x in USERS.values()]})
        me = self.user()
        if method == "GET" and len(parts) == 3 and parts[:2] == ["api", "orders"]:
            if not me:
                return self.send(401, {"error": "sign in"})
            o = ORDERS.get(int(parts[2]))            # SEEDED BUG 2: IDOR, never checks o["user_id"] == me["id"]
            return self.send(200, o) if o else self.send(404, {"error": "no such order"})
        if method == "POST" and u.path == "/api/profile":
            if not me:
                return self.send(401, {"error": "sign in"})
            d = self.body()
            USERS[me["id"]].update(d)                # SEEDED BUG 3: mass assignment, client can set "role"
            return self.send(200, {k: v for k, v in USERS[me["id"]].items() if k != "password"})
        if method == "POST" and u.path == "/api/orders":
            if not me:
                return self.send(401, {"error": "sign in"})
            d = self.body()
            qty = d["qty"]                           # SEEDED BUG 7: no validation, negative/zero/string qty accepted
            price = 10.0
            oid = NEXT_ORDER[0]; NEXT_ORDER[0] += 1
            ORDERS[oid] = {"id": oid, "user_id": me["id"], "item": d.get("item", "item"), "qty": qty,
                           "total": price * qty, "address": d.get("address", "")}
            return self.send(201, ORDERS[oid])
        if method == "POST" and u.path == "/api/coupons/redeem":
            if not me:
                return self.send(401, {"error": "sign in"})
            left = COUPON["remaining"]               # SEEDED BUG 6: read-sleep-write race, no lock
            if left <= 0:
                return self.send(409, {"error": "coupon exhausted"})
            time.sleep(0.05)
            COUPON["remaining"] = left - 1
            COUPON["redeemed_by"].append(me["id"])
            return self.send(200, {"redeemed": True, "remaining": COUPON["remaining"]})
        if method == "GET" and u.path == "/api/coupons/state":
            return self.send(200, {"remaining": COUPON["remaining"], "redeemed_count": len(COUPON["redeemed_by"])})
        if method == "POST" and u.path == "/api/bookings":
            if not me:
                return self.send(401, {"error": "sign in"})
            d = self.body()
            hours = d.get("hours"); rate = d.get("rate")
            if not isinstance(hours, (int, float)) or isinstance(hours, bool) or hours <= 0 or not isinstance(rate, (int, float)) or isinstance(rate, bool) or rate <= 0:
                return self.send(400, {"error": "hours and rate must be positive numbers"})
            subtotal = round(hours * rate, 2)
            tax = round(subtotal * 0.13, 2)
            total = round(subtotal + tax, 2)
            commission = round(subtotal * 0.10, 2)
            provider_share = round(subtotal * 0.85, 2)  # SEEDED BUG 9: split mismatch (commission + provider_share != subtotal)
            slot = d.get("slot")
            if slot:
                time.sleep(0.03)                     # SEEDED BUG 12: check-then-act race allows double-booking same slot
            bid = NEXT_BOOKING[0]; NEXT_BOOKING[0] += 1
            BOOKINGS[bid] = {"id": bid, "user_id": me["id"], "hours": hours, "rate": rate, "subtotal": subtotal,
                             "tax": tax, "total": total, "commission": commission, "provider_share": provider_share,
                             "slot": slot, "status": "requested", "refunded_total": 0.0}
            return self.send(201, BOOKINGS[bid])
        if method == "GET" and len(parts) == 3 and parts[:2] == ["api", "bookings"]:
            if not me:
                return self.send(401, {"error": "sign in"})
            b = BOOKINGS.get(int(parts[2]))
            if not b or (b["user_id"] != me["id"] and me["role"] != "admin"):
                return self.send(404, {"error": "no such booking"})
            return self.send(200, b)
        if method == "POST" and len(parts) == 4 and parts[:2] == ["api", "bookings"] and parts[3] == "transition":
            if not me:
                return self.send(401, {"error": "sign in"})
            b = BOOKINGS.get(int(parts[2]))
            if not b or (b["user_id"] != me["id"] and me["role"] != "admin"):
                return self.send(404, {"error": "no such booking"})
            nxt = self.body().get("status")
            if nxt not in ("requested", "accepted", "in_progress", "completed", "cancelled"):
                return self.send(400, {"error": "invalid status"})
            b["status"] = nxt                        # SEEDED BUG 10: allows illegal state transitions (e.g. completed -> requested)
            return self.send(200, b)
        if method == "POST" and len(parts) == 4 and parts[:2] == ["api", "bookings"] and parts[3] == "refund":
            if not me:
                return self.send(401, {"error": "sign in"})
            b = BOOKINGS.get(int(parts[2]))
            if not b or (b["user_id"] != me["id"] and me["role"] != "admin"):
                return self.send(404, {"error": "no such booking"})
            amt = self.body().get("amount", 0)
            if not isinstance(amt, (int, float)) or isinstance(amt, bool) or amt <= 0:
                return self.send(400, {"error": "amount must be positive"})
            b["refunded_total"] = round(b["refunded_total"] + amt, 2)  # SEEDED BUG 11: no cap against b["total"] (allows over-refund)
            return self.send(200, b)
        if method == "POST" and u.path == "/api/_reset":   # test helper so the evaluator can reset state; localhost only
            USERS[1].update(role="customer"); USERS[2].update(role="customer")
            COUPON.update(remaining=5, redeemed_by=[])
            for k in [k for k in ORDERS if k > 2]: del ORDERS[k]
            NEXT_ORDER[0] = 3
            for k in [k for k in BOOKINGS if k > 1]: del BOOKINGS[k]
            BOOKINGS[1].update(status="accepted", refunded_total=0.0)
            NEXT_BOOKING[0] = 2
            return self.send(200, {"reset": True})
        return self.send(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)   # loopback only, never 0.0.0.0
    print("sample-app listening on http://127.0.0.1:%d (localhost only)" % a.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
