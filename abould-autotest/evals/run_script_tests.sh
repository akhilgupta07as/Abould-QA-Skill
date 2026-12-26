#!/usr/bin/env bash
# Runs every script in ../scripts against fixtures and the local sample app, prints PASS/FAIL per check.
# Localhost only. Usage: bash run_script_tests.sh [> results.md]
cd "$(dirname "$0")" || exit 1
S=../scripts; FX=fixtures; T=$(mktemp -d); PORT=8765; fails=0; n=0
IS_WIN=0
case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) IS_WIN=1 ;; esac
if ! python3 -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >/dev/null 2>&1; then
  REAL_PY=""
  for cand in python /c/Python314/python.exe /c/Python313/python.exe /c/Python312/python.exe /c/Python311/python.exe; do
    if "$cand" -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >/dev/null 2>&1; then
      REAL_PY=$(command -v "$cand" 2>/dev/null || echo "$cand")
      break
    fi
  done
  if [ -n "$REAL_PY" ]; then
    mkdir -p "$T/bin"
    printf '#!/usr/bin/env sh\nexec "%s" "$@"\n' "$REAL_PY" > "$T/bin/python3"
    chmod +x "$T/bin/python3"
    export PATH="$T/bin:$PATH"
  fi
fi
T_CLEAN="$T"
if [ "$IS_WIN" -eq 1 ] && command -v cygpath >/dev/null 2>&1; then
  T=$(cygpath -m "$T")
fi
PY="python3 -I"
chk(){ n=$((n+1)); if [ "$2" = "$3" ]; then echo "PASS $1 (got $2)"; else echo "FAIL $1 (expected $3, got $2)"; fails=$((fails+1)); fi; }
has(){ n=$((n+1)); if echo "$3" | grep -q -- "$2"; then echo "PASS $1"; else echo "FAIL $1 (missing: $2)"; fails=$((fails+1)); fi; }
hasnt(){ n=$((n+1)); if echo "$3" | grep -q -- "$2"; then echo "FAIL $1 (found: $2)"; fails=$((fails+1)); else echo "PASS $1"; fi; }

echo "## validate_findings.py"
o=$($PY $S/validate_findings.py $FX/packets --cases $FX/cases.csv); chk "good packets validate" $? 0; has "good: summary line" "OK: 4 files" "$o"
o=$($PY $S/validate_findings.py $FX/invalid --cases $FX/cases.csv); rc=$?; chk "bad packet fails" $rc 1
has "bad: severity enum" "severity" "$o"; has "bad: confirmed needs 2 passes" "passes >= 2" "$o"; has "bad: blocked reason" "blocked needs blocked_reason" "$o"
has "bad: orphan case" "orphan case id" "$o"; has "bad: dedupe duplicate" "duplicate dedupe_key" "$o"; has "bad: intermittent rule" "intermittent needs attempts" "$o"
$PY $S/validate_findings.py /nonexistent >/dev/null 2>&1; chk "missing path exit 2" $? 2

echo "## merge_findings.py"
$PY $S/merge_findings.py --in $FX/packets --out $T/merged.json >/dev/null; chk "merge exit" $? 0
o=$($PY $S/merge_findings.py --in $FX/packets --summary)
has "summary has findings 8" '"findings": 8' "$o"; has "summary results 7" '"results": 7' "$o"; has "summary conflicts 3" '"conflicts": 3' "$o"
hasnt "summary prints no rows" '"title"' "$o"
r=$(python3 - <<PY
import json;m=json.load(open("$T/merged.json"))
f={x["id"]:x for x in m["findings"]}; r={x["case_id"]:x for x in m["results"]}
print(f["F-AUTH-001"]["severity"], f["F-AUTH-001"]["verified_by"], len(f["F-AUTH-001"]["status_history"]), r["USR-ANO-001"]["status"], r["ORD-CUS-002"]["build"], len(r["ORD-CUS-002"]["status_history"]))
PY
)
chk "verifier verdict wins, history kept, fail->pass refused, new build appended" "$r" "critical verifier-1 1 fail def5678 1"
$PY $S/merge_findings.py --in $FX/packets --out $T/m2.json --strict >/dev/null; chk "--strict exits 2 on conflicts" $? 2
$PY $S/validate_findings.py $T/merged.json >/dev/null; chk "merged file validates structurally (warnings allowed)" $? 0
$PY $S/merge_findings.py --in $FX/packets --in $T --out $T/m3.json --summary >/dev/null; chk "re-running does not ingest own merged output" $? 0

echo "## scrub.py"
$PY $S/scrub.py $FX/scrub-sample.txt --check >$T/chk.json; chk "check finds secrets (exit 1)" $? 1
$PY $S/scrub.py $FX/scrub-sample.txt $FX/scrub-sample.json --out $T/scrubbed >/dev/null; chk "scrub writes copies" $? 0
o=$(cat $T/scrubbed/scrub-sample.txt $T/scrubbed/scrub-sample.json)
for leak in "jane.doe" "7946" "Hunter2" "AKIAIOSFODNN7EXAMPLE" "4111 1111" "s3cretpass" "abcdef1234567890" "SflKxw" "555-0132" "bob@example" "plain-text-pw" "dXNlcjpwYXNz" "t0k3n-value"; do hasnt "no leak: $leak" "$leak" "$o"; done
has "non-card number kept" "1234567890123" "$o"; has "version text kept" "Version 1.4.2" "$o"; has "innocent json kept" "visit /orders/7" "$o"
$PY $S/scrub.py $T/scrubbed --check >/dev/null; chk "scrubbed output is clean and idempotent (exit 0)" $? 0
o=$(echo 'x a.b@corp.test y' | $PY $S/scrub.py -); has "stdin mode" "MASKED EMAIL" "$o"
o=$(echo 'x a.b@keep.test y' | $PY $S/scrub.py - --keep-email-domain keep.test 2>&1); has "keep-email-domain keeps allowed domain" "a.b@keep.test" "$o"

echo "## check_cases.py"
o=$($PY $S/check_cases.py --cases $FX/cases.csv --inventory $FX/inventory.csv --requirements $FX/requirements.csv); chk "gate fails on fixture defects" $? 1
has "duplicate case found" "ORD-CUS-004: duplicate of ORD-CUS-003" "$o"; has "missing expected found" "CPN-CUS-001: missing expected" "$o"
has "orphan case found" "CPN-CUS-002: orphan" "$o"; has "inventory gap found" "inventory INV-0005 has no case" "$o"; has "requirement gap found" "requirement R-005 has no case" "$o"
has "vague oracle warned" "vague oracle" "$o"; has "raw vs effective reported" '"raw_cases": 11' "$o"
python3 - <<PY
import csv
rows=[r for r in csv.DictReader(open("$FX/cases.csv")) if r["case_id"] not in ("ORD-CUS-004","CPN-CUS-001","CPN-CUS-002","ORD-CUS-005")]
rows[0]["req_ref"]="R-001"; 
w=csv.DictWriter(open("$T/cases-ok.csv","w",newline=""),fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
inv=[r for r in csv.DictReader(open("$FX/inventory.csv")) if r["inv_id"] not in ("INV-0004","INV-0005")]; w=csv.DictWriter(open("$T/inv-ok.csv","w",newline=""),fieldnames=list(inv[0])); w.writeheader(); w.writerows(inv)
rq=[r for r in csv.DictReader(open("$FX/requirements.csv")) if r["req_id"] not in ("R-005","R-004")]; w=csv.DictWriter(open("$T/req-ok.csv","w",newline=""),fieldnames=list(rq[0])); w.writeheader(); w.writerows(rq)
PY
$PY $S/check_cases.py --cases $T/cases-ok.csv --inventory $T/inv-ok.csv --requirements $T/req-ok.csv >/dev/null; chk "clean case set passes the gate" $? 0

echo "## check_cases.py flow rules (v2.10)"
FF=$FX/flow
o=$($PY $S/check_cases.py --cases $FF/cases-good.csv --flows $FF/flows.csv); chk "good flow set passes" $? 0
has "flow coverage table printed" "FLOW COVERAGE" "$o"; has "transitions counted" "4/4" "$o"
o=$($PY $S/check_cases.py --cases $FF/cases-bad.csv --flows $FF/flows.csv); chk "bad flow set fails" $? 1
has "flow without e2e case" "no end-to-end case" "$o"; has "state transition without case" "state transition accepted>completed has no case" "$o"
has "invalid transition needs negative case" "invalid transition completed>requested has no negative case" "$o"
has "unknown flow_ref" "flow_ref FL-09 not in flows.csv" "$o"; has "money flow expected needs amount" "expected has no amount with 2 decimals" "$o"
has "money flow test_data needs numbers" "test_data has no numbers" "$o"; has "money flow needs decision case" "money flow has no decision-table or boundary case" "$o"
has "blocked needs reason" "blocked without a valid blocked_reason" "$o"; has "blocked needs unblock_ask" "blocked without unblock_ask" "$o"
has "title equals steps warned" "title equals steps" "$o"; has "generic oracle warned" "generic oracle" "$o"
has "P0 without test data warned" "has no test_data" "$o"
o=$($PY $S/check_cases.py --cases $FF/cases-lint.csv); chk "lint alone only warns (exit 0)" $? 0; has "lint warns title=steps" "WARN  ABC-CLI-001: title equals steps" "$o"
$PY $S/check_cases.py --cases $FF/cases-lint.csv --strict-lint >/dev/null; chk "--strict-lint turns lint into errors (exit 1)" $? 1
o=$($PY $S/check_cases.py --cases $FF/cases-good.csv --cases $FF/cases-lint.csv --flows $FF/flows.csv --json); has "two --cases files are merged" '"raw_cases": 9' "$o"; has "json has flow_coverage" '"flow_coverage"' "$o"
$PY $S/check_cases.py --cases $FX/cases.csv --flows $FF/flows.csv >$T/nf.txt; chk "cases file without flow_ref fails with --flows" $? 1; has "missing flow_ref column explained" "has no flow_ref column" "$(cat $T/nf.txt)"
o=$($PY $S/check_cases.py --cases $FX/cases.csv); has "money cases without flows file warned" "no --flows file" "$o"
o=$($PY $S/check_cases.py --cases $FX/cases.csv --cases $FF/cases-good.csv --flows $FF/flows.csv); hasnt "old cases file plus flow file: flow_ref column found" "has no flow_ref column" "$o"
o=$($PY $S/check_cases.py --cases $FF/cases-good.csv --flows $FF/flows.csv --json); has "json lists planned_blocked count" '"planned_blocked": 1' "$o"
o=$($PY $S/check_cases.py --cases $FF/cases-money-bad.csv --verify-money); chk "wrong money arithmetic fails (exit 1)" $? 1
has "explicit equation mismatch caught" "computes to 130.00, wrote 135.00" "$o"
has "invariant I1 mismatch caught" "money invariant I1 mismatch" "$o"
has "invariant I2 mismatch caught" "money invariant I2 mismatch" "$o"
has "tax rate rounding mismatch caught" "tax rate math mismatch" "$o"
has "ledger invariant mismatch caught" "ledger invariant mismatch" "$o"
$PY $S/check_cases.py --cases $FF/cases-good.csv --flows $FF/flows.csv --case-review $FF/case-review-good.md >/dev/null; chk "valid case-review passes" $? 0
o=$($PY $S/check_cases.py --cases $FF/cases-good.csv --case-review $FF/case-review-bad.md); chk "incomplete case-review fails (exit 1)" $? 1
has "placeholder answer caught" "empty or placeholder answer" "$o"
has "missing question caught" "missing self-review question 3" "$o"

echo "## sample app + qa_http.py"
python3 sample-app/app.py --port $PORT >$T/app.log 2>&1 & APP=$!
sleep 1
o=$(bash sample-app/reproduce.sh $PORT); rc=$?; chk "all 12 seeded bugs reproduce with curl" $rc 0; has "reproduce summary" "reproduced=12 not_reproduced=0" "$o"
echo "$o" | sed 's/^/    /'
L=$T/qa/ledger.jsonl; Q="$PY $S/qa_http.py --config $FX/project.yaml --ledger $L --agent eval"
o=$($Q GET http://127.0.0.1:$PORT/health); chk "allowlisted GET works" $? 0; has "body returned" '"ok": true' "$o"
$Q --out $T/nested/out/health.json GET http://127.0.0.1:$PORT/health >/dev/null; chk "--out creates missing parent dirs" $? 0; has "--out file contains body" '"ok": true' "$(cat $T/nested/out/health.json)"
$Q GET http://127.0.0.1:9/ >/dev/null 2>&1; chk "non-allowlisted port refused" $? 2
$Q GET http://example.org/ >/dev/null 2>&1; chk "outside host refused (never sent)" $? 2
$Q --allow prod.example.test GET https://prod.example.test/ >/dev/null 2>&1; chk "production host needs --read-only" $? 2
$Q --allow prod.example.test --read-only POST https://prod.example.test/ >/dev/null 2>&1; chk "production write refused even with --read-only" $? 2
$Q --allow prod.example.test --read-only --dry-run GET https://prod.example.test/ >/dev/null 2>&1; chk "production GET passes policy (dry run, nothing sent)" $? 0
$Q GET http://127.0.0.1:$PORT/api/admin/billing/charge >/dev/null 2>&1; chk "fence list blocks" $? 2
$Q POST http://127.0.0.1:$PORT/api/_reset >/dev/null 2>&1; chk "risky word 'reset' blocks on E1" $? 2
MSYS_NO_PATHCONV=1 $Q --approve-fenced /api/_reset --undo "none, test helper" POST http://127.0.0.1:$PORT/api/_reset >/dev/null 2>&1; chk "approval lets one risky path through" $? 0
$Q POST http://127.0.0.1:$PORT/api/login --data '{}' >/dev/null 2>&1; chk "write without --undo refused" $? 2
$Q --env-class E2 --undo x POST http://127.0.0.1:$PORT/api/profile --data '{}' >/dev/null 2>&1; chk "E2 write not on allowed list refused" $? 2
$Q --env-class E3 --undo x --allowed-write "POST /api/login" POST http://127.0.0.1:$PORT/api/login --data '{}' >/dev/null 2>&1; chk "E3 write refused even when listed (E3 is read only)" $? 2
$Q --undo x POST http://127.0.0.1:$PORT/api/login --data '{"name":"alice","password":"alice-demo-pw"}' >$T/login.out 2>&1; chk "E1 write with undo passes" $? 0
cat > $T/e2.yaml <<EOF
env_class: E2
allowed_hosts: [staging.example.test]
allowed_writes: ["POST /api"]
EOF
$PY $S/qa_http.py --config $T/e2.yaml --ledger $L --dry-run --undo x POST https://staging.example.test/api/a >/dev/null 2>&1; chk "E2 without environment_approval is treated as E3: write refused" $? 2
$PY $S/qa_http.py --config $T/e2.yaml --ledger $L --allow evil.example.test GET https://evil.example.test/ >/dev/null 2>&1; chk "--allow cannot add a remote host" $? 2
$PY $S/qa_http.py --config $T/e2.yaml --ledger $L --env-class E0 --dry-run --undo x POST https://staging.example.test/api/a >/dev/null 2>&1; chk "--env-class cannot lower a remote class" $? 2
cat >> $T/e2.yaml <<EOF
environment_approval:
  environment: "https://staging.example.test"
  no_real_users: true
  allowed_actions: ["create tagged listing"]
  approved_by: "owner"
  quote_and_date: "yes, no real users, 2026-12-01"
EOF
$PY $S/qa_http.py --config $T/e2.yaml --ledger $L --dry-run --undo x POST https://staging.example.test/api/a >/dev/null 2>&1; chk "E2 with complete owner approval allows the listed write" $? 0
TOK=$(python3 -c "import json,sys;print(json.loads(open('$T/login.out').read().split('\n',1)[1])['token'])")
o=$($Q --undo "none, expect 500" --header "Authorization: Bearer $TOK" POST http://127.0.0.1:$PORT/api/orders --data '{}' 2>&1); chk "5xx returns exit 5" $? 5
$Q GET http://127.0.0.1:$PORT/health >/dev/null 2>&1; chk "circuit now open for all agents (exit 3)" $? 3
rm -f $T/qa/circuit.json
s=$(date +%s.%N); for i in 1 2 3 4 5 6; do $PY $S/qa_http.py --config $FX/project.yaml --ledger $L --rate 5 GET http://127.0.0.1:$PORT/health >/dev/null; done; e=$(date +%s.%N)
chk "pacing: 6 calls at 5/s take >= 1.0 s" "$(python3 -c "print('ok' if $e-$s>=1.0 else 'too fast')")" ok
o=$(python3 - <<PY
import json
rows=[json.loads(l) for l in open("$L")]
print(len(rows)>=14, all("ts" in r and "request_id" in r and "decision" in r for r in rows), any(r["decision"]=="blocked" for r in rows),
      any(r["headers"].get("Authorization","").endswith("[MASKED]") for r in rows), TOKEN_LEAK:=any("$TOK"[:30] in json.dumps(r) for r in rows))
PY
)
chk "ledger: rows, fields, blocked rows, masked header, no token leak" "$o" "True True True True False"
rm -f $T/qa/circuit.json
python3 -c "
from http.server import BaseHTTPRequestHandler,HTTPServer
class H(BaseHTTPRequestHandler):
    def do_GET(s):
        s.send_response(429); s.send_header('Retry-After','2'); s.send_header('Content-Length','0'); s.end_headers()
    def log_message(s,*a): pass
HTTPServer(('127.0.0.1',8766),H).handle_request()" & STUB=$!
sleep 0.7
$Q --allow 127.0.0.1:8766 --backoff 1 GET http://127.0.0.1:8766/x >/dev/null 2>&1; chk "429 returns exit 5 and opens circuit" $? 5
$Q --allow 127.0.0.1:8766 GET http://127.0.0.1:8766/x >/dev/null 2>&1; chk "429 circuit refuses next call (exit 3)" $? 3
wait $STUB 2>/dev/null
kill $APP 2>/dev/null; wait $APP 2>/dev/null

echo "## build_report_skeleton.py"
$PY $S/build_report_skeleton.py --merged $T/merged.json --coverage $FX/coverage.json --ledger $FX/ledger-sample.jsonl --out $T/rd.json >/dev/null; chk "skeleton builds" $? 0
r=$(python3 - <<PY
import json;d=json.load(open("$T/rd.json"))
print(d["verdict"], d["tiles_open_confirmed"]["critical"], d["tiles_open_confirmed"]["low"], d["score"]["value"], d["counts"]["inferred"], d["counts"]["intermittent"], d["counts"]["environment_fault"], d["owner_sheet_numbers"]["production_contacted"], d["owner_sheet_numbers"]["residual_test_data_rows"])
PY
)
chk "verdict NOT READY; tiles; score 58 (2 crit capped 40 + 2 low); inferred/intermittent/env separated; prod=1; residual=1" "$r" "NOT READY 2 2 58 1 1 1 1 1"
python3 - <<PY
import json
b=lambda i,s,a:{"id":i,"severity":s,"status":"confirmed","area":a,"type":"functional","retest_status":"not_retested"}
w=lambda n,fs:json.dump({"merged_by":"merge_findings.py","findings":fs,"results":[],"conflicts":[]},open("$T/"+n,"w"))
w("ready.json",[b("F-UI-001","low","ui")]); w("rwc.json",[b("F-UI-001","high","ui")]); w("mand.json",[b("F-PAY-001","high","payment")])
w("crit.json",[b("F-UI-001","critical","ui")]); w("cap.json",[b("F-UI-%03d"%i,"high","ui") for i in range(1,8)])
PY
v(){ $PY $S/build_report_skeleton.py --merged $T/$1 ${2:+--coverage $2} | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['verdict'],d['score']['value'],d['score']['grade'])"; }
chk "READY" "$(v ready.json $FX/coverage-clean.json)" "READY 99 A"
chk "READY WITH CONDITIONS (open High)" "$(v rwc.json $FX/coverage-clean.json)" "READY WITH CONDITIONS 92 A"
chk "NOT READY (High in payment)" "$(v mand.json $FX/coverage-clean.json)" "NOT READY 92 A"
chk "Critical caps grade at D (score 80 -> D)" "$(v crit.json $FX/coverage-clean.json)" "NOT READY 80 D"
chk "per-area cap 40 (7 Highs -> 100-40)" "$(v cap.json $FX/coverage-clean.json)" "READY WITH CONDITIONS 60 D"
o=$($PY $S/build_report_skeleton.py --merged $T/merged.json --coverage $FX/coverage.json | python3 -c "import sys,json;d=json.load(sys.stdin)['spot_check'];print(len(d['findings']),len(d['passes']))")
o2=$($PY $S/build_report_skeleton.py --merged $T/merged.json --coverage $FX/coverage.json | python3 -c "import sys,json;d=json.load(sys.stdin)['spot_check'];print(len(d['findings']),len(d['passes']))")
chk "spot check picks (4 confirmed -> 4, 1 pass -> 1), deterministic" "$o|$o2" "4 1|4 1"
chk "no coverage -> NOT ASSESSABLE" "$(v ready.json | cut -d' ' -f1,2)" "NOT ASSESSABLE"
fc=$($PY $S/build_report_skeleton.py --merged $T/merged.json --coverage $FX/coverage-clean.json --flows $FF/flows.csv --cases $FF/cases-good.csv | python3 -c "import sys,json;d=json.load(sys.stdin);print(len(d['flow_coverage']),len(d['not_assessed_flows']),'FL-01' in d['not_assessed_line'])")
chk "flow_coverage and not_assessed_flows built from --flows/--cases" "$fc" "3 3 True"

echo "## mock_gateway.py"
MGPORT=8768
python3 mock_gateway.py --port $MGPORT >$T/mg.log 2>&1 & MGPID=$!
sleep 0.8
mg_out=$(python3 - $MGPORT <<'PYMG'
import json, sys, urllib.error, urllib.request
B = "http://127.0.0.1:" + sys.argv[1]
def call(method, path, body=None, headers=None):
    data = body if isinstance(body, (bytes, bytearray)) else (json.dumps(body).encode() if body is not None else None)
    hdrs = dict(headers or {})
    if body is not None and not isinstance(body, (bytes, bytearray)):
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(B + path, method=method, data=data, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())
st_h, h = call("GET", "/health")
st1, c1 = call("POST", "/v1/charges", {"amount": 9040, "currency": "cad", "commission_bps": 1000}, {"Idempotency-Key": "k1"})
st2, c2 = call("POST", "/v1/charges", {"amount": 9040, "currency": "cad", "commission_bps": 1000}, {"Idempotency-Key": "k1"})
st_idem_bad, c_idem = call("POST", "/v1/charges", {"amount": 5000, "currency": "cad", "commission_bps": 1000}, {"Idempotency-Key": "k1"})
st_d, cd = call("POST", "/v1/charges", {"amount": 9040, "card": "4000000000000002"})
st_3a, c3 = call("POST", "/v1/charges", {"amount": 1000, "card": "4000000000003220"})
st_3b, c3b = call("POST", f"/v1/charges/{c3['id']}/confirm_3ds", {})
st_r1, r1 = call("POST", "/v1/refunds", {"charge_id": c1["id"], "amount": 4520})
st_r2, r2 = call("POST", "/v1/refunds", {"charge_id": c1["id"], "amount": 5000})
st_po, po = call("POST", "/v1/payouts", {"amount": 4000, "currency": "cad"})
st_prev, prev = call("POST", f"/v1/payouts/{po['id']}/reverse", {})
_, led = call("GET", "/v1/balance_transactions")
raw_evt = b'{"id":"evt_1","type":"charge.succeeded"}'
_, sig = call("POST", "/v1/webhooks/sign", raw_evt)
st_v1, _ = call("POST", "/v1/webhooks/verify", raw_evt, {"Stripe-Signature": sig["signature"]})
st_v2, _ = call("POST", "/v1/webhooks/verify", b'{"id":"evt_1","type":"tampered"}', {"Stripe-Signature": sig["signature"]})
print(st_h, h["ok"], c1["id"] == c2["id"], st_idem_bad, c_idem["error"]["code"], c1["commission"], c1["provider_share"], st_d, cd["error"]["code"], st_3a, c3["status"], st_3b, c3b["status"], st_r1, st_r2, st_po, st_prev, prev["status"], led["total"], st_v1, st_v2)
PYMG
)
kill $MGPID 2>/dev/null; wait $MGPID 2>/dev/null
chk "mock gateway: health, idempotency, param mismatch, split, decline, 3DS, refund cap, payout reversal, ledger, webhook verify" "$mg_out" "200 True True 400 idempotency_error 904 8136 402 card_declined 200 requires_action 200 succeeded 200 400 200 200 reversed 4 200 400"

echo "## qa_browser_guard.js"
if command -v node >/dev/null 2>&1; then
  o=$(node $FX/browser_guard.test.js "$(cd $S && pwd)/qa_browser_guard.js" 2>&1)
  has "browser guard: outside host blocked" "host evil.com is not allowed" "$o"
  has "browser guard: write needs undo" "needs an undo text" "$o"
  has "browser guard: fence/risky path blocked" "risky word" "$o"
  has "browser guard: E3 and unknown class read only" "E3 is read only" "$o"
  has "browser guard: only 2 of 7 calls were sent" "SENT=2 LEDGER=7" "$o"
else echo "SKIP browser guard (node not installed)"; fi

echo "## form_to_project.py"
o=$($PY $S/form_to_project.py $FX/forms/staging.txt --out $T/p_staging.yaml); chk "form: staging exit" $? 0
has "form: staging is E1" "Environment class: E1" "$o"; has "form: undo-less action dropped" "without an undo step was dropped" "$o"; has "form: testers capped at 5" "above 5 is not allowed" "$o"
o=$($PY $S/form_to_project.py $FX/forms/url_only.txt --out $T/p_url.yaml); has "form: url only lists missing code" "no code" "$o"; has "form: unknown env is E3" "Environment class: E3" "$o"
o=$($PY $S/form_to_project.py $FX/forms/e2_incomplete.txt --out $T/p_e2i.yaml); has "form: incomplete approval falls back to E3" "Treated as E3" "$o"
o=$($PY $S/form_to_project.py $FX/forms/e2_complete.txt --out $T/p_e2c.yaml); has "form: complete approval gives E2" "Environment class: E2" "$o"; has "form: load ignored outside staging" "LOAD_TEST yes ignored" "$o"
o=$($PY $S/form_to_project.py $FX/forms/with_password.txt --out $T/p_bad.yaml); rc=$?; chk "form: password refused exit 3" $rc 3; has "form: refusal text" "REFUSED" "$o"
[ ! -e $T/p_bad.yaml ]; chk "form: nothing written on refusal" $? 0
o=$($PY $S/qa_http.py --config $T/p_url.yaml POST https://demo.example.test/x --ledger $T/l.jsonl 2>&1); has "form: generated file keeps E3 read only" "needs --read-only" "$o"

echo

echo "## qa_report_pdf.py"
RF=$FX/report
if python3 -c "import reportlab" 2>/dev/null; then
QA_GATE_OK=1 $PY $S/qa_report_pdf.py --merged $RF/merged.json --data $RF/report_data.json --cases $RF/cases.csv --evidence-root $RF --out $T/r.pdf --xlsx $T/r.xlsx --client Test --product App >/dev/null 2>$T/err.txt; chk "report builds" $? 0
printf "" 
 [ -s $T/r.pdf ] && chk "pdf not empty" 0 0 || chk "pdf not empty" 1 0
 t=$(pdftotext $T/r.pdf - 2>/dev/null); has "pdf has verdict" "NOT READY" "$t"; has "pdf has owner sheet" "Owner Decision Sheet" "$t"; has "pdf has simple words" "In simple words" "$t"; has "pdf has limits" "Limits of this report" "$t"
 QA_GATE_OK=1 $PY $S/qa_report_pdf.py --merged $RF/merged.json --data $RF/report_data.json --evidence-root $RF --out $T/c.pdf --client-safe >/dev/null 2>&1; t=$(pdftotext $T/c.pdf - 2>/dev/null); hasnt "client-safe drops owner sheet" "Owner Decision Sheet" "$t"
 QA_GATE_OK=1 $PY $S/qa_report_pdf.py --merged $RF/merged.json --data $RF/report_data.json --evidence-root $RF --out $T/s.pdf --strict >/dev/null 2>&1; chk "strict fails on missing evidence" $? 5
 sed 's/Authorization: Bearer/Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcdefghijklmnop/;s/Anyone can open/Mail bob.real@gmail.com can open/' $RF/merged.json > $T/leak.json
 QA_GATE_OK=1 $PY $S/qa_report_pdf.py --merged $T/leak.json --data $RF/report_data.json --evidence-root $RF --out $T/l.pdf >/dev/null 2>&1; chk "scrub blocks leak" $? 4
 [ ! -e $T/l.pdf ] && chk "no pdf written on scrub block" 0 0 || chk "no pdf written on scrub block" 1 0
 python3 -c "import openpyxl;wb=openpyxl.load_workbook('$T/r.xlsx');print(','.join(wb.sheetnames))" > $T/sh.txt; has "workbook tabs" "Summary,Bugs,Test Cases" "$(cat $T/sh.txt)"
else echo "SKIP qa_report_pdf (reportlab missing)"; fi

echo "## qa_login.py"
LP=8766; python3 sample-app/app.py --port $LP >$T/app2.log 2>&1 & APP2=$!; sleep 1
mkdir -p $T/lg/qa/.auth; printf 'env_class: E1\nallowed_hosts:\n  - 127.0.0.1:%s\nproduction_hosts: []\nrate_limits:\n  per_second: 20\nlogin:\n  url: /api/login\n  user_field: name\n  pass_field: password\n  token_path: token\n' $LP > $T/lg/qa/project.yaml
LG="$PY $PWD/$S/qa_login.py"; ( cd $T/lg
 QA_TMP_USER=alice QA_TMP_PASS=alice-demo-pw $LG store --role customer >/dev/null; echo $? > rc1
 $LG login --role customer > out1.txt; echo $? > rc2; $LG header --role customer > hdr.txt; echo $? > rc3
 $LG login --role nobody > out3.txt; echo $? > rc4
 QA_TMP_USER=alice QA_TMP_PASS=wrong $LG store --role bad >/dev/null; $LG login --role bad >/dev/null; echo $? > rc5
 sed -i 's/E1/E3/' qa/project.yaml; $LG login --role customer > out6.txt; echo $? > rc6 )
chk "store credentials" "$(cat $T/lg/rc1)" 0; chk "auto login works on E1" "$(cat $T/lg/rc2)" 0
has "login output masks token" "masked" "$(cat $T/lg/out1.txt)"; hasnt "login output hides password" "alice-demo-pw" "$(cat $T/lg/out1.txt)"
has "header is a bearer line" "Authorization: Bearer" "$(cat $T/lg/hdr.txt)"
if [ "$IS_WIN" -eq 1 ]; then
  echo "SKIP session file mode (Windows NTFS does not enforce POSIX 600)"
else
  chk "session file is owner-only" "$(stat -c %a $T/lg/qa/.auth/customer.json 2>/dev/null || stat -f %Lp $T/lg/qa/.auth/customer.json)" 600
fi
chk "missing credentials exit 3" "$(cat $T/lg/rc4)" 3; chk "wrong password exit 4" "$(cat $T/lg/rc5)" 4
chk "E3 refused exit 2" "$(cat $T/lg/rc6)" 2
n=$((n+1)); if grep -q "alice-demo-pw" $T/lg/qa/ledger.jsonl 2>/dev/null; then echo "FAIL ledger holds password"; fails=$((fails+1)); else echo "PASS ledger holds no password"; fi
kill $APP2 2>/dev/null

echo "## qa_runner.py"
RT=$T/rt; mkdir -p $RT/qa; cp $FX/cases.csv $RT/qa/; RN="$PY $PWD/$S/qa_runner.py --qa $RT/qa"
o=$($RN init --max-cases 3 --max-packets 4); chk "runner init" $? 0; has "init makes packets" "packets (P0 first)" "$o"
o=$($RN next --agent t1); chk "next claims a packet" $? 0; has "first packet is P0" '"priority": "P0"' "$o"
P1=$(echo "$o" | python3 -c "import sys,json;print(json.load(sys.stdin)['packet'])")
$RN next --agent t2 >/dev/null; $RN done --packet $P1 >/dev/null; chk "done with no results re-queues (exit 3)" $? 3
$RN fail --packet $P1 --reason crash >/dev/null; o=$($RN status); has "second failure parks packet" "needs lead: $P1" "$o"
o=$($RN next --agent t3 >/dev/null; $RN next --agent t4 >/dev/null; $RN next --agent t5); rc=$?; chk "session budget stops cleanly (exit 7)" $rc 7
python3 - <<PY
import json,time
s=json.load(open("$RT/qa/state.json"))
for p in s["packets"].values():
    if p["status"]=="claimed": p["heartbeat_at"]=int(time.time())-3600
json.dump(s,open("$RT/qa/state.json","w"))
PY
o=$($RN reap); has "stale claims are released" "released" "$o"
[ -s $RT/qa/PROGRESS.md ] && chk "progress file written" 0 0 || chk "progress file written" 1 0

echo "## gen_regression.py"
GR=$T/gr; GO="$PY $S/gen_regression.py --merged $FX/regression/merged.json --project $FX/regression/project.yaml --out $GR --base-url http://127.0.0.1:$PORT --include-passes --ci github"
o=$($GO); chk "generator runs" $? 0; has "generator counts http+web+mobile" "http, web, mobile x1" "$o"
[ -f $GR/http/test_regression_http.py ] && [ -f $GR/web/regression.spec.ts ] && [ -f $GR/mobile/F_MOB_002.yaml ] && [ -f $GR/.github/workflows/qa-regression.yml ]; chk "all outputs exist" $? 0
has "playwright spec content" "toContainText\|not.toContainText" "$(cat $GR/web/regression.spec.ts)"; has "maestro flow content" "assertVisible" "$(cat $GR/mobile/F_MOB_002.yaml)"
hasnt "no finding without block becomes a test" "F_NO_REG" "$(cat $GR/http/test_regression_http.py)"
python3 sample-app/app.py --port 8767 >$T/app3.log 2>&1 & APP3=$!; sleep 1
o=$(cd $GR/http && BASE_URL=http://127.0.0.1:8767 QA_CUSTOMER_USER=alice QA_CUSTOMER_PASS=alice-demo-pw python3 -m unittest -v test_regression_http 2>&1); rc=$?
chk "tests fail while the bugs exist" $rc 1; has "bug test names the finding" "F-AUTH-001" "$o"; has "guard test passes" "health ok ... ok" "$o"; has "login-based bug test fails too" "F-AUTH-003 step 1: expected status" "$o"
kill $APP3 2>/dev/null

echo "## qa_stopgate.py v3 (autopilot, coverage, evidence)"
G="$PY $PWD/$S/qa_stopgate.py"; SG=$T/sg; mkdir -p $SG
cat > $T/fx.py <<'PYEOF'
import sys,json,csv,os,shutil
qa,mode=sys.argv[1],sys.argv[2]
shutil.rmtree(qa,ignore_errors=True)
for d in ("packets","evidence"): os.makedirs(qa+"/"+d)
cat={"types":[{"no":n,"name":"T%d"%n,"group":"g","needs":["url"],"mode":"auto","blackbox_substitute":False,"platform":"any","writes":False} for n in (1,2,3)]}
json.dump(cat,open(qa+"/catalog.json","w"))
open(qa+"/project.yaml","w").write("inputs:\n  url: yes\nenv_class: E1\nproject:\n  platforms: [web]\n")
types=[{"no":n,"name":"T%d"%n,"status":"planned","reason":"","note":""} for n in (1,2,3)]
inv=[("INV-1","USR","/a","route","page"),("INV-2","USR","/b","route","page"),("INV-3","USR","/a","form","Name form"),("INV-4","USR","/b","action","Save")]
need={"route":2,"form":2,"action":1}
W="alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu".split()
cases=[];n=0
for iid,role,scr,kind,el in inv:
    for j in range(need[kind]):
        n+=1;cases.append(dict(case_id="MOD%d-USR-%03d"%(n,n),module="MOD",sub_module="",role="USR",title="case %d on %s %s"%(n,scr,el),preconditions="",steps="open %s then act on %s using variant %s and observe the outcome %d"%(scr,el,W[n%12],n*n),test_data="",expected="the page does the expected thing %d"%n,priority="P0" if n==1 else "P1",type_no=str((n%3)+1),req_ref="R-1",inv_ref=iid,status="not_run"))
for extra in range(3):
    n+=1;cases.append(dict(case_id="MOD%d-USR-%03d"%(n,n),module="MOD",sub_module="",role="USR",title="extra %d"%n,preconditions="",steps="extra exploration %s of screen %s variant %d"%(W[(n*7)%12],W[n%12],n),test_data="",expected="exp %d"%n,priority="P2",type_no=str((n%3)+1),req_ref="R-1",inv_ref="INV-1",status="not_run"))
import hashlib
def ev(i):
    open(qa+"/evidence/e%d.txt"%i,"w").write("probe %d and observation text, unique, long enough to count as evidence for the gate %d"%(i,i*7))
    return [{"kind":"log","path":"evidence/e%d.txt"%i}]
F=[];asks=[]
cnt=[0]
def r(cid,st="pass",**k):
    cnt[0]+=1
    d={"case_id":cid,"status":st,"actual":"Observed result %s %s after doing the step, matching the expectation"%(W[cnt[0]%12],W[(cnt[0]*5)%12]),"evidence":ev(cnt[0]),"pass":1,"ts":"2026-12-13T10:00:00Z","packet":"P1","tester":"t","build":"b"}
    d.update(k);return d
res=[r(c["case_id"]) for c in cases]
res.append(r(cases[0]["case_id"],**{"pass":2,"ts":"2026-12-13T11:00:00Z"}))
if mode!="notypes": json.dump({"types":types},open(qa+"/types.json","w"))
if mode=="oneper": cases=cases[:3]; res=res[:3]+[res[-1]]
if mode=="bogus": res[3]["status"]="deferred"
if mode=="noevid": res[0]["evidence"]=[]; res[-1]["evidence"]=[]; res[2]["evidence"]=[]
if mode=="shortactual": res[1]["actual"]="ok"
if mode=="fakefinding": res[4]["status"]="fail"; res[4]["finding_id"]="F-NOPE"
if mode=="other2": res[5]["status"]="blocked"; res[5]["blocked_reason"]="other"; res[5]["attempts"]=2
if mode=="owner_noask": res[5]["status"]="blocked"; res[5]["blocked_reason"]="needs_go_ahead"; res[5]["attempts"]=2
if mode in ("owner_ok","owner_unasked"):
    res[5].update(status="blocked",blocked_reason="needs_creds",ask_kind="password",attempts=2,tried="opened sign-up, filled the email, stopped at the password field")
    if mode=="owner_ok": asks=[{"id":"A1","need":"owner types the password","reason":"needs_creds","case_ids":[res[5]["case_id"]]}]
if mode=="shrunk":
    for t in types: t["status"]="skipped"; t["reason"]="needs_creds"
    json.dump({"types":types},open(qa+"/types.json","w"))
if mode=="noretest": res=res[:-1]
if mode=="badinv": cases[4]["inv_ref"]="INV-0001"
if mode=="noelem": inv=[x for x in inv if x[3]=="route"]; keep={c["case_id"] for c in cases if c["inv_ref"] in ("INV-1","INV-2")}; cases=[c for c in cases if c["case_id"] in keep]; res=[x for x in res if x["case_id"] in keep]
if mode=="vagueinferred": F=[{"id":"F-X-001","title":"t","severity":"low","status":"inferred","classification":"product_defect","repro":{"attempts":0,"passes":0},"cannot_reproduce_reason":"x","ts":"2026-12-13T10:00:00Z"}]
if mode=="futurets": res[2]["ts"]="2999-01-01T00:00:00Z"; res[2]["status"]="fail"; res[2]["finding_id"]="F-NOPE"
if mode=="emptyinv": inv=[]
w=csv.DictWriter(open(qa+"/cases.csv","w",newline=""),fieldnames=list(cases[0].keys()));w.writeheader();w.writerows(cases)
w=csv.writer(open(qa+"/inventory.csv","w",newline=""));w.writerow(["inv_id","role","screen","kind","element"]);[w.writerow(x) for x in inv]
os.makedirs(qa+"/devpack",exist_ok=True)
open(qa+"/requirements.csv","w").write("req_id,requirement,source,priority\nR-1,fixture requirement,fixture,P1\n")
open(qa+"/RETRO.md","w").write("retro of the fixture run")
open(qa+"/residual.csv","w").write("record,why,who\n")
open(qa+"/regression_not_run.txt","w").write("fixture run has no CI reachability, so no regression suite was generated")
open(qa+"/devpack/fx_fix_guide.csv","w").write("id,fix\n")
open(qa+"/devpack/fx_developer_message.txt","w").write("message")
import hashlib
raw=open(qa+"/project.yaml").read()
open(qa+"/plan_log.jsonl","w").write(json.dumps({"ts":"2026-12-13T09:00:00Z","project_sha":hashlib.sha1(raw.encode()).hexdigest(),"inputs":{"url":"yes"}})+"\n")
if mode=="projchange": open(qa+"/project.yaml","a").write("# edited\n")
if mode=="noproject": os.remove(qa+"/project.yaml")
if mode=="fakeev": res[2]["evidence"]=[{"path":"/etc/hostname"},{"text":"A"*70}]
if mode=="wrapped": res=res
if mode=="oldretest": res[-1]["ts"]="2026-12-13T09:00:00Z"
if mode=="sameretest": res[-1]["evidence"]=res[0]["evidence"]
if mode=="garbage": open(qa+"/types.json","w").write("[]")
json.dump(res if mode!="wrapped" else {"results":res},open(qa+"/packets/results-P1.json","w")); json.dump(F,open(qa+"/packets/findings-P1.json","w"))
open(qa+"/asks.jsonl","w").write("".join(json.dumps(a)+"\n" for a in asks))
PYEOF
mk(){ python3 $T/fx.py $SG/qa "$1"; }
gate(){ [ -z "$NOSC" ] && stopcheck; $G --qa $SG/qa --catalog $SG/qa/catalog.json --pre-finish "$@"; }
stopcheck(){ python3 - "$SG/qa" "$@" <<'PYS'
import sys,json,subprocess,os,time
qa=sys.argv[1]
sec={k:"evidence for section %s is recorded here"%k for k in ["safety","intake","recon","execution","types","verify","report","regression","exit","limits","retro"]}
time.sleep(1)
out=subprocess.run([sys.executable,"-I",os.environ["GATE"],"--qa",qa,"--catalog",qa+"/catalog.json","--pre-finish","--json"],capture_output=True,text=True).stdout
f=json.loads(out).get("facts")
if f: json.dump({"ts":"now","facts":f,"q1":{"answer":"done","remaining":[],"checked":"re-read every result of the packets and the gate counts, none open"},"q2":{"answer":"done","remaining":[],"sections":sec}},open(qa+"/stopcheck.json","w"))
PYS
}
export GATE=$PWD/$S/qa_stopgate.py
fin(){ touch $SG/qa/report_data.json; sleep 1; touch $SG/qa/.finished; }
mk clean; o=$(gate); rc=$?; chk "clean run is DONE" $rc 0; has "state DONE" "^DONE" "$o"
mk clean; o=$(NOSC=1 gate); rc=$?; chk "no stopcheck blocks DONE (R18)" $rc 1; has "R18 asks Q1" "Q1:" "$o"; has "R18 asks Q2" "Q2:" "$o"
mk clean; stopcheck; python3 - $SG/qa <<'PYS'
import json,sys
p=sys.argv[1]+"/stopcheck.json";d=json.load(open(p));d["q1"]={"answer":"items","remaining":["run case X"],"checked":"x"*50};json.dump(d,open(p,"w"))
PYS
o=$(NOSC=1 gate); rc=$?; chk "stopcheck with open items keeps working (R18)" $rc 1; has "items named" "run case X" "$o"
mk clean; stopcheck; python3 - $SG/qa <<'PYS'
import json,sys
p=sys.argv[1]+"/stopcheck.json";d=json.load(open(p));d["facts"]["pass"]+=5;json.dump(d,open(p,"w"))
PYS
o=$(NOSC=1 gate); rc=$?; chk "stopcheck with wrong counts is rejected (R18)" $rc 1; has "mismatch named" "do not match" "$o"
mk clean; rm -f $SG/qa/RETRO.md; o=$(gate); rc=$?; chk "missing retro blocks DONE (R17)" $rc 1; has "R17 named" "R17" "$o"
mk clean; rm -rf $SG/qa/devpack; o=$(gate); rc=$?; chk "missing developer pack blocks DONE (R17)" $rc 1
mk clean; rm -f $SG/qa/regression_not_run.txt; o=$(gate); rc=$?; chk "missing regression suite blocks DONE (R17)" $rc 1
mk notypes; o=$(gate); rc=$?; chk "no type plan keeps working" $rc 1; has "R7" "R7" "$o"
mk oneper; o=$(gate); rc=$?; chk "one case per type is not enough" $rc 1; has "R8 or R10 fires" "R8\|R10" "$o"
mk bogus; o=$(gate); rc=$?; chk "unknown status keeps working" $rc 1; has "R1 names the status" "R1.*deferred" "$o"
mk noevid; o=$(gate); rc=$?; chk "pass without evidence keeps working" $rc 1; has "R14 or R6" "R14\|R6" "$o"
mk shortactual; o=$(gate); rc=$?; chk "short actual on a P1 pass keeps working" $rc 1; has "R14" "R14" "$o"
mk fakefinding; o=$(gate); rc=$?; chk "fail with a made-up finding keeps working" $rc 1; has "R2" "R2" "$o"
mk other2; o=$(gate); rc=$?; chk "self block with attempts=2 but no log keeps working" $rc 1; has "R3 wants attempt_log" "R3.*attempt_log" "$o"
mk owner_noask; o=$(gate); rc=$?; chk "needs_go_ahead without ask_kind keeps working" $rc 1; has "R3 says do it yourself" "do it yourself" "$o"
mk owner_unasked; o=$(gate); rc=$?; chk "owner block never asked keeps working" $rc 1; has "R3 never requested" "never requested" "$o"
mk owner_ok; o=$(gate); rc=$?; chk "a real password blocker with an ask is OWNER_ONLY" $rc 10; has "one batched message" "ONE message" "$o"
mk shrunk; o=$(gate); rc=$?; chk "all types skipped by hand keeps working" $rc 1; has "R12" "R12" "$o"
mk noretest; o=$(gate); rc=$?; chk "no pass-2 retest of P0 keeps working" $rc 1; has "R5" "R5" "$o"
mk badinv; o=$(gate); rc=$?; chk "case pointing at a missing inventory row keeps working" $rc 1; has "R9" "R9.*does not exist" "$o"
mk noelem; o=$(gate); rc=$?; chk "routes without elements keep working" $rc 1; has "R11" "R11" "$o"
mk vagueinferred; o=$(gate); rc=$?; chk "inferred finding with reason x keeps working" $rc 1; has "R4" "R4" "$o"
mk projchange; o=$(gate); rc=$?; chk "project.yaml edited after planning keeps working" $rc 1; has "R12 project" "project.yaml" "$o"
mk noproject; o=$(gate); rc=$?; chk "missing project.yaml keeps working" $rc 1
mk fakeev; o=$(gate); rc=$?; chk "evidence outside qa or one repeated character keeps working" $rc 1; has "R14" "R14" "$o"
mk wrapped; o=$(gate); rc=$?; chk "results wrapped in an object are still read" $rc 0
mk emptyinv; o=$(gate); rc=$?; chk "empty inventory keeps working" $rc 1
mk oldretest; o=$(gate); rc=$?; chk "retest with an old timestamp keeps working" $rc 1; has "R5" "R5" "$o"
mk sameretest; o=$(gate); rc=$?; chk "retest reusing the first evidence keeps working" $rc 1
mk garbage; o=$(gate); rc=$?; chk "garbage types.json never gives DONE (crash exit 3)" $rc 3
mk garbage; echo '{}' | QA_DIR=$SG/qa QA_CATALOG=$SG/qa/catalog.json $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; chk "hook blocks when the gate output is garbage" $? 2
mk clean; touch $SG/qa/.qa_active; rm $SG/qa/cases.csv; echo '{}' | QA_DIR=$SG/qa $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; chk "hook blocks when cases.csv was deleted" $? 2
mk clean; rm -f $SG/qa/cases.csv; python3 -I $PWD/$S/qa_report_pdf.py --merged x --data y --cases $SG/qa/cases.csv >/dev/null 2>&1; mk bogus; $PY $PWD/$S/qa_report_pdf.py --merged x --data y --cases $SG/qa/cases.csv >/dev/null 2>&1; chk "report script refuses while the gate says work remains (exit 11)" $? 11
mk clean; echo "run active" > $SG/qa/.qa_active; (cd $SG/qa && echo '{}' | QA_CATALOG=$SG/qa/catalog.json $PY $OLDPWD/$S/stop_hook.py >/dev/null 2>&1); chk "hook works when cwd is qa/ (marker is a sentence)" $? 2
mk clean; printf 'run_mode: quick_p0\n' >> $SG/qa/project.yaml; o=$(gate); chk "run_mode set after planning is ignored" $? 1; has "R12 run_mode" "run_mode" "$o"
mk bogus; touch $SG/qa/BUDGET_REACHED; echo '{}' | QA_DIR=$SG/qa QA_CATALOG=$SG/qa/catalog.json $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; chk "budget stop blocks once for the NOT-finished message" $? 2; echo '{}' | QA_DIR=$SG/qa QA_CATALOG=$SG/qa/catalog.json $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; chk "budget stop then allows the stop" $? 0
mk owner_ok; o=$($G --qa $SG/qa --catalog $SG/qa/catalog.json); chk "OWNER_ONLY still needs the report built (R15)" $? 1
mk futurets; o=$(gate); rc=$?; chk "future timestamp does not win" $rc 1
printf 'Report is ready. If you want, I can retest the fixes next.\n' >$T/m1.txt
mk clean; o=$(gate --message $T/m1.txt); rc=$?; chk "hand-back phrase refused" $rc 1; has "rewrite" "REWRITE_MESSAGE" "$o"
printf 'Report is ready. Anything else?\n' >$T/m3.txt; o=$(gate --message $T/m3.txt); chk "final message ending in a question refused" $? 1
printf 'Report is ready. Retest is scheduled by the runner.\n' >$T/m2.txt; o=$(gate --message $T/m2.txt); chk "clean final message passes" $? 0
mk bogus; o=$($PY $PWD/$S/qa_runner.py --qa $SG/qa finish --force); rc=$?; chk "runner finish has no --force bypass (exit 11)" $rc 11
mk bogus; o=$($PY $PWD/$S/qa_runner.py --qa $SG/qa finish); rc=$?; chk "runner finish refuses while work remains (exit 11)" $rc 11
$G --qa $T/none >/dev/null 2>&1; chk "missing cases.csv is exit 2" $? 2
mk bogus; echo '{}' | QA_DIR=$SG/qa QA_CATALOG=$SG/qa/catalog.json $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; chk "stop hook blocks the stop (exit 2) while work remains" $? 2
mk clean; echo '{}' | QA_DIR=$SG/qa QA_CATALOG=$SG/qa/catalog.json $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; chk "stop hook blocks DONE when the report was not built (R15)" $? 2
stopcheck; fin; echo '{}' | QA_DIR=$SG/qa QA_CATALOG=$SG/qa/catalog.json $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; chk "stop hook allows the stop when DONE and report built" $? 0
mk clean; (cd $SG && echo '{"cwd":"'$SG'"}' | QA_CATALOG=$SG/qa/catalog.json $PY $PWD/$S/stop_hook.py >/dev/null 2>&1; true); echo qa >$SG/.qa_active; rm -f $SG/qa/.finished; (cd /tmp && echo '{"cwd":"'$SG'"}' | QA_CATALOG=$SG/qa/catalog.json $PY $OLDPWD/$S/stop_hook.py >/dev/null 2>&1); chk "hook finds qa/ through stdin cwd and marker" $? 2; rm -f $SG/.qa_active
mk clean; o=$(gate --flow-gate); rc=$?; chk "--flow-gate blocks when flows.csv/case-review.md are missing (R19/R27)" $rc 1; has "R19 fires" "R19" "$o"; has "R27 fires" "R27" "$o"
mk clean; cp $FF/case-review-good.md $SG/qa/case-review.md; echo "# flows" > $SG/qa/flows.md
printf 'flow_id,name,kind,priority,actors,states,transitions,money,needs_write,assumptions,source\nFL-01,Main journey,cross_role,P0,client;provider,a;b,,no,no,,fixture\n' > $SG/qa/flows.csv
python3 - <<PYFG
import csv
rows=list(csv.DictReader(open("$SG/qa/cases.csv")))
for i,r in enumerate(rows):
    r["flow_ref"]="FL-01"; r["case_kind"]="e2e" if i==0 else "state_view"; r["test_data"]="actor=client"; r["preconditions"]="client signed in"
w=csv.DictWriter(open("$SG/qa/cases.csv","w",newline=""),fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
PYFG
o=$(gate --flow-gate); chk "--flow-gate passes when flow map, e2e run, capability reqs, and case-review are present" $? 0
printf 'req_id,requirement,source,priority\nR-1,Behaviour of area X,fixture,P1\n' > $SG/qa/requirements.csv
o=$(gate --flow-gate); chk "--flow-gate blocks generic 'Behaviour of area X' requirements (R24)" $? 1; has "R24 fires" "R24" "$o"
# type plan tool
TP="$PY $PWD/$S/qa_typeplan.py"; TQ=$T/tp; mkdir -p $TQ/qa
printf 'inputs:\n  url: yes\n  code: no\n  mobile_build: no\n  test_accounts: yes\n  backend_access: no\n  ci: no\nenv_class: E1\nproject:\n  platforms: [web]\n' > $TQ/qa/project.yaml
o=$($TP init --qa $TQ/qa); chk "typeplan init works" $? 0; has "typeplan covers 181 types" "planned" "$o"
python3 - <<PYEOF
import json
d=json.load(open("$TQ/qa/types.json")); s={r["no"]:r for r in d["types"]}
assert len(d["types"])==181
assert s[122]["status"]=="skipped" and s[122]["reason"]=="needs_code", s[122]
assert s[74]["status"]=="na", s[74]
assert s[1]["status"]=="planned"
assert s[12]["status"]=="planned", s[12]
print("ok")
PYEOF
chk "typeplan skips code types, na mobile types, plans functional" $? 0
$TP resolve --qa $TQ/qa --no 1 --status na --note x >/dev/null 2>&1; chk "na needs a real note" $? 2
$TP resolve --qa $TQ/qa --no 1 --status skipped --reason bogus >/dev/null 2>&1; chk "skip needs a valid reason code" $? 2
$TP status --qa $TQ/qa >/dev/null; chk "typeplan status lists the open types (exit 1)" $? 1
rm -f ./.qa_active
echo "TOTAL checks: $n, failed: $fails"
rm -rf "$T_CLEAN"
exit $fails
