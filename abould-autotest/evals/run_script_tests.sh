#!/usr/bin/env bash
# Runs every script in ../scripts against fixtures and the local sample app, prints PASS/FAIL per check.
# Localhost only. Usage: bash run_script_tests.sh [> results.md]
cd "$(dirname "$0")" || exit 1
S=../scripts; FX=fixtures; T=$(mktemp -d); PORT=8765; fails=0; n=0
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

echo "## sample app + qa_http.py"
python3 sample-app/app.py --port $PORT >$T/app.log 2>&1 & APP=$!
sleep 1
o=$(bash sample-app/reproduce.sh $PORT); rc=$?; chk "all 8 seeded bugs reproduce with curl" $rc 0; has "reproduce summary" "reproduced=8 not_reproduced=0" "$o"
echo "$o" | sed 's/^/    /'
L=$T/qa/ledger.jsonl; Q="$PY $S/qa_http.py --config $FX/project.yaml --ledger $L --agent eval"
o=$($Q GET http://127.0.0.1:$PORT/health); chk "allowlisted GET works" $? 0; has "body returned" '"ok": true' "$o"
$Q GET http://127.0.0.1:9/ >/dev/null 2>&1; chk "non-allowlisted port refused" $? 2
$Q GET http://example.org/ >/dev/null 2>&1; chk "outside host refused (never sent)" $? 2
$Q --allow prod.example.test GET https://prod.example.test/ >/dev/null 2>&1; chk "production host needs --read-only" $? 2
$Q --allow prod.example.test --read-only POST https://prod.example.test/ >/dev/null 2>&1; chk "production write refused even with --read-only" $? 2
$Q --allow prod.example.test --read-only --dry-run GET https://prod.example.test/ >/dev/null 2>&1; chk "production GET passes policy (dry run, nothing sent)" $? 0
$Q GET http://127.0.0.1:$PORT/api/admin/billing/charge >/dev/null 2>&1; chk "fence list blocks" $? 2
$Q POST http://127.0.0.1:$PORT/api/_reset >/dev/null 2>&1; chk "risky word 'reset' blocks on E1" $? 2
$Q --approve-fenced /api/_reset --undo "none, test helper" POST http://127.0.0.1:$PORT/api/_reset >/dev/null 2>&1; chk "approval lets one risky path through" $? 0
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

echo "## qa_browser_guard.js"
if command -v node >/dev/null 2>&1; then
  o=$(node $FX/browser_guard.test.js "$(cd $S && pwd)/qa_browser_guard.js" 2>&1)
  has "browser guard: outside host blocked" "host evil.com is not allowed" "$o"
  has "browser guard: write needs undo" "needs an undo text" "$o"
  has "browser guard: fence/risky path blocked" "risky word" "$o"
  has "browser guard: E3 and unknown class read only" "E3 is read only" "$o"
  has "browser guard: only 2 of 7 calls were sent" "SENT=2 LEDGER=7" "$o"
else echo "SKIP browser guard (node not installed)"; fi

echo
echo "TOTAL checks: $n, failed: $fails"
rm -rf "$T"
exit $fails
