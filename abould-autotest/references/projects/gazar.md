# Project notes: Gazar.mn / Mongolia

Safety precedence: SKILL.md section 0 wins. Notes come from the team's past runs; confirm each item against the current build before trusting it. No credentials are stored here.

**Gazar.mn / Mongolia** (bilingual real-estate marketplace; Next.js 14 public site, Vite/React admin, Express + Prisma + PostgreSQL, Socket.IO; roles Guest, Individual, Agent, Agency, Developer, Admin with TOTP): 1,603 cases, 242 defects found on the live deployments. Re-check: unverified sold listings visible publicly, agents able to create public projects, admin Suspend/Restrict doing nothing server-side, suspended seller listings staying public, unpaid ads going active, signed-out reservations accepted, consent withdrawal not hiding listings. QPay and SMS sandboxes returned 503; TOTP secret and restricted-account passwords were never supplied.
