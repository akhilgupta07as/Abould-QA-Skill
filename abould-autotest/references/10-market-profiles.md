# 10. Market profiles (where Abould clients operate)

**Precedence.** SKILL.md section 0 wins over everything here. Staging and test environments only. Never circumvent a regional block: no VPN, proxy-hopping, DNS tricks or other circumvention tools to reach a blocked service or to "see what users see". If a check needs a vantage point you do not have, record `Not testable from here` (with the reason) and hand it to an in-region runner or the owner. Nothing in this file is legal advice: every legal line is a technical check plus "verify with a lawyer, not legal advice".

**Evidence labels.** An item with a source URL was confirmed from that page on 2026-12-13 (search or fetch). An item marked `(unverified)` comes from general knowledge and must be re-checked against an official source before it appears as a finding or as a requirement in a report. Rates, thresholds and dates change: always show the date you checked.

## Contents

1. How to use this file (intake, "not testable from here", in-region runner)
2. China (mainland)
3. Mongolia
4. South Africa
5. United Kingdom and EU
6. India
7. Canada
8. UAE and Gulf (short)
9. USA (short)
10. Cross-market formatting cheat sheet
11. Cross-market test checklist and report wording
12. Unverified-item register

---

## 1. How to use this file

1. At intake, read `markets`, `languages`, `legal_regimes` from `qa/project.yaml` (see `intake-template.yaml`). If missing, infer from the app (store listings, currency, phone prefixes, locale files, domain TLD) and record the assumption.
2. For every market, run the market checklist at the end of its section and the cross-market checklist in section 11. Pull payment detail from `06-payment-gateways.md`, privacy mechanics from `02-security.md` and `01-functional-process-specialized.md` (POPIA, section 157).
3. **Reachability rule.** A cloud runner (data-centre IP) tells you how a service behaves from that data centre, not from the market. Classify every regional claim as one of: `Measured from runner (location, date)`, `Measured by in-region runner / owner device`, `Not testable from here`. Never write "works in China" from a US/EU runner.
4. **In-region runner options** (all need the owner's approval under SKILL.md 17: name, source, size): (a) a test device or emulator on the owner's or client's own in-region network; (b) a cloud runner rented in-region from a mainland provider with the client's ICP-compliant account, used lawfully; (c) a commercial synthetic-monitoring vendor with in-region nodes (for example Catchpoint, Dynatrace, ThousandEyes, Alibaba Cloud monitoring: availability and coverage `(unverified)`); (d) the client's local QA team running the checklist and sending screenshots, HAR files and timings. An "approved proxy" means a commercial, lawful, in-region measurement node approved by the owner in writing, never a tool whose purpose is to evade blocking.
5. What you can still do from outside: static analysis of the bundle and manifest for blocked-dependency usage (Google Fonts, Firebase, Maps, reCAPTCHA, YouTube embeds, FCM, Play Services), a `no-third-party-runtime-dependency` build report, and a fallback-behaviour test where the dependency is blocked at your own test host (for example by a local hosts-file or network rule on your own emulator that you control). Blocking a host on your own test machine to see how the app degrades is allowed. It is simulation, so label it `Simulated block, not measured in region`.
6. Time zones and locale tests run on emulators with locale and time zone set explicitly (`adb shell` settings on your own AVD; browser context `locale` and `timezoneId`).

---

## 2. China (mainland)

### 2.1 Network reachability (most important section)

| Service | Mainland status | Test |
|---|---|---|
| Google (Search, Fonts, APIs, Maps, reCAPTCHA, Analytics, Gmail, YouTube), Facebook, Instagram, WhatsApp, X | Generally blocked or unreliable (widely known; confirm by in-region measurement) (unverified) | Static scan for these hosts in bundle, HTML, CSS `@import`, `index.html`, `google-services.json`. Runtime result: `Not testable from here` |
| Firebase (Auth, Firestore, Analytics, Crashlytics, Remote Config), FCM push | Google-hosted: unreliable or blocked; FCM unusable on most mainland Android devices (no Google Play services) (unverified) | Check the app has a non-Google push path (vendor push or aggregator) and does not hang at launch when Firebase init fails |
| Google Maps SDK / Maps JS / Places | Blocked or not licensed for mainland use (unverified) | Check the app uses a mainland map provider (Amap/Gaode, Baidu Maps, Tencent Maps) and the correct coordinate system (see 2.4) |
| Unsplash, Cloudflare-fronted CDNs, jsDelivr, cdnjs, unpkg, Cloudinary, some AWS regions | Variable; some slow or blocked (unverified) | Self-host fonts, images and JS for China builds. Record every third-party host the first page loads |
| Apple services | Work; App Store content is regional (unverified) | |
| WeChat, Alipay, Baidu, Taobao, Amap, Tencent Cloud, Alibaba Cloud, Huawei Cloud | Reachable from mainland; may be slow from abroad | In-region timing needed |

Lessons already recorded: Vatan BUG-14 (Google Fonts and Unsplash blocked in China, High) and a 6.8 s first paint were found by a human, because agents measured from outside China (see `08-run-lessons-and-patterns.md`, and the gap report G18). Do not repeat that: add the in-region step to every China-facing plan.

**What to record when you cannot reach the region:** "Network behaviour inside mainland China: Not testable from here. Static scan found N third-party hosts that are commonly blocked: [list]. Needs an in-region run (owner device or approved in-region node) before launch." Put the list in the owner decision sheet as a decision: who runs the in-region pass.

**No circumvention.** Do not use VPNs, SOCKS tunnels, domain fronting, DNS-over-anything or "China proxy" services to simulate a mainland user. They are against SKILL.md section 0 here and may be unlawful for the person using them in the mainland (verify with a lawyer).

### 2.2 Third-party services and tests

- **Maps:** Amap (Gaode), Baidu Maps, Tencent Maps. Test geolocation with the correct datum (WGS-84 from GPS vs GCJ-02 used by Amap/Tencent vs BD-09 used by Baidu) (unverified). Symptom of a wrong datum: pins offset by several hundred metres.
- **Push:** Mainland Android has no reliable FCM. Vendor channels: Huawei Push Kit (HMS), Xiaomi Push, OPPO Push, vivo Push, Honor Push, plus aggregators (for example Getui, Aurora JPush, Umeng) (unverified). Test: token registration per vendor, delivery on a screen-off device, notification channel and permission prompt per OEM. iOS uses APNs (works, but delivery from outside the mainland can be slow (unverified)).
- **Payments:** WeChat Pay and Alipay dominate; UnionPay for cards (unverified). Test the sandbox of each (merchant sandbox, test keys only, per SKILL.md section 0 rule 3): create order, pay, cancel, refund, async notify callback with signature check, duplicate notify idempotency, timeout and expired QR. Mini-programs and in-app H5 pay differ from native SDK pay: test the channel the client ships. See `06-payment-gateways.md`.
- **SMS:** Mainland SMS needs a registered signature and an approved template per provider (Alibaba Cloud SMS, Tencent Cloud SMS, etc.) (unverified). Test only with fixed test numbers (SKILL.md rule 4). Check template variables, signature text, sender limits.
- **Social login:** WeChat Login (open platform app ID, universal link for iOS, required install of WeChat), QQ, Alipay, Weibo, Apple Sign In (required on iOS when other third-party logins exist, App Store rule (unverified)). Google and Facebook login do not work in the mainland. Test the not-installed-WeChat path.
- **Realname / captcha:** Mainland services often require real-name verification and local captchas (Tencent, Geetest, Alibaba). Never solve or bypass them (SKILL.md rule 5); in test they must use provider test mode or be off.
- **Analytics and crash:** Firebase Analytics and Crashlytics are unreliable; check a mainland-capable alternative or confirm the app tolerates failure silently.

### 2.3 Device and browser coverage

- **Android OEMs to cover:** Huawei, Honor, Xiaomi (incl. Redmi, POCO), OPPO (incl. OnePlus, Realme), vivo, plus Samsung and Google Pixel for baseline (unverified). Share changes yearly: take the current ranking from Counterpoint or Canalys at plan time and name the date (`(unverified)` until fetched).
- **Huawei HMS:** newer Huawei devices ship without Google Mobile Services. The app must start and run with HMS Core or without any Google dependency. Test on a device or emulator without GMS: no crash on missing Play Services, maps/push/login fall back, no "Update Google Play services" dialog. A GMS-less emulator image is a legitimate local test; real Huawei devices come from the owner.
- **App stores:** Google Play is not available in the mainland. Distribution is via Huawei AppGallery, Xiaomi GetApps, OPPO, vivo, Tencent MyApp (Yingyongbao), Honor stores; iOS App Store China (unverified). Test an APK built per channel (channel ID, signing, vendor push config) and the permission-rationale text, because vendor stores review it (unverified).
- **WeChat in-app browser (X5/system webview):** for H5 and mini-program traffic test: JS-SDK signature, share card, `window.open`/downloads (file downloads and some APIs are restricted), cookie and storage persistence, `position: fixed` and keyboard overlap, long-press image save, no support for some new CSS/JS features on old X5 builds (unverified). Use WeChat DevTools (sandbox accounts) on the local machine; real WeChat needs an owner device.
- **iOS:** iPhone dominant in the premium segment, current and previous major iOS (unverified). Safari plus WeChat WKWebView.
- **Desktop browsers:** Chrome, Edge, QQ Browser, 360 Browser, Safari (unverified). Dual-core 360/QQ browsers may use legacy engines: test the client's stated minimum.
- **Screen sizes:** very wide range; notch and foldables are common (unverified).

### 2.4 Languages, scripts, formats

- Simplified Chinese (zh-Hans, `zh-CN`); Traditional (zh-Hant, `zh-TW`/`zh-HK`) only if Hong Kong/Taiwan are in scope. CJK fonts needed in UI and in the report PDF (gap G13: reportlab with Helvetica cannot render CJK; use Noto Sans CJK).
- Text expansion is small for CJK but line-breaking rules differ (no spaces: check word wrapping and truncation; punctuation full-width).
- Number format 1,234.56; currency CNY `¥`/`RMB`, 2 decimals, amounts commonly shown in yuan; large numbers grouped in 万 (10,000) and 亿 (100 million) in UI copy (unverified).
- Date: `YYYY年M月D日` or ISO; week starts Monday in most apps (unverified). Single time zone for the whole mainland: UTC+8 (China Standard Time), no DST (unverified, well known).
- Phone: +86, 11-digit mobile starting with 1. Names: family name first; test name fields with 2 to 4 characters, no first/last split. Address: province, city, district, street, order reversed vs Western (unverified).
- Input methods: pinyin IME composition events, test search-as-you-type does not fire on each composing keystroke.
- ID and legal: resident ID numbers are sensitive PI: do not store in test data except fake generated.

### 2.5 Tax and invoice

- VAT (增值税) with fapiao (official invoice) required by many B2B buyers; e-fapiao via the tax platform (unverified). Test: invoice request flow, tax ID (unified social credit code, 18 characters), amount-and-rate display, VAT rate by category (rates 13%, 9%, 6% and others, changes often) (unverified). Not testable without the client's tax set-up: record `Needs finance owner`.

### 2.6 Privacy and legal (verify with a lawyer, not legal advice)

- **PIPL** (Personal Information Protection Law), plus the Data Security Law and Cybersecurity Law (unverified for exact dates; PIPL in force 1 November 2021, widely reported) (unverified).
- **Cross-border transfer:** per the Arnold & Porter summary of the CAC April 2025 FAQ, personal information can leave China via a CAC security assessment, certification, or standard contract filing; assessment is needed when important data, personal information of more than 1 million people, or sensitive PI of more than 10,000 people is sent abroad in a year; below that an SCC filing generally suffices; free trade zones may publish negative lists. Source: https://www.arnoldporter.com/en/perspectives/advisories/2025/06/china-clarifies-cross-border-data-transfer-rules . The FAQ is not legally binding (same source).
  - Technical checks: where is the user data stored (region of database, object storage, logs, analytics SaaS, crash reports, SMS vendor)? Does the app send PI to servers outside the mainland (Firebase, Sentry cloud, Mixpanel, OpenAI/other LLM APIs)? List every outbound host receiving PI and its country.
- **Separate consent** for sensitive PI and for cross-border transfer; a clear Chinese-language privacy policy; user rights UI (access, delete, withdraw consent) (unverified).
- **ICP filing / ICP licence:** websites and apps served from mainland servers need ICP registration (filing for non-commercial, licence for commercial); mobile apps need an app filing with MIIT via the hosting provider. Overview of the app filing regime: https://techinsights.linklaters.com/post/102j72l/china-the-new-app-filing-regime-keeps-mobile-apps-under-tight-scrutiny (title confirmed; details unverified). Check: ICP number shown in the web footer, linked to the MIIT lookup; app filing number in the store listing. Domain hosted outside the mainland generally does not need ICP but loads slower and may be blocked (unverified).
- **Minors, content rules, real-name rules, generative AI service rules** apply to some products (unverified). Out of scope for automated testing: list as `Needs legal review`.

### 2.7 Checklist (China)

- [ ] Static scan: list every third-party host and SDK; flag Google, Firebase, Maps, Fonts, reCAPTCHA, YouTube, Facebook, Unsplash, jsDelivr/cdnjs/unpkg
- [ ] Runtime reachability in mainland: `Not testable from here` unless an in-region runner or owner device ran it; attach HAR and timings if so
- [ ] Simulated block of Google hosts on own emulator: app launches, no infinite spinner, no crash, with timeout under the client's target
- [ ] App runs on a no-GMS image; vendor push registers; maps provider is mainland-capable; coordinate datum checked
- [ ] WeChat Pay and Alipay sandbox: pay, cancel, refund, async notify, duplicate notify, timeout
- [ ] WeChat login with and without WeChat installed; Apple Sign In present on iOS if other social login exists
- [ ] WeChat in-app browser: share, pay, storage, fixed headers, keyboard
- [ ] Simplified Chinese strings complete, CJK font renders in app and in the report, no tofu boxes
- [ ] Privacy policy in Chinese, separate consent for sensitive PI and cross-border transfer, delete-account path
- [ ] Data location and outbound PI hosts listed; ICP number and app filing number in place (owner confirms)
- [ ] Fapiao request flow; tax rate display (Needs finance owner)
- [ ] Verify with a lawyer, not legal advice: PIPL, cross-border mechanism, ICP

---

## 3. Mongolia

### 3.1 Reachability

- Mongolia has no known national blocking of Google, Firebase, FCM or Google Maps (unverified). Standard cloud-runner tests are valid for reachability of these services.
- Latency and bandwidth from Ulaanbaatar to EU/US hosts are higher and less stable than in the EU (unverified). Mobile networks (Mobicom, Unitel, Skytel, G-Mobile) and fixed broadband quality vary, and 4G is dominant outside the capital with patchy rural coverage (unverified). From a cloud runner you cannot measure that: label p95 timings `Measured from runner (location, date)` and add throttled-network profiles (Slow 3G, Fast 3G, 400 ms RTT) as a proxy, labelled `Simulated network`.
- `Not testable from here`: real local carrier behaviour, local SMS delivery, local bank/QPay production behaviour.

### 3.2 Third-party services

- **Maps:** Google Maps is common in practice; local alternatives exist (for example Mongolian map apps) (unverified). Check Mongolian place and street names, Cyrillic rendering in map labels, and address entry (district, khoroo, building, door), because address coverage is often incomplete (unverified).
- **Push:** FCM on Android works; APNs on iOS.
- **Payments:** QPay (QR payment, common and widely used by Mongolian banks) (unverified), bank apps via deep links (Khan Bank, Golomt, TDB, State Bank, XacBank) (unverified), SocialPay, Pocket, MonPay (unverified), local cards through bank gateways, international cards often via bank acquirers. Sandbox availability varies per provider: ask the client for sandbox credentials. Test: invoice creation, QR render, deep-link to each bank app and return, callback/webhook, expiry, duplicate callback, partial/failed payment. Wording in Mongolian for the user. Amounts in MNT (tögrög), no minor-unit display in practice (unverified).
- **SMS:** Local operators send SMS via local gateways; sender ID and template rules vary (unverified). Use fixed test numbers only.
- **Social login:** Facebook is the dominant social network and Facebook Login is common (unverified); Google, Apple. Check the Facebook-app-not-installed path.
- **Messaging:** Viber and Facebook Messenger are widely used (unverified).

### 3.3 Devices and browsers

- Android is dominant, with Samsung, Xiaomi, Huawei/Honor, Oppo, Vivo and many older or low-end handsets (unverified: verify with StatCounter Mongolia page at plan time, https://gs.statcounter.com/ ). iPhone share is meaningful in Ulaanbaatar (unverified).
- Test low RAM (2 to 3 GB), small storage, Android 8 to 10, app size and update size, offline start and retry.
- Browsers: Chrome mobile dominant, Safari on iOS, Samsung Internet (unverified).

### 3.4 Languages, scripts, formats

- **Mongolian (Cyrillic, `mn`)** as the official language; English secondary; Russian is common among some groups; Chinese for trade-related apps (Gazar and Vatan lessons) (unverified). The traditional Mongolian vertical script is used for ceremonial and official signage; apps rarely need it. If a client asks, it needs special vertical text layout and fonts (unverified).
- Cyrillic specifics: letters Ө ө, Ү ү, plus Ё; ensure fonts contain them (Noto Sans covers; some default UI fonts do not). Check search and sort (collation) with Mongolian letters, case folding of Ө/Ү, and `ө`/`o` confusion in user input. PDF/report fonts: Helvetica lacks Cyrillic, so use Noto Sans (gap G13).
- Mongolian text is longer than English (20 to 40 percent typical) (unverified): check truncation.
- Formats: currency MNT with ₮ symbol, grouping with space or apostrophe varies by software (unverified); dates commonly `YYYY.MM.DD` or `YYYY-MM-DD` (unverified); week starts Monday (unverified). Time zone: UTC+8 for most of the country, Ulaanbaatar Time; Mongolia abolished DST from 2017 (unverified). Check Hovd, Uvs and Bayan-Ölgii regions that officially use UTC+7 (unverified: verify before using in a scheduler test).
- Phone: +976, 8 digits, mobile starts with 8 or 9 (unverified).
- Names: patronymic (father's name) then given name is a common pattern; test with `Бат-Эрдэнэ` hyphenation and long names.

### 3.5 Tax and invoice

- VAT 10 percent (unverified). Mongolia runs an e-invoice / e-barimt (electronic receipt) system via the General Department of Taxation; VAT-registered sellers must issue e-barimt receipts (unverified). Test: receipt issued after payment on staging only if the client has a sandbox; otherwise `Needs finance owner`.

### 3.6 Privacy and legal (verify with a lawyer, not legal advice)

- **Law on Personal Data Protection** passed 17 December 2021, effective 1 May 2022; applies to individuals, legal entities and organisations collecting or processing personal data in Mongolia and replaced the 1995 Law on Personal Secrecy. Source: https://www.pwc.com/mn/en/tax_alerts/tax_alert_02_2022.html . Details beyond that (consent, cross-border transfer limits, penalties, regulator, data-localisation) were not on the fetched page: (unverified) until read from the law text (unofficial English translation listed at https://legalinfo.mn/en/edtl/16532053734461 , not fetched). A companion Law on Protection of Personal Information (2021) exists (unverified).
- Technical checks only: privacy notice in Mongolian, explicit consent capture and withdrawal, collection minimisation, retention and delete path, no PI in logs, where data is stored.

### 3.7 App stores

- Google Play and App Store both available in Mongolia (unverified). Paid-app and in-app purchase availability can differ: check the store region and the client's developer-payment profile (Needs owner).

### 3.8 Checklist (Mongolia)

- [ ] Cyrillic with Ө/Ү renders everywhere (UI, push, emails, PDFs, map labels); no tofu
- [ ] Mongolian strings complete and not truncated; English fallback sane
- [ ] Sort, search, case-insensitive match with Ө/Ү and Latin transliteration
- [ ] Throttled-network run (Slow 3G, offline start); label as simulated
- [ ] QPay (or client's gateway): invoice, QR, bank deep links, callback, expiry, duplicate callback (sandbox only)
- [ ] Low-end Android (2 to 3 GB RAM) and small viewport pass
- [ ] Time zone UTC+8 and the UTC+7 western aimags; no DST assumption
- [ ] Phone input +976 8 digits; test OTP via fixed numbers
- [ ] Privacy notice in Mongolian; consent and delete path; data location
- [ ] E-barimt / VAT receipt (Needs finance owner)
- [ ] Verify with a lawyer, not legal advice: Mongolian personal data law

---

## 4. South Africa

### 4.1 Reachability

- No national blocking of Google, Firebase, FCM or Maps (unverified). A cloud runner in EU/US sees higher latency than users in Johannesburg/Cape Town; use a runner in `af-south-1` (AWS Cape Town) or an Azure South Africa region if the client's backend is local (availability (unverified)).
- Mobile data is expensive and often metered: test payload size, image compression, offline behaviour, data-saver mode. Network quality varies, and load-shedding (scheduled power cuts) affects both devices and servers: test resumable uploads, retries and idempotency (unverified).
- `Not testable from here`: real carrier behaviour (Vodacom, MTN, Cell C, Telkom), local SMS delivery, bank app deep links in production.

### 4.2 Third-party services

- **Maps:** Google Maps dominant; check informal addresses (many places lack street numbers), GPS pin as primary address, suburb and postal code (4 digits) (unverified).
- **Push:** FCM, APNs.
- **Payments:** PayFast (sandbox at sandbox.payfast.co.za, ITN notifications with signature and source-IP checks), Ozow (instant EFT), Peach Payments, Yoco, Paystack, Stripe availability limited (unverified for each; confirm in `06-payment-gateways.md` and provider docs). Test: ITN signature, ITN replay and amount tampering, cancel/return URLs, 3D Secure, EFT timeout. Amounts in ZAR, 2 decimals; PayFast form amounts use a dot decimal (unverified).
- **SMS:** Clickatell, BulkSMS, Twilio (unverified); fixed test numbers only.
- **Social login:** Google, Facebook, Apple dominant.
- **Messaging:** WhatsApp is the dominant channel, so WhatsApp share links and Business API templates matter (unverified).

### 4.3 Devices and browsers

- Android about 80 to 85 percent of mobile web traffic, Samsung the leading OEM, then Huawei (many without GMS on new models), Xiaomi, Oppo, Vivo, Tecno/Infinix at the low end (unverified: check https://gs.statcounter.com/ at plan time). iOS Safari 15 to 20 percent (unverified).
- Test low-end devices (2 GB RAM, Android Go), Chrome mobile, Samsung Internet, Safari on iOS, Opera Mini/Mobile (notable in Africa) (unverified).

### 4.4 Languages and formats

- 12 official languages (11 spoken plus SA Sign Language) (unverified): English is the business default; Afrikaans, isiZulu, isiXhosa, Sesotho, Setswana and others by client choice. All Latin script, LTR, with special characters (ê, ë, ô, š) to test in names.
- Currency ZAR `R 1 234,56` (space as thousands separator and comma decimal is the official SA locale `en-ZA`; many apps show `R1,234.56`) (unverified): test the client's choice consistently and parse both on input.
- Date `YYYY/MM/DD` or `DD/MM/YYYY` (unverified). Time zone SAST UTC+2, no DST (unverified).
- Phone +27, 9 digits after the trunk 0 (unverified). ID number 13 digits with a checksum: use generated fake numbers only. Address with suburb, city, province, 4-digit postal code.

### 4.5 Tax and invoice

- **VAT** standard rate 15 percent (SARS), zero-rated and exempt categories (unverified); source overview: https://stripe.com/us/resources/more/south-africa-vat-rate (title only confirmed; fetch the SARS page https://www.sars.gov.za at plan time).
- Tax invoice must show supplier name, address and VAT number, the words "Tax Invoice", sequential number, date, description, VAT amount or a statement that it includes VAT at the standard rate (unverified). Test totals, rounding, VAT-inclusive vs exclusive display and zero-rated lines. Foreign electronic services suppliers must register for SA VAT above a turnover threshold (unverified, R1 million).

### 4.6 Privacy and legal (verify with a lawyer, not legal advice)

- **POPIA** (Protection of Personal Information Act), regulator the Information Regulator (unverified for details; POPIA in full force 1 July 2021 (unverified)). Also see `01-functional-process-specialized.md` section 157. Technical checks: purpose limitation, consent and opt-out for direct marketing (an opt-in rule and a "STOP" route), special personal information (health, biometrics, children's data), cross-border transfer notice, breach-notification path, data subject access/correction/delete flows, information officer contact in the privacy notice, PAIA manual link (unverified).
- **Consumer Protection Act** and ECTA (electronic transactions): cooling-off right for distance sales (unverified). Needs lawyer.

### 4.7 App stores

- Google Play and App Store available. Play Console business profile and local payments-profile rules (unverified). Huawei AppGallery has a share for Huawei users (unverified).

### 4.8 Checklist (South Africa)

- [ ] Data-light run: payload sizes, image sizes, offline start, retry and resume after a connection drop (simulated)
- [ ] PayFast sandbox (or client gateway): pay, cancel, ITN valid, ITN tampered amount rejected, ITN replay idempotent
- [ ] VAT 15 percent on all price lines, inclusive/exclusive display consistent, invoice fields present
- [ ] ZAR format and parse both `R1,234.56` and `R 1 234,56`
- [ ] Informal address and GPS pin flow; 4-digit postal code
- [ ] Low-end Android and Huawei no-GMS check where the client targets them
- [ ] Names with diacritics and long names; multiple languages if shipped
- [ ] WhatsApp share and deep link
- [ ] POPIA: consent, marketing opt-out, delete/export, privacy notice, information officer contact
- [ ] Verify with a lawyer, not legal advice: POPIA, CPA

---

## 5. United Kingdom and EU

### 5.1 Reachability

- No regional blocking. Cloud runners in `eu-west` and `eu-west-2` (London) are valid. Check data-residency claims by looking at the region of the database, storage, logs and sub-processors.

### 5.2 Third-party services

- **Maps:** Google Maps, Apple Maps, Mapbox, OS Maps (UK), HERE. Address lookups: UK postcode lookup (PAF licensed, getAddress, Ideal Postcodes), EU address formats vary by country.
- **Push:** FCM, APNs.
- **Payments:**
  - UK: card (Visa/Mastercard/Amex) with Strong Customer Authentication/3-D Secure, Faster Payments (instant account-to-account, up to 24/7 settlement) (unverified), Open Banking Pay by Bank, Apple Pay, Google Pay, PayPal, Klarna, Direct Debit (BACS) (unverified). Providers: Stripe, Adyen, GoCardless, Worldpay, Checkout.com, TrueLayer (unverified).
  - EU: SEPA credit transfer and Direct Debit, iDEAL (Netherlands), Bancontact (Belgium), Giropay (Germany, being retired (unverified)), Sofort/Klarna, Przelewy24 (Poland), BLIK (Poland), Cartes Bancaires (France), Swish (Sweden), MobilePay (Denmark/Finland) (unverified). PSD2 SCA applies to online card payments in the EEA and UK (unverified).
  - Test: 3DS challenge, 3DS failure, frictionless, SCA exemptions, decline, insufficient funds, refund, dispute webhook (Stripe test cards, per section 0 rule 3).
- **SMS:** Twilio, MessageBird/Bird, Vonage; UK sender IDs and PECR consent for marketing (unverified). Fixed test numbers only.
- **Social login:** Google, Apple, Facebook, Microsoft.

### 5.3 Devices and browsers

- iOS share is high in the UK (roughly half of mobile traffic) (unverified, check https://gs.statcounter.com/ at plan time); Android is higher in much of Southern and Eastern Europe (unverified). Android OEMs: Samsung, Google Pixel, Xiaomi, Motorola, OnePlus (unverified).
- Browsers: Chrome, Safari (iOS WebKit rules apply to all iOS browsers, though EU rules changed browser-engine choice on iOS under the DMA (unverified)), Edge, Firefox, Samsung Internet.
- Accessibility: EU **European Accessibility Act** applies from 28 June 2025 to many consumer products and services (e-commerce, banking, e-books, transport tickets) (unverified, confirm against EUR-Lex: https://eur-lex.europa.eu/ ). UK: Equality Act 2010 and public-sector WCAG 2.2 AA rules (unverified). Run `05-ui-ux-accessibility-ai.md` to WCAG 2.2 AA.

### 5.4 Languages and formats

- UK: English (en-GB), with Welsh (`cy`) required for some public bodies and optional elsewhere (unverified). EU: 24 official languages; plan by client market. Scripts: Latin, Greek (Greece/Cyprus), Cyrillic (Bulgaria). All LTR. German and Finnish text is long: truncation test (unverified).
- Currency: GBP `£1,234.56`, EUR with country conventions: Germany/France/Spain `1.234,56 €` or `1 234,56 €`, Ireland `€1,234.56` (unverified). Always format via the platform locale API (`Intl`, `NumberFormat`), never by hand.
- Dates: UK `DD/MM/YYYY`, EU mostly day first, 24-hour clock common (unverified). Time zones: UK GMT/BST, EU CET/CEST and EET/EEST, EU DST switch last Sunday of March and October: test scheduled jobs, booking times and reminders across the switch (the 23-hour and 25-hour day).
- Phone: +44 (leading 0 dropped), EU varied. Names: `McDonald`, apostrophes, hyphens, one-word names. UK postcode format regex is tricky: use a lookup rather than a hand-made regex.

### 5.5 Tax and invoice

- **UK VAT:** registration threshold £90,000 taxable turnover and deregistration threshold £88,000, per https://www.gov.uk/how-vat-works/vat-thresholds (page fetched 2026-12-13; page shows no effective date, so confirm the current threshold date when reporting). Standard rate 20 percent, reduced 5 percent, zero 0 percent (unverified). VAT invoice fields: supplier name and address, VAT number, invoice number and date, time of supply, description, rate and amount (unverified). Making Tax Digital for VAT applies to VAT-registered businesses (unverified).
- **UK CIS (Construction Industry Scheme):** contractors deduct tax at source from subcontractor payments (20 percent registered, 30 percent unregistered, 0 percent gross-payment status) and file monthly returns; a VAT domestic reverse charge applies to many building services (unverified, check https://www.gov.uk/what-is-the-construction-industry-scheme ). For construction-sector apps (and UK payroll/payment products such as Mprar), test: CIS status field on subcontractors, deduction calculation, labour vs materials split, monthly statement, reverse-charge wording on invoices. Needs accountant sign-off.
- **EU VAT:** rates by member state (Germany 19 percent, France 20, Spain 21, Italy 22, Ireland 23 and so on) (unverified). One-Stop Shop (OSS) for cross-border B2C sales with an EU-wide €10,000 distance-selling threshold (unverified); B2B reverse charge with a validated VAT ID checked in VIES (https://ec.europa.eu/taxation_customs/vies/ ) (unverified). Digital services are taxed at the customer's country rate (unverified). Test: VAT ID validation (format and VIES lookup on staging with test values), reverse-charge wording on B2B invoices, customer-country rate selection, rounding, credit notes, invoice numbering sequence without gaps.
- **E-invoicing:** mandatory B2B e-invoicing is rolling out in several EU states (for example Poland KSeF, France from 2026, Germany receive-side from 2025) (unverified): check client's countries.

### 5.6 Privacy and legal (verify with a lawyer, not legal advice)

- **GDPR** (EU) and **UK GDPR with the Data Protection Act 2018** (UK; reform via the Data (Use and Access) Act 2025 (unverified)); **ePrivacy / PECR** for cookies, SMS and email marketing (unverified). Technical checks:
  - Cookie/consent banner: no non-essential cookies or trackers before consent; a reject button as prominent as accept; consent stored and revocable (decline non-essential by default in tests); check Google Analytics, Meta Pixel, Hotjar, tag managers.
  - Data-subject rights: export, delete (including backups policy), rectification, objection; response flows exist.
  - Lawful basis and purpose recorded; privacy notice with controller details, DPO or contact.
  - International transfers: SCCs, adequacy decisions (EU-US Data Privacy Framework; UK Extension) (unverified); list non-EEA sub-processors.
  - Breach path: 72-hour notification process exists (unverified).
  - Children's data: age gates (UK Children's Code, age-appropriate design) (unverified).
  - Test data: use synthetic data, never real personal data (SKILL.md rule 9).
- **DSA / DMA / AI Act** may apply by product (unverified): `Needs legal review`.

### 5.7 App stores

- Apple App Store: privacy nutrition labels, App Tracking Transparency prompt before tracking, account deletion in-app, Sign in with Apple when other social login is offered (unverified: confirm in App Store Review Guidelines). In the EU, alternative distribution and payments exist under DMA terms (unverified).
- Google Play: Data safety form, target API level deadlines, account deletion web link (unverified).

### 5.8 Checklist (UK and EU)

- [ ] Consent banner: nothing non-essential fires before consent; reject works; preference revisit works
- [ ] Data export and delete flows; privacy notice present in the right language
- [ ] Payments: SCA/3DS pass, fail, challenge; local methods the client ships (Faster Payments / SEPA / iDEAL and so on) in test mode
- [ ] VAT: rate by country and product, reverse charge for B2B with a valid VAT ID, invoice fields, rounding
- [ ] UK CIS fields and deduction math where the product handles contractors (Needs accountant)
- [ ] Time zone: DST switch weekend scenarios for schedules and reminders
- [ ] Locale formats from the platform API; long German/Finnish strings; Welsh if shipped
- [ ] WCAG 2.2 AA pass; European Accessibility Act relevance noted for consumer services
- [ ] App store privacy label and data-safety answers match actual SDK traffic
- [ ] Verify with a lawyer, not legal advice: GDPR/UK GDPR, ePrivacy/PECR, tax

---

## 6. India

### 6.1 Reachability

- No national block on Google or Firebase (unverified). Some apps and domains are blocked by government order (for example certain Chinese apps since 2020) (unverified): relevant if a client's app embeds those SDKs. Use a runner in `ap-south-1` (Mumbai) for latency realism (unverified).
- Network quality varies widely: Jio/Airtel/Vi 4G and 5G in cities, patchy elsewhere; prices are low so many users have heavy data use but unstable signal (unverified). Run throttled-network tests and label them simulated.

### 6.2 Third-party services

- **Maps:** Google Maps dominant; MapmyIndia (Mappls), Ola Maps (unverified). Addresses are free-form; PIN code (6 digits) lookup.
- **Push:** FCM; Xiaomi/OPPO/vivo battery managers kill background apps, so test push delivery after the app is swiped away and with battery-saver on.
- **Payments:** UPI (the dominant method; intent flow to PhonePe, Google Pay, Paytm, BHIM, plus collect requests and QR) (unverified), cards with RBI rules (tokenisation, no raw card storage, e-mandate/AFA for recurring) (unverified), net banking, wallets, EMI/BNPL, RuPay. Providers: Razorpay (test mode with test keys and test UPI IDs such as `success@razorpay` and `failure@razorpay` (unverified)), PayU, Cashfree, Paytm PG, Stripe India (invite) (unverified). Test: UPI intent with and without installed apps, UPI pending state and polling, collect-request timeout, webhook signature, duplicate webhook idempotency, refund, partial refund, order amount tampering (paise: Razorpay amounts are in paise (unverified)). Test mode only.
- **SMS and OTP:** DLT registration is required in India for transactional and promotional SMS (sender ID and template registered) (unverified); real SMS only to fixed test numbers; Aadhaar/DigiLocker/eKYC flows are production-only and out of scope for automated tests (`Not tested: no safe environment`).
- **Social login:** Google dominant, Facebook, Apple; phone-number OTP login is the norm.
- **WhatsApp:** the dominant messenger; Business API templates (unverified).

### 6.3 Devices and browsers

- Android about 95 percent of mobile (unverified; check https://gs.statcounter.com/ ). Leading OEMs: Samsung, Xiaomi/Redmi/POCO, vivo, OPPO, Realme, OnePlus, Motorola, Tecno/Infinix; low-end 2 to 4 GB RAM, Android 10 to 13 are common (unverified). Test aggressive battery-saver OEM skins (MIUI/HyperOS, ColorOS, Funtouch, OriginOS).
- iOS in the premium segment (unverified). Browsers: Chrome mobile dominant, Samsung Internet, UC Browser legacy, Opera Mini, Safari (unverified).
- In-app browsers: Instagram, Facebook, WhatsApp webviews for shared links.

### 6.4 Languages, scripts, formats

- English and Hindi (Devanagari) as the common pair; also Bengali, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi (Gurmukhi), Odia, Urdu (RTL, Nastaliq or Naskh) (unverified). Check rendering of conjuncts and matras, correct font coverage (Noto Sans Devanagari and so on), text clipping with tall glyphs, line height, and mixed Hinglish (Latin script typed Hindi) input in search.
- Numbers: Indian grouping lakh/crore `12,34,567.89` (not `1,234,567.89`), `en-IN` locale (unverified). Currency INR `₹`. Dates `DD/MM/YYYY`. Time zone IST UTC+5:30 (a half-hour offset: test any offset-assuming code), no DST (unverified).
- Phone +91, 10 digits starting with 6 to 9 (unverified). Names: single-name users common, surname positions vary; PAN, Aadhaar, GSTIN formats (use fake generated values only).

### 6.5 Tax and invoice

- **GST** (Goods and Services Tax): CGST+SGST (intrastate) vs IGST (interstate) split depends on place of supply; rates historically 0, 5, 12, 18, 28 percent, restructured in 2025 into mainly 5 and 18 percent plus a special rate (unverified: confirm on https://www.gst.gov.in and the CBIC site). Software and IT services historically 18 percent (unverified).
- Tax invoice fields: GSTIN of supplier and (for B2B) buyer, HSN/SAC code, place of supply, taxable value, rate and amounts, invoice number (unverified). **E-invoicing (IRN, QR code)** is mandatory above a turnover threshold, B2B through the Invoice Registration Portal; **e-way bill** for goods movement (unverified). Test: state-code driven CGST/SGST vs IGST, rounding to the rupee, GSTIN format check (15 characters with a checksum character) (unverified), credit notes. Needs CA (chartered accountant) sign-off. Abould's own GST tabs: see the memory area on GST filing if the task is about Abould's books, not client apps.
- TDS and foreign remittance rules are out of scope for tests (Needs CA).

### 6.6 Privacy and legal (verify with a lawyer, not legal advice)

- **DPDP Act 2023** (Digital Personal Data Protection Act). The DPDP Rules 2025 were notified in November 2025 with a phased roll-out of roughly 12 to 18 months (sources: https://yourstory.com/2025/11/digital-personal-data-protection-dpdp-rules-2025-rollout-over-18-months and https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf ). The fetched page confirms notification and phased timing but not exact dates for each provision (unverified): the main obligations (notice, consent, consent managers) start after the transition period, so check the current status at plan time. Technical checks: standalone itemised notice in plain language and in listed Indian languages (unverified), consent withdrawal as easy as consent, a grievance contact, children's data (parental consent for under 18) (unverified), breach notification path, data retention and erasure, cross-border transfer allowed except to countries the government restricts (unverified).
- **IT Act 2000** and the SPDI Rules 2011 (older rules until superseded) (unverified); RBI data-localisation for payment data (payment system data stored only in India) (unverified, relevant to payment apps); sector rules (SEBI, IRDAI). All `Needs legal review`.

### 6.7 App stores

- Google Play (dominant), Apple App Store, vendor stores (Xiaomi GetApps, Samsung Galaxy Store) (unverified). Play's billing policy and India-specific developer verification, alternative billing rules in India (unverified).

### 6.8 Checklist (India)

- [ ] UPI intent flow with and without UPI apps; pending and failed states; webhook signature; duplicate webhook
- [ ] Razorpay (or client gateway) test mode: success, failure, refund, partial refund; amounts in paise
- [ ] GST: CGST/SGST vs IGST by state, HSN/SAC present, invoice fields; e-invoice flag where applicable (Needs CA)
- [ ] Lakh/crore grouping with `en-IN`; ₹ symbol; IST half-hour offset in scheduling
- [ ] Devanagari and one more Indian script render (no clipped matras or boxes); Hinglish search
- [ ] Battery-saver OEM background push and background job test (Xiaomi, OPPO, vivo)
- [ ] Low-end Android 2 to 4 GB; slow-network simulation
- [ ] OTP via fixed test numbers; DLT-registered template wording check (Needs owner)
- [ ] DPDP: notice, consent, withdrawal, grievance contact, delete flow, children's age gate
- [ ] Verify with a lawyer, not legal advice: DPDP Act, RBI payment-data rules

---

## 7. Canada

### 7.1 Reachability

- No regional blocking. Use `ca-central-1` (Montreal) or Toronto regions for latency and, where the client promises Canadian data residency, check the storage region (unverified). French-language users in Quebec: see 7.4.

### 7.2 Third-party services

- **Maps:** Google Maps, Apple Maps, Mapbox; Canada Post address lookup (AddressComplete) (unverified); postal code format `A1A 1A1`.
- **Push:** FCM, APNs.
- **Payments:** card (Visa/Mastercard, Interac Debit co-branded), **Interac e-Transfer** (most common person-to-person and a common B2C rail; Interac Online is retired) (unverified), Interac Debit online via providers, Apple Pay and Google Pay, PayPal, Stripe, Moneris, Bambora/Worldline, Square, Paysafe (unverified). Interac e-Transfer has no public consumer sandbox via every provider: ask the client's provider for test credentials, or record `Not testable from here`. Test card flows with the provider's test cards (Stripe test mode).
- **SMS:** Twilio and others; **CASL** (Canada's Anti-Spam Legislation) consent for commercial electronic messages (email and SMS) with unsubscribe in 10 days (unverified). Fixed test numbers only.
- **Social login:** Google, Apple, Facebook.

### 7.3 Devices and browsers

- iOS about 55 to 60 percent of mobile (unverified); Android Samsung and Google Pixel the largest, then Motorola and OnePlus (unverified). Browsers: Safari, Chrome, Edge, Firefox. Take actual percentages from https://gs.statcounter.com/ at plan time (unverified).
- Accessibility: Accessible Canada Act (federal sectors) and AODA (Ontario) require WCAG 2.0 AA at least for covered organisations (unverified): run WCAG 2.2 AA.

### 7.4 Languages, scripts, formats

- English and French (official). **Quebec's Charter of the French Language (Bill 96)** requires French to be available and, for commercial websites and apps serving Quebec, French at least equal in prominence to other languages (unverified; Needs legal review). Canadian French (`fr-CA`) differs from France French (`fr-FR`): date `YYYY-MM-DD`, 24-hour time, space thousands separator and comma decimal `1 234,56 $` in fr-CA; English `$1,234.56` (unverified). Indigenous languages by client (unverified). Latin script, LTR.
- Currency CAD (note `$` ambiguity with USD: show `CAD` where cross-border). Time zones: 6 (Pacific, Mountain, Central, Eastern, Atlantic, Newfoundland UTC-3:30), DST (Saskatchewan does not observe it) (unverified). Test the Newfoundland half-hour offset and Saskatchewan no-DST.
- Phone +1 (shared with USA), 10 digits; postal code `A1A 1A1`; provinces and territories dropdown (13).

### 7.5 Tax and invoice

- Per Baker McKenzie's rate table (https://resourcehub.bakermckenzie.com/en/resources/vatgst-rates--thresholds/north-america/canada/topics/vat--gst, fetched 2026-12-13): federal GST 5 percent everywhere; HST 13 percent in Ontario, 15 percent in New Brunswick, Newfoundland and Labrador and Prince Edward Island, 14 percent in Nova Scotia from 1 April 2025; Quebec GST 5 percent plus QST about 9.975 percent; British Columbia GST 5 percent plus PST generally 7 percent; Saskatchewan GST 5 percent plus PST 6 percent; Manitoba GST 5 percent plus PST 7 percent; Alberta and the territories GST 5 percent only. The page gave no registration threshold.
- Small-supplier threshold of CAD 30,000 over four consecutive quarters for GST/HST registration (unverified, confirm on https://www.canada.ca/en/revenue-agency ). Quebec: QST registered separately with Revenu Québec (unverified). Foreign digital providers selling to Canadian consumers must register for GST/HST under simplified rules (unverified).
- Tax is by the customer's place of supply (province of delivery or billing): test the same cart for Ontario, Quebec, Alberta, British Columbia and Nova Scotia buyers; tax lines shown separately (GST/HST and QST/PST), registration numbers on invoices above a threshold amount (unverified), rounding, exemptions (children's clothing, basic groceries, zero-rated items) (unverified).

### 7.6 Privacy and legal (verify with a lawyer, not legal advice)

- **PIPEDA** federally for private-sector commercial activity; Alberta (PIPA), British Columbia (PIPA) and Quebec have their own substantially similar laws (unverified). **Quebec Law 25** (formerly Bill 64) with staged commencement 2022 to 2024: privacy officer, privacy impact assessments, consent rules, cross-border transfer assessment, data portability and breach register, with significant penalties (unverified). Overview sources: https://www.mccarthy.ca/en/insights/publications/privacy-laws-doing-business-in-canada-2026 and https://cfib-fcei.ca/quebec-law-25 (titles confirmed, content not read: details unverified).
- Technical checks: consent clear and specific, default privacy settings high for Quebec users (unverified), named privacy officer contact in the notice, breach logging process, cookie and tracking opt-in for Quebec (unverified), de-identification, data transfers outside Quebec disclosed. **CASL** consent for marketing messages (unverified). `Needs legal review`.

### 7.7 App stores

- Same as US stores, Canadian storefronts. In-app subscription tax display handled by stores (unverified). Quebec French store listing recommended (unverified).

### 7.8 Checklist (Canada)

- [ ] Tax by province: ON HST, QC GST+QST, BC GST+PST, AB GST, NS HST; lines separate; totals and rounding
- [ ] fr-CA UI complete; French at least as prominent for Quebec users; no France-French only
- [ ] Interac e-Transfer or client provider flow (test credentials) or `Not testable from here`
- [ ] Time zones: Newfoundland half-hour, Saskatchewan no DST
- [ ] Postal code format and province list
- [ ] Marketing consent captured, unsubscribe works in the message (CASL)
- [ ] Privacy notice with officer contact; Quebec consent and cross-border disclosure; delete/export flow
- [ ] Verify with a lawyer, not legal advice: PIPEDA, Law 25, Bill 96, CASL

---

## 8. UAE and Gulf (short)

- **Reachability:** generally open; VoIP calling (WhatsApp, FaceTime, many voice-over-IP) is restricted in the UAE, and some sites are filtered (unverified). Calls through in-app VoIP: `Not testable from here`. Do not use circumvention.
- **Services:** Google Maps and FCM work. Payments: cards, Apple Pay, Mada (Saudi Arabia), KNET (Kuwait), Benefit (Bahrain), Tabby and Tamara (BNPL), PayTabs, Telr, Checkout.com, HyperPay, Network International (unverified). Social login: Google, Apple, Facebook. SMS needs sender ID registration (unverified).
- **Devices:** iOS high in UAE (unverified), Android Samsung, Huawei, Xiaomi.
- **Languages:** Arabic (RTL, Arabic-Indic digits optional, mirrored layout, bidirectional text with embedded Latin numbers or product names) and English. Test mirroring of icons and navigation, text alignment, mixed-direction strings, Arabic keyboard input, date display (Gregorian and Hijri options) and right-aligned numerals. Week starts Sunday or Saturday by country (UAE weekend Saturday and Sunday since 2022, Saudi Friday and Saturday) (unverified).
- **Formats and time:** UAE UTC+4 (GST), Saudi Arabia UTC+3; no DST (unverified). Currencies AED, SAR, KWD (3 decimals), BHD (3 decimals), OMR (3 decimals) (unverified): test 3-decimal currencies.
- **Tax:** UAE VAT 5 percent (unverified); Saudi VAT 15 percent with ZATCA e-invoicing (Fatoora) (unverified). Needs accountant.
- **Privacy:** UAE federal PDPL (2021) (unverified); Saudi PDPL (unverified); DIFC/ADGM own regimes (unverified). Verify with a lawyer, not legal advice.
- **Checklist**
  - [ ] RTL layout complete (mirroring, bidi, numerals, alignment)
  - [ ] Weekend and week-start logic by country
  - [ ] 3-decimal currencies rounding
  - [ ] Local payment method sandbox (Mada/KNET/Tabby) if shipped
  - [ ] VAT rate by country; e-invoice requirement flagged (Needs accountant)
  - [ ] Verify with a lawyer, not legal advice

---

## 9. USA (short)

- **Reachability:** open. Standard cloud runners are valid.
- **Services:** Google Maps, FCM and APNs; payments by card, Apple Pay, Google Pay, ACH (Plaid for bank linking), PayPal/Venmo, Stripe, Square, Braintree; SMS via Twilio with 10DLC registration and TCPA consent (unverified); social login Google, Apple, Facebook.
- **Devices:** iOS about 55 to 60 percent of mobile (unverified, check StatCounter); Android Samsung and Pixel dominate, then Motorola.
- **Languages/formats:** English (en-US) and Spanish (`es-US`); `MM/DD/YYYY`, 12-hour clock, `$1,234.56`, `(555) 555-5555`, ZIP 5 or ZIP+4, 50 states plus DC and territories; four main time zones plus Alaska and Hawaii (Arizona has no DST except the Navajo Nation) (unverified).
- **Tax:** no federal VAT; state and local sales tax by destination, economic nexus after the *Wayfair* decision (commonly USD 100,000 sales or 200 transactions per state, varying) (unverified); tax engines (Avalara, TaxJar, Stripe Tax) (unverified). Test: ship-to state rates, tax-exempt customers, rounding.
- **Privacy:** no general federal law; state laws (California CCPA/CPRA, Virginia, Colorado, Texas and others) (unverified), COPPA for under 13, HIPAA for health apps, GLBA, CAN-SPAM, TCPA (unverified). Technical checks: "Do Not Sell or Share" link and Global Privacy Control signal respected (California) (unverified); delete and access flows; children's age gate. Verify with a lawyer, not legal advice.
- **Accessibility:** ADA suits are common against websites: WCAG 2.2 AA (unverified).
- **Checklist**
  - [ ] Sales tax by ship-to state; tax-exempt flow
  - [ ] Card/ACH sandbox; 3DS where used
  - [ ] SMS consent and STOP/HELP keywords handled (fixed test numbers only)
  - [ ] GPC signal and Do Not Sell link where California users are in scope
  - [ ] Time zone and DST (Arizona, Hawaii)
  - [ ] Verify with a lawyer, not legal advice

---

## 10. Cross-market formatting cheat sheet

| Market | Locale | Number | Currency | Date | Time zone | Phone | Scripts/direction |
|---|---|---|---|---|---|---|---|
| China | zh-CN | 1,234.56 (万/亿 in copy) | CNY ¥ | 2026年12月13日 | UTC+8, no DST | +86 11 digits | Hans, LTR |
| Mongolia | mn-MN | space or comma variants (unverified) | MNT ₮ | 2026.12.13 (unverified) | UTC+8 (+7 west), no DST | +976 8 digits | Cyrillic Ө Ү, LTR |
| South Africa | en-ZA | 1 234,56 (official), 1,234.56 (common) | ZAR R | 2026/12/13 | UTC+2, no DST | +27 | Latin, LTR |
| UK | en-GB | 1,234.56 | GBP £ | 13/12/2026 | GMT/BST | +44 | Latin, LTR |
| EU | per country | per country | EUR € | per country | CET/CEST etc. | per country | Latin, Greek, Cyrillic |
| India | en-IN, hi-IN | 12,34,567.89 | INR ₹ | 13/12/2026 | UTC+5:30, no DST | +91 10 digits | Deva etc., Urdu RTL |
| Canada | en-CA, fr-CA | 1,234.56 / 1 234,56 | CAD | ISO or per language | 6 zones incl. UTC-3:30 | +1 | Latin, LTR |
| UAE/Gulf | ar-AE, ar-SA | per OS | AED, SAR, KWD (3 dp) | Gregorian/Hijri | UTC+4/+3 | +971/+966 | Arabic RTL |
| USA | en-US | 1,234.56 | USD $ | 12/13/2026 | 6 zones, DST | +1 | Latin, LTR |

All rows are for orientation: confirm per client in the locale files. `(unverified)` applies to the table as a whole except where a source is cited above.

## 11. Cross-market test checklist and report wording

- [ ] Intake lists markets, languages, legal regimes, payment methods, device targets; each market has a section run or an explicit `Not tested: reason`
- [ ] Locale switching: formats come from the platform API, not hand-built strings; no hard-coded `$`
- [ ] Time zone test matrix at least: UTC+8, UTC+5:30, UTC-3:30, a DST-switch date, midnight rollover
- [ ] RTL (only if Arabic/Urdu/Hebrew ships) and CJK/Cyrillic/Indic font coverage in app, push, email, PDF
- [ ] Every third-party host listed with country and data sent; blocked-in-region ones flagged
- [ ] Payment sandbox per market with test keys only; no live keys
- [ ] Tax rate, rounding and invoice fields per market; accountant sign-off flagged
- [ ] Privacy notice, consent, delete/export per regime; lawyer sign-off flagged
- [ ] Store listings per market: privacy labels, permissions text, age rating, account deletion
- [ ] No VPN, proxy or circumvention used anywhere in the run

**Wording for the owner sheet.**
- Reachability: "Not testable from here: [market] network behaviour. Static scan found [N] hosts commonly blocked there. Decision for you: who runs an in-region pass (your device, client QA, or an approved in-region measurement service)."
- Legal: "Technical privacy and tax checks done: [list]. These are not legal or tax advice. Please have a qualified lawyer or accountant in [market] confirm [regime]."

## 12. Unverified-item register

Items to check against official sources before they become findings, grouped by theme (each is also marked inline):

- China: Google/Firebase/FCM/Maps blocking status; vendor push list; coordinate datum list; PIPL dates; ICP and app-filing detail; VAT rates; store list.
- Mongolia: personal data law detail (consent, transfer, regulator, penalties); QPay and bank list; VAT 10 percent and e-barimt rules; time zone and DST facts; device mix.
- South Africa: SARS VAT rules and invoice fields; POPIA dates and duties; PayFast/Ozow details; device mix; language list.
- UK/EU: rates by country, OSS threshold, CIS rates, e-invoicing dates, EAA date, DMA details, store policy details.
- India: GST rates after 2025 restructure, DPDP provision dates, RBI rules, UPI test IDs, DLT, device mix.
- Canada: small-supplier threshold, Law 25 detail, Bill 96 detail, CASL, Interac test access.
- UAE/Gulf and USA: all items except the structural advice.
- Device and browser share figures everywhere: fetch StatCounter or vendor reports at plan time.

Confirmed sources used in this file (fetched or returned by search on 2026-12-13):
- https://www.gov.uk/how-vat-works/vat-thresholds (UK VAT £90,000 registration and £88,000 deregistration)
- https://www.pwc.com/mn/en/tax_alerts/tax_alert_02_2022.html (Mongolia PDPL passed 17 Dec 2021, effective 1 May 2022)
- https://www.arnoldporter.com/en/perspectives/advisories/2025/06/china-clarifies-cross-border-data-transfer-rules (China cross-border mechanisms and thresholds)
- https://resourcehub.bakermckenzie.com/en/resources/vatgst-rates--thresholds/north-america/canada/topics/vat--gst (Canada GST/HST/QST/PST rates)
- https://yourstory.com/2025/11/digital-personal-data-protection-dpdp-rules-2025-rollout-over-18-months (DPDP Rules 2025 notified, phased rollout)
