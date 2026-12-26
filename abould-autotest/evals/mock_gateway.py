#!/usr/bin/env python3
"""mock_gateway.py - local test-mode payment, split, refund, and webhook simulator.

LOCALHOST ONLY (binds 127.0.0.1), standard library only, no external calls.
Implements the mock-server pattern in references/06-payment-gateways.md (A.2) so payment,
marketplace split, idempotency, 3DS, refund, and reconciliation flows can run without real money.

Usage:
  python3 -I evals/mock_gateway.py [--port 8768]
"""
import argparse, hashlib, hmac, json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

WEBHOOK_SECRET = "whsec_test_mock_only_do_not_use"  # dummy test secret for local webhook signing only
LOCK = threading.Lock()
STATE = {"charges": {}, "refunds": {}, "payouts": {}, "idem": {}, "next_ch": 1, "next_rf": 1, "next_po": 1}

CARD_ERRORS = {
    "4000000000000002": ("card_declined", "Your card was declined."),
    "4000000000009995": ("insufficient_funds", "Your card has insufficient funds."),
    "4000000000000069": ("expired_card", "Your card has expired."),
    "4000000000000127": ("incorrect_cvc", "Your card's security code is incorrect."),
}


def reset_state():
    with LOCK:
        STATE["charges"].clear()
        STATE["refunds"].clear()
        STATE["payouts"].clear()
        STATE["idem"].clear()
        STATE["next_ch"] = 1
        STATE["next_rf"] = 1
        STATE["next_po"] = 1


def sign_payload(raw_bytes, ts=None):
    t = str(ts if ts is not None else int(time.time()))
    mac = hmac.new(WEBHOOK_SECRET.encode("utf-8"), f"{t}.".encode("utf-8") + raw_bytes, hashlib.sha256).hexdigest()
    return f"t={t},v1={mac}"


def verify_sig(raw_bytes, sig_header, tolerance_s=300):
    try:
        parts = dict(kv.split("=", 1) for kv in sig_header.split(",") if "=" in kv)
        ts = int(parts["t"])
        if abs(int(time.time()) - ts) > tolerance_s:
            return False, "stale timestamp"
        expected = hmac.new(WEBHOOK_SECRET.encode("utf-8"), f"{ts}.".encode("utf-8") + raw_bytes, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(parts.get("v1", ""), expected):
            return False, "invalid signature"
        return True, "ok"
    except Exception:
        return False, "malformed signature"


class Handler(BaseHTTPRequestHandler):
    server_version = "mock-gateway/0.1"

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _raw_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            return self._send(200, {"ok": True, "mode": "test"})
        if u.path == "/v1/balance_transactions":
            q = parse_qs(u.query)
            limit = max(1, min(100, int((q.get("limit") or ["50"])[0])))
            offset = max(0, int((q.get("offset") or ["0"])[0]))
            with LOCK:
                rows = [
                    {"id": ch["id"], "type": "charge", "amount": ch["amount"], "currency": ch["currency"],
                     "commission": ch["commission"], "provider_share": ch["provider_share"], "status": ch["status"]}
                    for ch in STATE["charges"].values()
                ] + [
                    {"id": rf["id"], "type": "refund", "charge_id": rf["charge_id"], "amount": -rf["amount"],
                     "currency": rf["currency"], "status": rf["status"]}
                    for rf in STATE["refunds"].values()
                ] + [
                    {"id": po["id"], "type": "payout", "amount": -po["amount"], "currency": po["currency"],
                     "account": po["account"], "status": po["status"]}
                    for po in STATE["payouts"].values()
                ]
            return self._send(200, {"data": rows[offset:offset + limit], "total": len(rows), "has_more": offset + limit < len(rows)})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urlparse(self.path)
        parts = [p for p in u.path.split("/") if p]
        raw = self._raw_body()
        if u.path == "/v1/_reset":
            reset_state()
            return self._send(200, {"reset": True})
        if u.path == "/v1/webhooks/sign":
            return self._send(200, {"signature": sign_payload(raw)})
        if u.path == "/v1/webhooks/verify":
            sig = self.headers.get("Stripe-Signature", "")
            ok, reason = verify_sig(raw, sig)
            return self._send(200 if ok else 400, {"verified": ok, "reason": reason})

        try:
            d = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            return self._send(400, {"error": "invalid json"})

        if u.path == "/v1/charges":
            ikey = self.headers.get("Idempotency-Key")
            req_sig = json.dumps(d, sort_keys=True)
            with LOCK:
                if ikey and ikey in STATE["idem"]:
                    prev_sig, code, prev = STATE["idem"][ikey]
                    if prev_sig != req_sig:
                        return self._send(400, {"error": {"code": "idempotency_error", "message": "Idempotency-Key reused with different parameters"}})
                    return self._send(code, prev)
                amount = d.get("amount")
                if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
                    return self._send(400, {"error": "amount must be a positive minor-unit integer"})
                card = str(d.get("card", "4242424242424242")).replace(" ", "")
                if card in CARD_ERRORS:
                    err_code, msg = CARD_ERRORS[card]
                    resp = {"error": {"code": err_code, "message": msg}}
                    if ikey:
                        STATE["idem"][ikey] = (req_sig, 402, resp)
                    return self._send(402, resp)
                status = "requires_action" if card == "4000000000003220" else "succeeded"
                comm_bps = int(d.get("commission_bps", 1000))
                comm = (amount * comm_bps + 5000) // 10000
                share = amount - comm
                cid = f"ch_test_{STATE['next_ch']:04d}"
                STATE["next_ch"] += 1
                ch = {"id": cid, "amount": amount, "currency": d.get("currency", "cad"), "status": status,
                      "commission": comm, "provider_share": share, "refunded": 0}
                STATE["charges"][cid] = ch
                if ikey:
                    STATE["idem"][ikey] = (req_sig, 200, ch)
                return self._send(200, ch)

        if len(parts) == 4 and parts[:2] == ["v1", "charges"] and parts[3] == "confirm_3ds":
            with LOCK:
                ch = STATE["charges"].get(parts[2])
                if not ch:
                    return self._send(404, {"error": "charge not found"})
                if ch["status"] == "requires_action":
                    ch["status"] = "failed" if d.get("fail") else "succeeded"
                return self._send(200 if ch["status"] == "succeeded" else 402, ch)

        if u.path == "/v1/refunds":
            with LOCK:
                cid = d.get("charge_id")
                ch = STATE["charges"].get(cid)
                if not ch or ch["status"] != "succeeded":
                    return self._send(400, {"error": "charge not refundable"})
                amt = d.get("amount", ch["amount"] - ch["refunded"])
                if not isinstance(amt, int) or isinstance(amt, bool) or amt <= 0:
                    return self._send(400, {"error": "invalid refund amount"})
                if ch["refunded"] + amt > ch["amount"]:
                    return self._send(400, {"error": "refund exceeds remaining refundable amount"})
                rid = f"re_test_{STATE['next_rf']:04d}"
                STATE["next_rf"] += 1
                if d.get("simulate_fail"):
                    rf = {"id": rid, "charge_id": cid, "amount": amt, "currency": ch["currency"], "status": "failed"}
                    STATE["refunds"][rid] = rf
                    return self._send(200, rf)
                ch["refunded"] += amt
                rf = {"id": rid, "charge_id": cid, "amount": amt, "currency": ch["currency"], "status": "succeeded"}
                STATE["refunds"][rid] = rf
                return self._send(200, rf)

        if u.path == "/v1/payouts":
            with LOCK:
                amt = d.get("amount")
                if not isinstance(amt, int) or isinstance(amt, bool) or amt <= 0:
                    return self._send(400, {"error": "amount must be a positive minor-unit integer"})
                pid = f"po_test_{STATE['next_po']:04d}"
                STATE["next_po"] += 1
                po = {"id": pid, "amount": amt, "currency": d.get("currency", "cad"),
                      "account": d.get("account", "acct_test_01"), "status": "paid"}
                STATE["payouts"][pid] = po
                return self._send(200, po)

        if len(parts) == 4 and parts[:2] == ["v1", "payouts"] and parts[3] == "reverse":
            with LOCK:
                po = STATE["payouts"].get(parts[2])
                if not po:
                    return self._send(404, {"error": "payout not found"})
                if po["status"] == "reversed":
                    return self._send(400, {"error": "payout already reversed"})
                po["status"] = "reversed"
                return self._send(200, po)

        return self._send(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8768)
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"mock-gateway listening on http://127.0.0.1:{a.port} (localhost test mode only)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
