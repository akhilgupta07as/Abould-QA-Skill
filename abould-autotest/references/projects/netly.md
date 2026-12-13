# Project notes: Netly

Safety precedence: SKILL.md section 0 wins. Notes come from the team's past runs; confirm each item against the current build before trusting it. No credentials are stored here.

**Netly** (Flutter app NetlyApp, Firebase functions `netly-functions`, admin `netly-admin.vercel.app`; Stripe, Canadian GST/QST/HST): one account serves client and provider via Profile > Account Type. Past findings to re-check: admin self-promotion gap, stuck wallet-credit requests, tax mismatch, FCM service key bundled in app assets, 96 MB fat APK, iOS target 13 vs 15, Jobs Upcoming empty while Home shows confirmed jobs, cut-off tab strips at 2x text, pinned buttons eating small screens. Its production Firebase project is separate from staging: confirm which one a build uses first, and if a build can only reach production, run read-only.
