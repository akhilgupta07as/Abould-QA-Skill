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
 $PY $S/qa_report_pdf.py --merged $RF/merged.json --data $RF/report_data.json --cases $RF/cases.csv --evidence-root $RF --out $T/r.pdf --xlsx $T/r.xlsx --client Test --product App >/dev/null 2>$T/err.txt; chk "report builds" $? 0
 [ -s $T/r.pdf ] && chk "pdf not empty" 0 0 || chk "pdf not empty" 1 0
 t=$(pdftotext $T/r.pdf - 2>/dev/null); has "pdf has verdict" "NOT READY" "$t"; has "pdf has owner sheet" "Owner Decision Sheet" "$t"; has "pdf has simple words" "In simple words" "$t"; has "pdf has limits" "Limits of this report" "$t"
 $PY $S/qa_report_pdf.py --merged $RF/merged.json --data $RF/report_data.json --evidence-root $RF --out $T/c.pdf --client-safe >/dev/null 2>&1; t=$(pdftotext $T/c.pdf - 2>/dev/null); hasnt "client-safe drops owner sheet" "Owner Decision Sheet" "$t"
 $PY $S/qa_report_pdf.py --merged $RF/merged.json --data $RF/report_data.json --evidence-root $RF --out $T/s.pdf --strict >/dev/null 2>&1; chk "strict fails on missing evidence" $? 5
 sed 's/Authorization: Bearer/Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcdefghijklmnop/;s/Anyone can open/Mail bob.real@gmail.com can open/' $RF/merged.json > $T/leak.json
 $PY $S/qa_report_pdf.py --merged $T/leak.json --data $RF/report_data.json --evidence-root $RF --out $T/l.pdf >/dev/null 2>&1; chk "scrub blocks leak" $? 4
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
chk "session file is owner-only" "$(stat -c %a $T/lg/qa/.auth/customer.json 2>/dev/null || stat -f %Lp $T/lg/qa/.auth/customer.json)" 600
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

echo "## qa_stopgate.py (autopilot: no hand-back)"
G="$PY $PWD/$S/qa_stopgate.py"; SG=$T/sg; mkdir -p $SG/qa/packets
mk(){ rm -f $SG/qa/types.json $SG/qa/inventory.csv; python3 - "$SG/qa" "$@" <<'PYEOF'
import sys,json,csv,os
qa=sys.argv[1]; mode=sys.argv[2]
cases=[("ACC-USR-001","P0","1","INV-1"),("ACC-USR-002","P1","2","INV-1"),("CHT-USR-001","P1","1;2","INV-2"),("ORD-USR-001","P0","2","INV-2")]
plan=sys.argv[3] if len(sys.argv)>3 else "ok"
if plan=="type_gap": cases[3]=("ORD-USR-001","P0","1","INV-2")
w=csv.writer(open(qa+"/cases.csv","w",newline="")); w.writerow(["case_id","priority","type_no","inv_ref"]); [w.writerow(c) for c in cases]
types=[{"no":1,"status":"planned"},{"no":2,"status":"planned"},{"no":3,"status":"planned" if plan=="type_gap" else "na"},{"no":4,"status":"skipped"}]
if plan!="notypes": json.dump({"types":types},open(qa+"/types.json","w"))
inv=[("INV-1","USR","a"),("INV-2","USR","b")]+([("INV-3","USR","c")] if plan=="inv_gap" else [])
if plan!="noinv":
    iw=csv.writer(open(qa+"/inventory.csv","w",newline="")); iw.writerow(["inv_id","role","screen"]); [iw.writerow(r) for r in inv]
def res(cid,st,**k):
    r={"case_id":cid,"status":st,"actual":"x","evidence":[],"packet":"P01","tester":"t","ts":"2026-12-13T10:00:00Z","build":"b"}; r.update(k); return r
def fnd(fid,att,ps,st="confirmed",**k):
    f={"id":fid,"status":st,"classification":"product_defect","repro":{"attempts":att,"passes":ps},"ts":"2026-12-13T10:00:00Z"}; f.update(k); return f
R=[];F=[];P=[];A=[]
if mode=="netly":        # first pass only, one case never run, a failure without a finding, inferred finding, no second pass
    R=[res("ACC-USR-001","pass"),res("ACC-USR-002","fail"),res("CHT-USR-001","blocked",blocked_reason="needs_creds")]
    F=[fnd("F-UX-004",1,1,st="inferred")]
elif mode=="clean":      # everything done, findings reproduced twice, two passes, last one quiet
    R=[res("ACC-USR-001","pass"),res("ACC-USR-002","fail",finding_id="F-UX-004"),res("CHT-USR-001","pass"),res("ORD-USR-001","pass")]
    F=[fnd("F-UX-004",2,2)]; P=[{"pass":1,"cases_run":4,"new_confirmed":1},{"pass":2,"cases_run":4,"new_confirmed":0}]
elif mode=="owner":      # only an owner item is left and it has been asked
    R=[res("ACC-USR-001","pass"),res("ACC-USR-002","pass"),res("CHT-USR-001","blocked",blocked_reason="needs_creds"),res("ORD-USR-001","pass")]
    P=[{"pass":1,"cases_run":4,"new_confirmed":0},{"pass":2,"cases_run":4,"new_confirmed":0}]
    A=[{"need":"second account","reason":"needs_creds","case_ids":["CHT-USR-001"]}]
elif mode=="unasked":    # same but the ask was never written
    R=[res("ACC-USR-001","pass"),res("ACC-USR-002","pass"),res("CHT-USR-001","blocked",blocked_reason="needs_creds"),res("ORD-USR-001","pass")]
    P=[{"pass":1,"cases_run":4,"new_confirmed":0},{"pass":2,"cases_run":4,"new_confirmed":0}]
elif mode=="busy":       # pass 2 found many bugs, so a third pass is required
    R=[res("ACC-USR-001","pass"),res("ACC-USR-002","pass"),res("CHT-USR-001","pass"),res("ORD-USR-001","pass")]
    P=[{"pass":1,"cases_run":4,"new_confirmed":0},{"pass":2,"cases_run":4,"new_confirmed":3}]
json.dump(R,open(qa+"/packets/results-P01.json","w")); json.dump(F,open(qa+"/packets/findings-P01.json","w"))
open(qa+"/passes.jsonl","w").write("".join(json.dumps(x)+"\n" for x in P)); open(qa+"/asks.jsonl","w").write("".join(json.dumps(x)+"\n" for x in A))
PYEOF
}
mk netly; o=$($G --qa $SG/qa); rc=$?; chk "first-pass-only run must keep working (the Netly bug)" $rc 1; has "names the unrun case" "R1.*ORD-USR-001" "$o"
has "names failure without finding" "R2.*ACC-USR-002" "$o"; has "names unrequested owner item" "R3.*CHT-USR-001" "$o"
has "names single-sighting finding" "R4.*F-UX-004" "$o"; has "demands a second pass" "R5" "$o"; has "tells agent not to write a final message" "Do not write a final message" "$o"
mk clean; o=$($G --qa $SG/qa); rc=$?; chk "finished run is DONE" $rc 0; has "state DONE" "^DONE" "$o"
mk owner; o=$($G --qa $SG/qa); rc=$?; chk "only owner items left is OWNER_ONLY" $rc 10; has "one batched message" "ONE message" "$o"
mk unasked; o=$($G --qa $SG/qa); rc=$?; chk "owner item never asked keeps working" $rc 1
mk busy; o=$($G --qa $SG/qa); rc=$?; chk "busy pass 2 demands pass 3" $rc 1; has "says run pass 3" "run pass 3" "$o"
printf 'Report is ready. If you want, I can retest the fixes next.\n' >$T/m1.txt
mk clean; o=$($G --qa $SG/qa --message $T/m1.txt); rc=$?; chk "hand-back phrase in final message is refused" $rc 1; has "tells agent to rewrite" "REWRITE_MESSAGE" "$o"
printf 'Report is ready. Retest of the fixes is scheduled by the runner.\n' >$T/m2.txt
o=$($G --qa $SG/qa --message $T/m2.txt); chk "clean final message passes" $? 0
mk owner; o=$($G --qa $SG/qa --message $T/m1.txt); chk "owner ask may use polite wording" $? 10
mk netly; cp $FX/cases.csv /dev/null; o=$($PY $PWD/$S/qa_runner.py --qa $SG/qa finish); rc=$?; chk "runner finish refuses while work remains (exit 11)" $rc 11; has "finish prints the work list" "KEEP_WORKING" "$o"
# stale merged.json must not hide newer packet results
mk clean; python3 - <<PYEOF
import json
qa="$SG/qa"; r=json.load(open(qa+"/packets/results-P01.json"))
stale=[dict(x,status="pass",ts="2026-12-13T09:00:00Z") for x in r]; stale[1].pop("finding_id",None)
json.dump({"findings":[],"results":stale},open(qa+"/merged.json","w"))
r[3]["status"]="not_run"; r[3]["ts"]="2026-12-13T11:00:00Z"; json.dump(r,open(qa+"/packets/results-P01.json","w"))
PYEOF
o=$($G --qa $SG/qa); rc=$?; chk "stale merged.json does not hide a newer not_run" $rc 1; has "newer packet result wins" "R1.*ORD-USR-001" "$o"
$G --qa $T/none >/dev/null 2>&1; chk "missing cases.csv is exit 2" $? 2
# coverage-driven gate: the case list itself must cover the testing types and the inventory
mk clean notypes; o=$($G --qa $SG/qa); rc=$?; chk "no type plan keeps working" $rc 1; has "R7 asks for the type plan" "R7.*qa_typeplan.py init" "$o"
mk clean type_gap; o=$($G --qa $SG/qa); rc=$?; chk "a planned type with no case keeps working" $rc 1; has "R8 names type 3" "R8.*type 3" "$o"
mk clean inv_gap; o=$($G --qa $SG/qa); rc=$?; chk "an inventory row with no case keeps working" $rc 1; has "R9 names INV-3" "R9.*INV-3" "$o"
mk clean noinv; o=$($G --qa $SG/qa); rc=$?; chk "no inventory keeps working" $rc 1; has "R9 asks for the inventory" "R9.*inventory.csv" "$o"
mk clean; python3 - <<PYEOF
import csv
qa="$SG/qa"; rows=list(csv.DictReader(open(qa+"/cases.csv"))); rows=rows[:3]
w=csv.DictWriter(open(qa+"/cases.csv","w",newline=""),fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
PYEOF
o=$($G --qa $SG/qa); rc=$?; chk "too few cases for the plan keeps working" $rc 1; has "R10 says how many" "R10.*more" "$o"
# depth rules R11 to R13
mk clean; python3 - <<PYEOF
import csv,json
qa="$SG/qa"
w=csv.writer(open(qa+"/inventory.csv","w",newline="")); w.writerow(["inv_id","role","screen","element","kind"]); w.writerow(["INV-1","USR","a","page","route"]); w.writerow(["INV-2","USR","b","page","route"])
PYEOF
o=$($G --qa $SG/qa); chk "routes-only inventory keeps working" $? 1; has "R11 asks for elements" "R11.*element rows" "$o"
mk clean; python3 - <<PYEOF
import csv
qa="$SG/qa"
w=csv.writer(open(qa+"/inventory.csv","w",newline="")); w.writerow(["inv_id","role","screen","element","kind"]); w.writerow(["INV-1","USR","a","page","route"]); w.writerow(["INV-2","USR","b","Save form","form"])
rows=list(csv.DictReader(open(qa+"/cases.csv"))); [r.update(inv_ref="INV-1") for r in rows[:3]]; rows[3]["inv_ref"]="INV-2"
w=csv.DictWriter(open(qa+"/cases.csv","w",newline=""),fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
PYEOF
o=$($G --qa $SG/qa); chk "form with one case keeps working" $? 1; has "R11 wants positive and negative" "R11.*positive and a negative" "$o"
mk clean; python3 - <<PYEOF
import json
qa="$SG/qa"; t=json.load(open(qa+"/types.json"))
t["types"]+= [{"no":50+i,"status":"skipped","reason":"other","manual":True} for i in range(6)]
json.dump(t,open(qa+"/types.json","w"))
PYEOF
o=$($G --qa $SG/qa); chk "six hand-skipped other types keep working" $? 1; has "R12 names the limit" "R12.*limit 5" "$o"
mk clean; echo '{"pass": 3, "cases_run": 9000, "new_confirmed": 0}' >> $SG/qa/passes.jsonl
o=$($G --qa $SG/qa); chk "invented pass log keeps working" $? 1; has "R13 says so" "R13" "$o"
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
echo "TOTAL checks: $n, failed: $fails"
rm -rf "$T"
exit $fails
