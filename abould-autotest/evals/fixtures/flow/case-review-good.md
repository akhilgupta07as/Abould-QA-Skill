# Lead self-review of cases

1. Five core goals: service discovery, booking request, payment checkout, completion with payout, and dispute refund are covered by FL-01..FL-03.
2. Money moves from client card on acceptance, held by platform, split 10% commission / 90% share on completion, tested with numeric expectations.
3. Booking state machine has requested, accepted, completed, cancelled, and forbidden transitions such as completed>requested.
4. Cross-role matrix checks provider list, client orders, availability slots, notifications, and wallet balances.
5. Every state change checks notification bell count, message text, and chat system line for the counterpart role.
6. Rounding cases cover 0.50 x 13% = 0.07 half-up, 33.33 x 3 = 99.99, and boundary withdrawal cents.
7. Double-click and parallel replay cases verify idempotency on submit, pay, refund, and withdraw.
8. Write cases use env_need and blocked_reason instead of being omitted silently from the suite.
9. Zero P0/P1 cases have title equal to steps or generic expected text; strict-lint passes cleanly.
10. Assumptions A-01..A-10 are listed in flows.md with their defaults and batched owner questions.
11. Opening only money cases shows exact subtotal, tax, total, commission, and share amounts with 2 decimals.
12. Top customer loss risk is double charge or missing refund; both flows are P0 with negative cases.
