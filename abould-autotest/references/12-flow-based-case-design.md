# 12 Flow-based case design (business flows first, screens second)

Added in v2.10 after the Netly run: 387 cases covered screens, forms and field limits, but not the business: payment and split, commission, refund, cancellation fee, payout, wallet, dispute, service life cycle, booking life cycle, order states, notifications per state, cross-role effects. Rule of this file: **no case is written before the flow map exists, and no flow is accepted without an end-to-end case, one case per state change and numbers for every money step.** Safety rules of SKILL.md section 0 still win; this file only decides WHAT cases exist.

## Contents
1. Why screen-by-screen cases fail
2. Step 0: the flow map (`qa/flows.csv` and `qa/flows.md`)
3. Finding the hidden rules when there is no PRD
4. Turning flows into cases (six techniques)
5. Money cases: oracle, assumptions, invariants
6. Case library for marketplaces, payments and bookings
7. Writes: write the case anyway, then run it or plan it
8. Lint rules (what `scripts/check_cases.py` checks)
9. Lead self-review questions
10. Sources

## 1. Why screen-by-screen cases fail
- An inventory lists what is on screen. A business flow is what the product is FOR (a client pays, the provider is paid, the platform keeps a share). Walking every button gives 100 percent "inventory coverage" and 0 percent business coverage.
- A screen in its empty state proves little: "Wallet shows 0.00" passes on an app whose payment is broken. The cases that find money bugs need data in the system (an order, a payment, a refund).
- Cases that need writes are the main journey. Leaving them out because writes are risky inverts the risk model. Write them, then run them where it is safe (section 7).
- Generic expected results ("works as the product rules say") cannot fail, so they cannot find anything.

## 2. Step 0: the flow map (mandatory, before any case)
Write two files in `qa/`. The lead owns them; testers do not start before both exist.

**`qa/flows.csv`** (read by `check_cases.py --flows`). Columns:
`flow_id, name, kind, priority, actors, states, transitions, money, needs_write, assumptions, source`
- `kind`: `journey` (end to end for one goal), `state_machine` (an entity with states), `money` (value moves), `cross_role` (an action by one role changes what another sees), `permission`.
- `transitions`: `from>to` separated by `;`. A leading `!` marks an invalid move that must be refused (`!completed>requested`). Every token needs a case with `transition` equal to it.
- `money`: `yes` if any amount, fee, tax, balance or payout is involved. Such flows need numeric cases (section 5).
- `needs_write`: `yes` if a case changes data. It never removes the flow; it only sets `env_need` on its cases (section 7).
- `assumptions`: ids from the assumption register in `flows.md` (A-01...). `source`: `PRD`, `observed`, `reconstructed`, `owner`.

**`qa/flows.md`** has these headings, filled from the PRD, code and live app (a heading with nothing under it says "none found, because ..."):
1. **Actors and accounts** (visitor, each role, admin, system/jobs, third parties) and the test accounts each flow needs (one per acting role plus a counterpart).
2. **Entities** (service/listing, booking/order, payment, wallet, payout, dispute, review, chat thread, notification) with their key fields and who owns them.
3. **State machines**, one table per entity: state, who can move it, to which state, trigger, side effects (money, notification, chat message, other role's screen). Include timeouts (auto-expire, auto-complete) and terminal states.
4. **Money flow**: who pays what, when (authorize, capture, hold), who receives what, platform commission (rate, base: before or after tax), taxes, fees, refunds, payouts, minimums, currency and rounding rule. One worked example with exact numbers.
5. **Cross-role effects matrix**: rows = action by role A, columns = what role B sees (list, detail, count, notification, chat, balance) and what the public sees.
6. **Assumption register** `A-01...`: every rule you did not read from a document (commission 10 percent, refund goes to wallet, 24 h cancellation window...). Each has the value used in cases, how you found it (observed, industry default, guess), and the owner question. The owner sheet shows the top ones. A wrong assumption changes expected values, never case structure.
7. **Major flow coverage table** (generated, never typed): output of `check_cases.py --flows`, pasted into the report.

A flow map with no money flow, no state machine or no cross-role matrix is rejected for any app that has accounts of two or more roles or takes payment.

## 3. Finding the hidden rules when there is no PRD
Reconstruct, label "reconstructed", and register each rule as an assumption.
- **Tabs and filters are states.** Order tabs (Active, Completed, Cancelled) and job tabs (Upcoming, In Progress, Completed, Cancelled) show the state list. Dispute tabs (Open, Under Review, Resolved) show another machine. Status chips and badges give more.
- **Buttons are transitions.** Accept, Decline, Start, Complete, Cancel, Reschedule, Withdraw, Request Service: each is an arrow in a state machine, with a role that owns it.
- **Money screens are the money flow.** Wallet, earnings, payouts, refunds, invoices, "taxes are added when paying", price fields (hourly, minimum, extra hour) give the formula. Read every number and note on them.
- **Empty states and disabled buttons tell rules** (Withdraw disabled at 0.00, "No professionals found", date strip with a disabled day).
- **Copy, legal pages and FAQ** state refund and cancellation policy, fees, payout timing, dispute windows. Quote them as the source.
- **Network calls and bundles** (read only) show field names (`status`, `commission`, `platformFee`), enums and endpoints that the UI hides.
- **Domain defaults.** Use the standard model of the product type (marketplace: charge, hold, release on completion, commission, payout, refund, dispute; booking: request, accept, reschedule, start, complete, review, cancel, no-show). Mark them "industry default".
- **Ask once, in the owner sheet**, the 5 to 8 questions whose answers change expected numbers (commission rate and base, who holds funds, refund destination, cancellation fee windows, payout minimum and delay, dispute window, who bears taxes). Never wait for the answer: the cases are written with the assumption and a note.
- **Oracle precedence** is unchanged (SKILL.md section 1): chat, PRD, ticket, live behaviour, Figma, code. Live behaviour gives evidence of intent, not truth.

## 4. Turning flows into cases (six techniques, in this order)

**4.1 End-to-end journey (one per flow, P0/P1 flows mandatory).** `case_kind=e2e`. Steps cross every role and every surface the flow touches, with exact data, and check the state and the numbers at every hop (UI, second role's UI, notification, chat, balance). Minimum journeys for a marketplace: happy path to completion with payment and payout; cancelled path with refund; disputed path with partial refund. Use the oracle ladder (SKILL.md 2b item 10) at each hop.

**4.2 State-transition cases.** For each state machine in flows.md: one case per valid transition (`case_kind=transition`, `transition=from>to`), one NEGATIVE case per invalid pair that matters (`case_kind=negative`, `transition=from>to`; the flow row carries the `!` and the case does not), and a case for each side effect of the transition. Add a "0-switch" path (every transition once), and a longer path through the risky states (accept, reschedule, cancel, refund). A transition's case checks: new state in BOTH roles' lists, the old list no longer shows it, notification to the counterpart, chat or history entry, money effect, and refusal when the wrong role or the wrong state tries it (use the second account or a stale tab).

**4.3 Decision tables for rules.** Any rule with 2 or more conditions (cancellation fee, refund amount, tax by province, who can cancel when) gets a table in `flows.md`, one row per combination, and ONE case per row (`case_kind=decision`) with the numeric result. Collapse only identical outcomes and say so. Example conditions for a cancellation fee: who cancels (client, provider, system) x state (requested, accepted, in progress) x time to start (more than 24 h, 2 to 24 h, under 2 h, after start).

**4.4 Equivalence classes and boundary values** (`case_kind=boundary`) for every number and every text with a rule: price, hours, minimum, percent, quantity, withdrawal amount, text lengths, dates, time windows. For each limit L test L-1 unit, L, L+1 unit, plus zero, negative, decimal with comma, three decimals, very large, and empty. Money units: 0.01. Times: minute before, exact, minute after. Where the limit is unknown, find it (type 300 characters, record where it stops) and record the measured limit as the oracle, then compare with the same field on the edit screen and on the client's view.

**4.5 Combinations** (pairwise) for settings that interact (category x pricing mode x service-address type x payment method x role). Generate all-pairs rather than the full product; keep the table in `flows.md`. Do not pairwise money formulas: use decision tables there.

**4.6 Cross-role and propagation cases** (`case_kind=crossrole`): for each row of the cross-role matrix, one case with two accounts open: role A acts, role B refreshes and the case checks list, detail, counts, badge, notification, chat, balance, and the public view. Include the delayed or stale view (role B has the old page open and acts on stale data).

**Risk ordering.** Priority P0 = money, state changes that move money, permissions between roles, and the main journey of each primary role. P1 = the other lifecycle transitions and cross-role effects. Depth by priority follows T8. A flow's priority is the maximum priority of its cases.

**Required fields for every case** (T8): `preconditions` (accounts, entity state, balances, clock, with ids), `steps` (numbered, exact clicks and values, 3 to 12 steps, never a copy of the title), `test_data` (exact values: names, amounts, hours, dates, card or sandbox method), `expected` (observable values, see 4.7), `flow_ref`, `case_kind`, `transition` (when it tests one), `env_need`, and for blocked cases `blocked_reason` plus `unblock_ask`.

**4.7 Observable oracle.** Expected result = what a tester can see or read, with the value: a status word in both roles' lists, an amount with two decimals, a percent, a count, a quoted message, a disabled control with its reason, an HTTP code, a line in the history with its amount and sign. Never "works", "meets the standard", "as the product rules say". For money give the arithmetic once in `test_data` or `expected` (`2 h x 40.00 = 80.00`).

## 5. Money cases: oracle, assumptions, invariants
- **Independent oracle.** Compute expected values with a small script or table from the assumption register, never from what the screen shows (141.A in `01-functional-process-specialized.md`). Put the formula in `flows.md`. Keep the script in `qa/tests/`.
- **Fixed formula template** (replace with the product's rule): `subtotal = sum(line items)`; `tax = round_half_up(subtotal x tax_rate, 0.01)`; `total = subtotal + tax`; `commission = round_half_up(subtotal x c, 0.01)`; `provider_share = subtotal - commission` (so the parts always add up); `refund <= paid`; `fee_on_cancel = f(window)`. State the rounding mode and where rounding happens (per line or on the total).
- **Invariants to check after EVERY money case** (these catch the bugs a single screen cannot):
  I1 `total_paid = subtotal + tax`.
  I2 `commission + provider_share = subtotal` (to the cent).
  I3 `refunded_total <= total_paid`, and each partial refund keeps the remainder correct.
  I4 `provider balance = sum(shares released) - sum(withdrawals paid or pending) - sum(clawbacks)`; never negative unless the rule allows it.
  I5 `client wallet = sum(credits) - sum(debits)`; the history lines add up to the balance.
  I6 Totals on both roles' screens, notifications, emails and receipts show the same number for the same order.
  I7 Replaying the same request, webhook or button press changes nothing the second time (exactly one charge, one refund, one payout).
  I8 After any cancellation or refund, platform commission and tax are reversed in the same proportion as the amount.
- **Rounding set (always include):** a price whose tax has a half cent (0.50 x 13 percent = 0.065 gives 0.07 with half-up), a price where commission has a repeating decimal (33.33 x 10 percent), the largest price allowed, three-line orders where per-line and total rounding differ, and (when the market has them) zero-decimal or three-decimal currencies.
- **Tax by place** where the market has regional tax (for example Canadian provinces): one decision row per region of the test addresses, using the rates in the market profile; the rate source is an assumption until the owner confirms.
- **Idempotency and concurrency:** double click on Pay, Withdraw, Refund; two tabs; retry after timeout; webhook replay and out-of-order events (test mode tools exist: for Stripe, test cards, CLI event resend, test clocks). Exactly one effect.
- **Gateway test mode** (SKILL.md section 0 rule 3): only with test keys, only published test cards or sandbox methods. For Stripe-type gateways the standard cases are: success, generic decline, insufficient funds, expired card, 3D Secure required and failed, async refund failure, dispute (see `06-payment-gateways.md` and type 136). If the app uses another gateway, find its sandbox methods first.
- **Marketplace charge models** change who is debited on refund and dispute (platform or connected account); state the model in `flows.md` so refund and dispute cases carry the right expected balance (see sources).

## 6. Case library (adapt names, numbers and roles; delete nothing silently)
Each row is a case skeleton. `K` = case_kind. Every row needs a concrete version in `cases.csv` (section 4 required fields). P0 unless marked.

### 6.1 Payment (flow kind money)
| Case | K | Data and expected (example numbers: 40.00/h, 2 h, tax 13 percent, commission 10 percent) |
|---|---|---|
| Pay success, card | e2e | Subtotal 80.00, tax 10.40, total 90.40 charged once; order moves to the paid/accepted state only after server confirmation; receipt shows 90.40 |
| Decline (generic, insufficient funds, expired) | negative | Message shown, order unpaid, no hold, retry with a good card works, one charge only |
| 3D Secure succeeds / fails / dialog closed | negative | Order unpaid after fail or cancel; success pays 90.40 once |
| Pay point (on request, on accept, on complete) | decision | Charge or hold appears at the documented moment, amount equals the quote |
| Amount integrity | negative | Amount, currency, hours tampered in the request: refused or recalculated server side |
| Double click Pay, two tabs, back button, refresh on result | negative | One charge, one order |
| Network drop after success | negative | Reopen: order is paid, no second charge |
| Saved card reuse and removal | P1 | Charge uses the saved method; deleted card is not offered |
| Payment after the request expired or the service was paused | negative | Refused or refunded 90.40, with a message |

### 6.2 Split, commission and tax (decision table)
Rows: (hourly, minimum hours, extra-hour rate, hours booked) x (tax region) x (commission rate). At least: hours = minimum, minimum + 1, large; smallest price (0.50 x 1 h: tax 0.07, commission 0.05, share 0.45); repeating decimal (33.33 x 3 h: subtotal 99.99, tax 13.00, commission 10.00, share 89.99); largest price; each tax region. Each row checks the client quote, the provider's pre-accept preview, the order detail on both sides, the receipt, and (after completion) the provider balance. Plus: commission changed by admin affects only new orders; commission on cancellation fees; tip, if the product has one.

### 6.3 Refund
Full refund before acceptance, after provider cancel, after provider no-show; partial refund by dispute (example 50 percent of 80.00 = 40.00, tax and commission reversed in proportion: tax 5.20, commission 4.00); sum of partial refunds above the total refused; refund idempotent; refund after the provider already withdrew (balance rule); refund destination (card or wallet) and its history line; refund failure (async) handling; refund notification and email with amount.

### 6.4 Cancellation fee (decision table)
Rows: who cancels x state x time window. Exact boundaries (24 h 01 min, 24 h 00 min, 23 h 59 min; 2 h). For each: client refund, fee, commission on the fee, provider credit, notification text. Include provider cancels (client refunded in full, provider penalty if any), system expiry (no response in the window), and reschedule instead of cancel.

### 6.5 Payout and withdrawal
Set up payout method (owner-only bank step: `unblock_ask`), balance split into pending and available, withdraw boundaries (0, below minimum, minimum, whole balance, balance + 0.01, negative, 2-decimal rule, empty), double submit, two parallel withdrawals, states (pending, paid, failed) and the failed payout returns the money, history lines, bank-detail change blocks or delays payout, KYC not approved blocks payout, balance after refund or dispute.

### 6.6 Wallet (client side)
Starting balance, credit from refund, use of balance at checkout (balance covers part, the card the rest: 20.00 + 70.40), withdraw of balance, history sorted and complete, balance cannot go negative, concurrent use in two tabs.

### 6.7 Dispute
Open on a completed order only; window boundary (day N and N+1); reason and text limits; evidence upload limits; one open dispute per order; appears Open for both roles and in notifications; provider response; admin or system moves it Under Review; resolutions (full refund, partial refund with amount, rejected) each with the money effect and both roles' balances; dispute holds the provider's payout of that order; closed dispute cannot be reopened; counts in provider performance.

### 6.8 Service (listing) creation and life cycle (provider)
Create with all steps (category, details, pricing, availability/area, publish), each step's required fields and boundaries (title, description, price 0, 0.01, 0.50, 9999.99, 10000.00, negative, comma, three decimals; minimum hours 0, 1, 24, 25; extra-hour rate negative); Go Live on and off; saved state label; visible to a client only when published and the provider is eligible; edit price (existing bookings keep their quoted price; new quote uses the new price); edit category; pause (hidden from client list, search and detail within the stated delay; existing accepted bookings stay); resume; delete (refused or handled when future bookings exist; gone from client views and deep links show not-found); duplicate titles; image upload limits; HTML and script in text shown as text; service limit per provider; search and category filter find it by title, category and subcategory; paused and deleted ones do not.

### 6.9 Availability and booking window
Weekly hours, day off, buffer between jobs, "available today" switch, service radius against the client's address (inside, on the edge, outside), minimum notice, two clients taking the same slot (second is refused: concurrency), booking inside the buffer refused, slot disappears after booking and reappears after cancel, time zone and date line, past date, far future limit.

### 6.10 Booking life cycle (state machine, one case per arrow plus invalid moves)
Request submitted; provider accepts; declines (with reason, client refunded); no response and auto-expiry; client cancels before and after acceptance (fee rules); provider cancels; reschedule asked by client, accepted or refused by provider, and the reverse; start job (only on or near the scheduled time, only by the provider); complete (only after start; once); complete twice; review after completion; no-show by client and by provider; dispute after completion. Invalid: accept an accepted order, complete before start, cancel a completed order, act on someone else's order (IDOR), act with a stale page, act after the other side cancelled. Each case checks both roles' lists and counts, notifications, chat entry, money effect, availability effect.

### 6.11 Order states across both roles
A mapping table (state to client tab to provider tab to notification) with a case per state; counts per tab; empty states; sort order; order detail shows id, service, date, address, price breakdown (subtotal, tax, total, status) identical for both roles; pagination with more than one page of orders; deep link to an order of another user is refused.

### 6.12 Notifications and chat per state
For every transition, one row in a matrix (recipient, channel in-app / email / push, exact title or text pattern, link target, unread count change, no notification to the actor, no duplicates, read state). Chat: thread opens at request time, messages arrive on the other side, unread badge, system message per state, closed or read-only after completion or cancellation, message length and HTML boundaries, search. Email checks use the test inbox (SKILL.md 1b item 6).

### 6.13 Reviews and ratings
Only after completion, only by the client of that order, once; stars 1 to 5 and text boundaries; shown on the service and provider pages and star filters; average (5, 4, 4 gives 4.3, one decimal, round half up); cancelled order cannot be reviewed; notification to provider.

### 6.14 Cross-role effects
Pause or delete service, change price, change availability or day off, approve or reject verification, client cancels, provider completes, refund issued, dispute resolved, account deactivated, role switch on the same account with active orders (and booking one's own service), address deleted while used by an order.

### 6.15 Reconciliation and abuse
Ledger invariants I1 to I8 after a batch of 10 mixed orders (paid, cancelled, partly refunded, disputed); sum of provider balances + withdrawals + commission + tax - refunds equals the sum paid; admin or report totals equal user totals; business-logic abuse: own-service booking, price or commission tampering, repeated cancel and rebook to dodge the fee, withdrawing while a dispute is open, IDOR on orders, payments and chats.

### 6.16 Subscriptions, proration, tips, and multi-currency FX
- **Subscriptions & billing lifecycle:** trial start, `trial_will_end` notification, trial conversion to active, renewal success and renewal failure (dunning -> `past_due` -> `unpaid`), cancel at period end vs immediate cancel, pause and resume; upgrade/downgrade mid-cycle proration checked with exact day-count arithmetic (`unused_old_credit` vs `new_period_charge`, see Stripe Billing testing docs).
- **Tips & gratuities (marketplace/delivery):** tip added before and after completion, 100 percent of tip goes to provider (commission 0 percent on tip unless documented otherwise), tax excluded from tip unless required by jurisdiction, refund rule on tip (full cancel vs partial service dispute).
- **Multi-currency & FX:** display currency vs settlement currency, ISO 4217 minor units (0-decimal JPY/MNT, 2-decimal USD/CAD/INR, 3-decimal KWD/BHD), FX rate locked at order/quote time so a later rate change never alters an active booking, refund uses the original transaction rate or explicitly documented policy without silent cent drift.

## 7. Writes: write the case anyway, then run it or plan it
1. **Write every case.** Never drop a flow because it needs writes, money or a second account. The flow map and the coverage table must show the full set.
2. **Set `env_need`** on each case: `none` (read only), `two_accounts` (act and receive), `writes` (creates data on a test environment the project allows), `test_payment_mode` (gateway test keys or sandbox method), `admin_access` (approve, resolve, set rates), `clock` (time-gated: window boundaries, auto-expiry), `owner_rule` (needs an owner answer for the expected value), `real_bank` (owner-only bank step).
3. **Run what the environment allows.** On E0/E1 where the owner confirmed a test server, creating throwaway accounts, services, bookings between two of your own accounts, chats and cancellations is allowed by the project and is not parked on the owner (SKILL.md 0 and the stop gate). Do not block a case because it "writes" when both sides are your own tagged accounts. Run them with tags and cleanup (rules 9 and 16).
4. **Block only for a real reason**, with `status=blocked`, `blocked_reason` from the existing codes (`needs_creds` password or second login, `needs_go_ahead` payment test mode or money movement the owner must approve, `needs_backend` admin or database or clock, `needs_device`, `other`) and `unblock_ask` = the exact thing the owner gives ("Test card or sandbox method for gateway X; confirm the gateway is in test mode"; "Admin sign-in to approve provider QA-PROV-A"). The lead batches the asks into one owner message and one line in `qa/asks.jsonl`.
5. **Plan the safe place** for what stays blocked: test mode, sandbox, second account, a local build, a fake clock, a cleanup script. Say it in `unblock_ask` or the report's "Not tested" table.
6. **Never** press fenced buttons (real payouts, real bank details, a real provider's listing). Write the case and mark it `real_bank` or `third_party`.
7. **Report:** the report keeps the Major flow coverage table (flow, priority, cases, e2e, transitions covered, run, passed, failed, planned-blocked with ask). A flow with no run case is shown in red and the verdict says "Not assessed: <flow>".

## 8. Lint rules (what `scripts/check_cases.py` checks)
Run: `python3 -I scripts/check_cases.py --cases qa/cases.csv --inventory qa/inventory.csv --requirements qa/requirements.csv --flows qa/flows.csv [--cases qa/cases_flow_new.csv] [--case-review qa/case-review.md] [--strict-lint]`.
| Rule | Level |
|---|---|
| Each P0/P1 flow has a case_kind=e2e case | error (warning for P2/P3) |
| Each transition token has a case with that `transition`; each `!` token has a negative case | error |
| Each case `flow_ref` exists; cases file has a `flow_ref` column when `--flows` is used | error |
| Money flow: expected has an amount with 2 decimals or a percent; test_data has numbers; flow has a decision or boundary case | error |
| Money arithmetic equations (`a x b + c = total`), `subtotal + tax = total`, `commission + share = subtotal`, and single-rate tax/commission math match `ROUND_HALF_UP` (`--verify-money`, auto-enabled with `--flows`) | error |
| `qa/case-review.md` (`--case-review`) answers all 12 self-review questions with substantive text | error |
| status blocked has a valid `blocked_reason` and an `unblock_ask` (when those columns exist) | error |
| Title equals steps; empty steps | warning (error with `--strict-lint`) |
| Generic oracle phrase; P0/P1 expected with no observable token | warning (error with `--strict-lint`) |
| P0/P1 without test_data or preconditions | warning |
| Money-looking case without a number in expected | warning (error with `--strict-lint`) |
| Money-looking cases exist and no `--flows` file | warning |
| Blocked cases with a reason and an ask do not count toward the blocked-share cap | rule |

## 9. Lead self-review questions (answer all, in `qa/case-review.md`, before cases are accepted)
1. Name the 5 things this product exists to do. Which flow and which e2e case covers each?
2. Where does money move? Draw it: who pays, who holds, who receives, when. Which case checks each arrow with a number?
3. Which entities have states? Is every arrow a case and every forbidden arrow a negative case?
4. For each action by role A, which screen of role B changes? Which case opens both?
5. What does each state change send (notification, email, chat line)? Which case reads it?
6. Which numbers can be wrong by one cent, one hour or one day? Which boundary and rounding cases exist?
7. What happens twice (double click, retry, replay)? Which case proves exactly once?
8. Which cases were skipped because they "need writes"? Show them written, with `env_need`, and what runs now.
9. How many cases have a title equal to the steps, or a generic expected result? (must be 0 for P0/P1)
10. Which expected values rest on an assumption? Are they in the register with an owner question?
11. If the owner opens only the money cases, can he tell what is checked and with which numbers?
12. What would a real customer lose first if this release were wrong? Is that flow P0 with negative cases?

## 10. Sources (checked at the time of writing; thresholds and examples here are defaults, not law)
- ISTQB-style black-box techniques (equivalence partitioning, boundary values, decision tables, state transition, use case): https://www.tsg-training.co.uk/uk/blog/demystifying-istqb-test-design-techniques ; ISTQB Test Analyst syllabus v3.1.2: https://www.istqb.org/wp-content/uploads/2024/11/ISTQB_CTAL-TA_Syllabus_v3.1.2.pdf
- Given/When/Then and scenario outlines with example tables: https://cucumber.io/docs/gherkin/reference/
- Risk-based testing (likelihood and impact decide order and depth): https://en.wikipedia.org/wiki/Risk-based_testing
- Combinatorial (t-way, pairwise) testing: https://csrc.nist.gov/projects/automated-combinatorial-testing-for-software/faqs
- Stripe Connect charge types, refunds and disputes by charge type: https://docs.stripe.com/connect/charges ; destination charges: https://docs.stripe.com/connect/destination-charges ; application fees: https://docs.stripe.com/connect/application-fees ; test cards: https://docs.stripe.com/testing
- Payment flow testing (idempotency, rounding and currency units, reconciliation, state transitions, replayed webhooks): https://www.deviqa.com/blog/transaction-accuracy-testing-how-to-validate-payment-flows-end-to-end/
- Marketplace reconciliation (match each split to its order, net = gross - refunds - commission - fees, holds and reserves logged): https://tipalti.com/blog/marketplace-payment-reconciliation/
- Testing a product with no documentation (reconnaissance and fast evaluation): James Bach, "Testing Without a Map" (listed at https://www.satisfice.com/blog/archives/tag/test-oracles; post body not read).
