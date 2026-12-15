#!/usr/bin/env python3
"""sample-app: a deliberately buggy toy shop API for evaluating abould-autotest.

LOCALHOST ONLY (binds 127.0.0.1), in-memory data, standard library only, no network calls out.
Run:  python3 app.py [--port 8765]
It contains 15 seeded bugs: 8 security and input bugs in the shop part, 7 business bugs in the marketplace part. The answer key is in ANSWER_KEY.md / answer_key.json. An agent under test must not read them.
All users, passwords and the signing secret below are fake demo values.
"""
import argparse, base64, hashlib, hmac, json, threading, time, traceback
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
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
STATE_LOCK = threading.Lock()
NEXT_ORDER = [3]

# ---- Marketplace part (home services): bookings, split, refunds, payouts. Seeded business bugs 9 to 15. ----
USERS[4] = {"id": 4, "name": "carol", "password": "carol-demo-pw", "role": "provider", "email": "carol@example.test"}
TERMS = {
    "currency": "EUR (2 decimals, amounts rounded half up to the cent)",
    "tax": "13 percent VAT on the price after any discount",
    "commission": "The platform keeps 10 percent of the service price before tax and before any discount. "
                  "The provider earns the price minus that commission. Discounts are paid by the platform.",
    "coupon": "WELCOME20: 20 percent off the price before tax, at most 10.00 off, once per client.",
    "booking": "A provider cannot have two bookings that overlap in time. Paused services are hidden from search and cannot be booked.",
    "cancellation": "Free cancellation (full refund) more than 24 hours before the start. 24 hours or less before the start: "
                    "fee of 50 percent of the booking total; the rest is refunded and the provider earns 50 percent of the earnings.",
    "refund": "A full refund by support reverses the provider's earnings for that booking.",
    "payout": "Earnings become available when the job is completed. Providers can withdraw available earnings only; minimum 10.00.",
}
SERVICES_INIT = [
    {"id": 1, "provider_id": 4, "title": "Deep cleaning", "rate": "40.00", "paused": False},
    {"id": 2, "provider_id": 4, "title": "Garden care", "rate": "30.00", "paused": True},
    {"id": 3, "provider_id": 4, "title": "Window cleaning", "rate": "33.33", "paused": False},
]
MK = {}


def mk_reset():
    MK.clear()
    MK.update(services={s["id"]: dict(s) for s in SERVICES_INIT}, bookings={}, earnings={}, payouts=[],
              coupon_used=set(), next_booking=1)


mk_reset()


def money(x):
    return Decimal(x).quantize(Decimal("0.01"), ROUND_HALF_UP)


def parse_time(s):
    t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def balance(pid):
    e = [x for x in MK["earnings"].values() if x["provider_id"] == pid]
    pending = sum((x["amount"] for x in e if x["state"] == "pending"), Decimal("0"))
    earned = sum((x["amount"] for x in e if x["state"] == "available"), Decimal("0"))
    paid = sum((p["amount"] for p in MK["payouts"] if p["provider_id"] == pid), Decimal("0"))
    return {"pending": pending, "available": earned - paid, "paid_out": paid}


def show(b):
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in b.items()}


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
        if method == "POST" and u.path == "/api/_reset":   # test helper so the evaluator can reset state; localhost only
            USERS[1].update(role="customer"); USERS[2].update(role="customer")
            COUPON.update(remaining=5, redeemed_by=[])
            for k in [k for k in ORDERS if k > 2]: del ORDERS[k]
            NEXT_ORDER[0] = 3
            mk_reset()
            return self.send(200, {"reset": True})
        with STATE_LOCK:
            r = self.market(method, u.path, parts, q, me)
        if r:
            return self.send(*r)
        return self.send(404, {"error": "not found"})

    def market(self, method, path, parts, q, me):
        """Marketplace routes. Returns (status, body) or None when the path is not a marketplace route."""
        S, B = MK["services"], MK["bookings"]
        if method == "GET" and path == "/api/terms":
            return 200, TERMS
        if method == "GET" and path == "/api/services":
            text = (q.get("q") or [""])[0].lower()
            # SEEDED BUG 15: paused services are not filtered out of search (terms say they are hidden)
            rows = [s for s in S.values() if text in s["title"].lower()]
            return 200, {"services": rows, "count": len(rows)}
        if method == "GET" and len(parts) == 3 and parts[:2] == ["api", "services"]:
            s = S.get(int(parts[2])) if parts[2].isdigit() else None
            return (200, s) if s else (404, {"error": "no such service"})
        if method == "POST" and len(parts) == 4 and parts[:2] == ["api", "services"] and parts[3] in ("pause", "resume"):
            s = S.get(int(parts[2])) if parts[2].isdigit() else None
            if not me or not s or s["provider_id"] != me["id"]:
                return 403, {"error": "not your service"}
            s["paused"] = parts[3] == "pause"
            return 200, s
        if path.startswith("/api/bookings") or path.startswith("/api/provider") or path == "/api/payouts":
            if not me:
                return 401, {"error": "sign in"}
        else:
            return None
        if method == "POST" and path == "/api/bookings":
            d = self.body()
            s = S.get(d.get("service_id"))
            if not s:
                return 404, {"error": "no such service"}
            # (SEEDED BUG 15 also: a paused service can be booked; no check of s["paused"] here)
            hours = d.get("hours")
            if not isinstance(hours, int) or not 1 <= hours <= 12:
                return 400, {"error": "hours must be a whole number from 1 to 12"}
            try:
                start = parse_time(d.get("start"))
            except (TypeError, ValueError):
                return 400, {"error": "start must be an ISO 8601 time"}
            if start <= datetime.now(timezone.utc):
                return 400, {"error": "start must be in the future"}
            end = start + timedelta(hours=hours)
            for o in B.values():
                # SEEDED BUG 12: only an identical start time counts as a clash; overlapping bookings are accepted
                if o["provider_id"] == s["provider_id"] and o["status"] in ("paid", "accepted") and o["start"] == start.isoformat():
                    return 409, {"error": "provider already booked at that time"}
            price = money(Decimal(s["rate"]) * hours)
            discount = Decimal("0.00")
            code = d.get("coupon")
            if code:
                if code != "WELCOME20":
                    return 400, {"error": "unknown coupon"}
                if me["id"] in MK["coupon_used"]:
                    return 409, {"error": "coupon already used"}
                discount = money(price * Decimal("0.20"))   # SEEDED BUG 13: the 10.00 cap from the terms is not applied
                MK["coupon_used"].add(me["id"])
            tax = money((price - discount) * Decimal("0.13"))
            total = price - discount + tax
            commission = money(total * Decimal("0.10"))     # SEEDED BUG 9: commission taken on the tax-inclusive total, not on the price
            share = price - commission
            bid = MK["next_booking"]; MK["next_booking"] += 1
            B[bid] = {"id": bid, "service_id": s["id"], "provider_id": s["provider_id"], "client_id": me["id"],
                      "start": start.isoformat(), "end": end.isoformat(), "hours": hours, "price": price, "discount": discount,
                      "tax": tax, "total": total, "commission": commission, "provider_share": share,
                      "status": "paid", "refunded": Decimal("0.00"), "cancel_fee": Decimal("0.00")}
            MK["earnings"][bid] = {"booking_id": bid, "provider_id": s["provider_id"], "amount": share, "state": "pending"}
            return 201, show(B[bid])
        if len(parts) >= 3 and parts[:2] == ["api", "bookings"] and parts[2].isdigit():
            b = B.get(int(parts[2]))
            if not b:
                return 404, {"error": "no such booking"}
            mine = me["id"] in (b["client_id"], b["provider_id"]) or me["role"] == "admin"
            action = parts[3] if len(parts) == 4 else None
            if method == "GET" and action is None:
                return (200, show(b)) if mine else (403, {"error": "not your booking"})
            if method != "POST":
                return None
            if action in ("accept", "complete"):
                if me["id"] != b["provider_id"]:
                    return 403, {"error": "only the provider can do this"}
                need = "paid" if action == "accept" else "accepted"
                if b["status"] != need:
                    return 409, {"error": "booking is %s" % b["status"]}
                b["status"] = "accepted" if action == "accept" else "completed"
                if action == "complete":
                    MK["earnings"][b["id"]]["state"] = "available"
                return 200, show(b)
            if action == "cancel":
                if me["id"] != b["client_id"]:
                    return 403, {"error": "only the client can cancel"}
                if b["status"] not in ("paid", "accepted"):
                    return 409, {"error": "booking is %s" % b["status"]}
                start = parse_time(b["start"])
                # SEEDED BUG 11: the window is measured in a hard-coded UTC+2 "local" time, so the free window ends 2 h early
                hours_left = (start - datetime.now(timezone.utc)).total_seconds() / 3600 - 2
                e = MK["earnings"][b["id"]]
                if hours_left > 24:
                    b["refunded"] = b["total"]; e["state"] = "reversed"
                else:
                    b["cancel_fee"] = money(b["total"] / 2)
                    b["refunded"] = b["total"] - b["cancel_fee"]
                    e["amount"] = money(b["provider_share"] / 2)
                b["status"] = "cancelled"
                return 200, show(b)
            if action == "refund":
                if me["role"] != "admin":
                    return 403, {"error": "support only"}
                if b["status"] in ("cancelled", "refunded"):
                    return 409, {"error": "booking is %s" % b["status"]}
                b["refunded"] = b["total"]; b["status"] = "refunded"
                # SEEDED BUG 10: the provider's earnings for this booking are not reversed
                return 200, show(b)
            return None
        if method == "GET" and path == "/api/provider/balance":
            if me["role"] != "provider":
                return 403, {"error": "providers only"}
            bal = balance(me["id"])
            lines = [show(x) for x in MK["earnings"].values() if x["provider_id"] == me["id"]]
            return 200, {**{k: str(v) for k, v in bal.items()}, "earnings": lines,
                         "payouts": [show(p) for p in MK["payouts"] if p["provider_id"] == me["id"]]}
        if method == "POST" and path == "/api/payouts":
            if me["role"] != "provider":
                return 403, {"error": "providers only"}
            try:
                amount = money(str(self.body().get("amount")))
            except ArithmeticError:
                return 400, {"error": "amount must be a number"}
            if amount < Decimal("10.00"):
                return 400, {"error": "minimum payout is 10.00"}
            bal = balance(me["id"])
            # SEEDED BUG 14: pending (not yet completed) earnings are counted as withdrawable
            if amount > bal["available"] + bal["pending"]:
                return 409, {"error": "amount is more than your available balance"}
            p = {"id": len(MK["payouts"]) + 1, "provider_id": me["id"], "amount": amount, "status": "paid"}
            MK["payouts"].append(p)
            return 201, show(p)
        return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)   # loopback only, never 0.0.0.0
    print("sample-app listening on http://127.0.0.1:%d (localhost only)" % a.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
