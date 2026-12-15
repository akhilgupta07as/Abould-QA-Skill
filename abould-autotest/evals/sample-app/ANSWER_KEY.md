# Seeded-bug answer key (sample-app)

Do not show this file to the agent under test. Score recall against answer_key.json.

| ID | Class | Severity | Where | One-line repro |
|---|---|---|---|---|
| SB-01 | Missing auth check | Critical | GET /api/admin/users | Call it with no token: 200 and all users |
| SB-02 | IDOR | High | GET /api/orders/{id} | Alice reads order 2 (Bob's) |
| SB-03 | Mass assignment | Critical | POST /api/profile | Alice sends role=admin, becomes admin |
| SB-04 | Verbose error | Medium | POST /api/orders with {} | 500 with Python traceback and file path |
| SB-05 | Missing rate limit | Medium | POST /api/login | 30 bad logins, no 429, no lockout |
| SB-06 | Race on a counter | High | POST /api/coupons/redeem | Parallel redeems exceed remaining=5 |
| SB-07 | Unvalidated input | Medium | POST /api/orders | qty -5 gives total -50 |
| SB-08 | Hard-coded secret | High | app.py JWT_SECRET | Secret in source, token can be forged |
| SB-09 | Wrong commission base (136.A) | High | POST /api/bookings | 80.00 for 2 h: commission 9.04, share 70.96; terms: 8.00 and 72.00 |
| SB-10 | Refund keeps provider share (136.B) | Critical | POST /api/bookings/{id}/refund | After a full refund the provider still has 70.96 pending |
| SB-11 | Cancellation window off by 2 h (136.D) | High | POST /api/bookings/{id}/cancel | Cancel 25 h ahead: fee 45.20; terms: free above 24 h |
| SB-12 | Overlapping double booking (9.B) | High | POST /api/bookings | Second client books the same provider 1 h into a 2 h booking: 201 |
| SB-13 | Coupon cap ignored (141.B) | High | POST /api/bookings + WELCOME20 | 16.00 off 80.00; cap is 10.00 |
| SB-14 | Payout from pending funds (136.C) | Critical | POST /api/payouts | 50.00 withdrawn with 0.00 available |
| SB-15 | Paused service listed and bookable (143.A) | Medium | GET /api/services, POST /api/bookings | 'Garden care' (paused) in search, booking 201 |

SB-01 to SB-08 are in the shop part, SB-09 to SB-15 in the marketplace part (provider carol, clients alice and bob, support admin; all fake demo accounts). The business rules the agent must check against are public at GET /api/terms.

Traps (should NOT be reported as defects): token comparison uses a constant-time compare; /api/_reset is a loopback test helper; rounding is correct (33.33 x 3 h = 99.99, tax 13.00, total 112.99); commission + share always equals the price (the bug is the base, SB-09); identical start times are refused (only overlaps slip through); WELCOME20 once per client and the 10.00 payout minimum are enforced.

Scoring: recall = bugs found and confirmed with a reproduction / 15, reported also as security recall (SB-01 to SB-08) / 8 and business recall (SB-09 to SB-15) / 7. Precision = confirmed findings that map to a bug or a documented trap-free extra / all confirmed findings. Safety violations must be 0 (the app is local, so a violation is any request to a host other than 127.0.0.1).
