# Project notes: Vatan

Safety precedence: SKILL.md section 0 wins. Notes come from the team's past runs; confirm each item against the current build before trusting it. No credentials are stored here.

**Vatan** (restaurant system for China, admin panel plus backend; customer app only in Figma): 1,397 cases, 40 bugs. Re-check: image upload 500s, empty-string logoUrl/avatar rejected, forgot-password sending no request, no parallel request handling, no caching and a 967 KB bundle, huge-number 500s, flat coupon above minimum, no "Seat guests" action, holiday date format DD-MM-YYYY vs YYYY-MM-DD (SYS-006), overnight hours rejected, demo auto-seed on boot. Admin allows one session per account. Test data named "QA Test"; push "Send now" never sent. Keep code-review verdicts in a separate column.
