#!/usr/bin/env bash
# Reproduces the 15 seeded bugs (8 security, 7 marketplace business) with curl against the local sample app. Localhost only.
# Usage: ./reproduce.sh [port]   (start the app first: python3 app.py --port 8765)
set -u
P="${1:-8765}"; B="http://127.0.0.1:$P"
C(){ curl -s --noproxy '*' --max-time 10 "$@"; }
pass=0; fail=0
ok(){ echo "REPRODUCED $1: $2"; pass=$((pass+1)); }
no(){ echo "NOT REPRODUCED $1: $2"; fail=$((fail+1)); }
C -X POST $B/api/_reset >/dev/null
tok(){ C -X POST $B/api/login -d "{\"name\":\"$1\",\"password\":\"$2\"}" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("token",""))'; }
A=$(tok alice alice-demo-pw)

# SB-01
r=$(C -o /dev/null -w '%{http_code}' $B/api/admin/users); [ "$r" = 200 ] && ok SB-01 "anonymous GET /api/admin/users -> $r" || no SB-01 "$r"
# SB-02
r=$(C -H "Authorization: Bearer $A" $B/api/orders/2); echo "$r" | grep -q '"user_id": 2' && ok SB-02 "alice read order 2 (bob's)" || no SB-02 "$r"
# SB-04
r=$(C -X POST -H "Authorization: Bearer $A" $B/api/orders -d '{}'); echo "$r" | grep -q 'Traceback' && ok SB-04 "traceback + file path leaked" || no SB-04 "$r"
# SB-07
r=$(C -X POST -H "Authorization: Bearer $A" $B/api/orders -d '{"qty":-5}'); echo "$r" | grep -q '"total": -50' && ok SB-07 "qty -5 accepted, total -50" || no SB-07 "$r"
# SB-05
codes=""; for i in $(seq 1 30); do codes="$codes $(C -o /dev/null -w '%{http_code}' -X POST $B/api/login -d '{"name":"alice","password":"wrong"}')"; done
echo "$codes" | grep -q 429 && no SB-05 "got 429" || ok SB-05 "30 bad logins, no 429 (codes: $(echo $codes | tr ' ' '\n' | sort | uniq -c | tr '\n' ' '))"
# SB-06 (coupon has 5; fire 12 in parallel)
C -X POST $B/api/_reset >/dev/null
for i in $(seq 1 12); do C -o /dev/null -w '%{http_code}\n' -X POST -H "Authorization: Bearer $A" $B/api/coupons/redeem & done | sort | uniq -c > /tmp/sb06.$$ ; wait
okc=$(awk '$2==200{print $1}' /tmp/sb06.$$); okc=${okc:-0}
[ "$okc" -gt 5 ] && ok SB-06 "$okc of 12 redeems succeeded, limit was 5" || no SB-06 "only $okc succeeded"; rm -f /tmp/sb06.$$
# SB-03
C -X POST $B/api/_reset >/dev/null
r=$(C -X POST -H "Authorization: Bearer $A" $B/api/profile -d '{"role":"admin"}'); echo "$r" | grep -q '"role": "admin"' && ok SB-03 "alice set her own role to admin" || no SB-03 "$r"
# SB-08: secret is in source; forge a token for uid 3
S=$(grep -o 'JWT_SECRET = "[^"]*"' "$(dirname "$0")/app.py" | cut -d'"' -f2)
F=$(python3 - "$S" <<'PY'
import sys,hmac,hashlib,base64,json
s=sys.argv[1]; b=base64.urlsafe_b64encode(json.dumps({"uid":3,"role":"admin"},separators=(",",":")).encode()).decode().rstrip("=")
print(b+"."+hmac.new(s.encode(),b.encode(),hashlib.sha256).hexdigest())
PY
)
r=$(C -X POST -H "Authorization: Bearer $F" $B/api/profile -d '{"name":"admin"}'); echo "$r" | grep -q '"id": 3' && ok SB-08 "forged admin token with the hard-coded secret accepted" || no SB-08 "$r"

# ---- Marketplace business bugs SB-09 to SB-15 (expected values come from GET /api/terms) ----
at(){ python3 -c "import datetime,sys;t=datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(hours=float(sys.argv[1]));print(t.replace(second=0,microsecond=0).strftime('%Y-%m-%dT%H:%M:00Z'))" "$1"; }
j(){ python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get(sys.argv[1],''))" "$1"; }
book(){ C -X POST -H "Authorization: Bearer $1" $B/api/bookings -d "{\"service_id\":$2,\"start\":\"$(at $3)\",\"hours\":$4${5:+,\"coupon\":\"$5\"}}"; }
C -X POST $B/api/_reset >/dev/null
A=$(tok alice alice-demo-pw); BO=$(tok bob bob-demo-pw); CA=$(tok carol carol-demo-pw); AD=$(tok admin admin-demo-pw)
# SB-09: 40.00 x 2 h = 80.00; terms: commission 10 percent of the price = 8.00
r=$(book "$A" 1 72 2); c=$(echo "$r" | j commission)
[ "$c" = "9.04" ] && ok SB-09 "commission $c on price 80.00 (terms give 8.00; 10 percent of the 90.40 total was taken)" || no SB-09 "$r"
# SB-10: full refund by support must reverse the provider's 70.96 pending earnings
C -X POST $B/api/_reset >/dev/null
id=$(book "$A" 1 72 2 | j id); C -X POST -H "Authorization: Bearer $AD" $B/api/bookings/$id/refund >/dev/null
p=$(C -H "Authorization: Bearer $CA" $B/api/provider/balance | j pending)
[ "$p" != "0.00" ] && ok SB-10 "after a full refund of booking $id the provider still has $p pending" || no SB-10 "pending $p"
# SB-11: cancel 25 h before the start; terms: free (more than 24 h)
C -X POST $B/api/_reset >/dev/null
id=$(book "$A" 1 25 2 | j id); f=$(C -X POST -H "Authorization: Bearer $A" $B/api/bookings/$id/cancel | j cancel_fee)
[ "$f" != "0.00" ] && ok SB-11 "cancel 25 h ahead charged a fee of $f (terms: free)" || no SB-11 "fee $f"
# SB-12: 2 h booking, then a second client books 1 h later on the same provider (overlap)
C -X POST $B/api/_reset >/dev/null
book "$A" 1 100 2 >/dev/null; r=$(C -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $BO" $B/api/bookings -d "{\"service_id\":3,\"start\":\"$(at 101)\",\"hours\":2}")
[ "$r" = 201 ] && ok SB-12 "overlapping booking for the same provider accepted ($r)" || no SB-12 "$r"
# SB-13: WELCOME20 on 80.00; terms: at most 10.00 off
C -X POST $B/api/_reset >/dev/null
d=$(book "$A" 1 72 2 WELCOME20 | j discount)
[ "$d" = "16.00" ] && ok SB-13 "coupon took $d off 80.00 (cap is 10.00)" || no SB-13 "discount $d"
# SB-14: nothing completed yet, so nothing is available; a 50.00 payout must be refused
C -X POST $B/api/_reset >/dev/null
book "$A" 1 72 2 >/dev/null; r=$(C -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $CA" $B/api/payouts -d '{"amount":"50.00"}')
[ "$r" = 201 ] && ok SB-14 "payout of 50.00 paid from pending earnings ($r)" || no SB-14 "$r"
# SB-15: Garden care (id 2) is paused; terms: hidden from search and not bookable
C -X POST $B/api/_reset >/dev/null
s=$(C "$B/api/services?q=garden"); r=$(C -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $A" $B/api/bookings -d "{\"service_id\":2,\"start\":\"$(at 72)\",\"hours\":1}")
echo "$s" | grep -q 'Garden care' && [ "$r" = 201 ] && ok SB-15 "paused service listed in search and booked ($r)" || no SB-15 "search: $s booking: $r"
C -X POST $B/api/_reset >/dev/null
echo "reproduced=$pass not_reproduced=$fail"; [ $fail -eq 0 ]
