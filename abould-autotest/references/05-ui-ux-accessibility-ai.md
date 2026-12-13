# UI/UX, Accessibility and AI-feature testing reference (types 55-66, 158-171)

Conventions: F = agent can do fully, P = partly, N = needs human/real device. Findings policy: only verified findings (reproduced, with evidence: screenshot, trace, tool output) go to developers; anything judged without a reproducible measurement is labelled "inferred". Viewport matrix used throughout: 320, 360, 390, 768, 1024, 1440 (dp/CSS px), portrait and landscape.

Key sources: WCAG 2.2 new criteria (https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/), SC 2.5.8 target size 24x24 CSS px minimum, 44x44 in 2.5.5 enhanced (https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html), Flutter guideline API (https://docs.flutter.dev/ui/accessibility/accessibility-testing), Playwright snapshots (https://playwright.dev/docs/test-snapshots), promptfoo OWASP mapping (https://www.promptfoo.dev/docs/red-team/owasp-llm-top-10/), Ragas metrics (https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/), OWASP 2026 LLM Top 10 coverage (https://www.helpnetsecurity.com/2026/08/06/owasp-2026-llm-top-10-released/). Platform tap-target sizes: Apple HIG 44x44 pt, Material/Android 48x48 dp (Flutter's iOSTapTargetGuideline/androidTapTargetGuideline enforce exactly these).

---

## 55 Visual regression

**Goal**: Detect unintended pixel/layout changes between a known-good baseline and the current build, per screen, state, viewport, theme.
**Preconditions**: Deterministic build; baselines approved by a human; fixed fonts, locale, timezone, device pixel ratio; seeded/mocked data; animations disabled; same OS/browser/emulator image for baseline and run (Playwright baselines are platform-specific, snapshot names include browser+OS).
**Checks**:
- [ ] Baselines exist per screen x state (default, focus, error, empty, loading, populated, modal open) and were human-approved, not auto-generated from a broken build.
- [ ] Capture matrix covers 320, 360, 390, 768, 1024, 1440 widths, light and dark theme, at least LTR+RTL for key screens.
- [ ] Run produces zero unreviewed diffs; each diff is classified: intended (update baseline with review), regression (bug), or noise (fix the test).
- [ ] Layout shift detected: element moved, resized, wrapped, overflowed, or z-order changed vs baseline.
- [ ] Clipped/truncated/overlapping text, missing images/icons, broken fonts (fallback font shown) flagged.
- [ ] Color/token drift (brand color, elevation, border radius) detected via diff on component-level shots.
- [ ] Volatile regions masked (timestamps, avatars, ads, random content, carousels, cursors); animations/caret disabled; network mocked.
- [ ] Fonts loaded before capture (await font ready); images decoded; no skeleton still visible unless intended.
- [ ] Diff tolerance is explicit and small (Playwright `threshold` default 0.2 per-pixel colour; set `maxDiffPixels`/`maxDiffPixelRatio` deliberately), and never raised just to make a failing test pass.
- [ ] Flutter: golden tests (`matchesGoldenFile`) run on a single pinned platform/font (e.g. Ahem or bundled font) in CI; goldens generated on CI, not on dev machines, to avoid per-OS font drift.
- [ ] Cross-browser baselines kept separately (Chromium, WebKit, Firefox) on web; real-device screenshot comparison for native (device frames/status bar masked).
- [ ] Baseline update PRs reviewed by a human; update commands (`--update-snapshots`, `flutter test --update-goldens`) never run blindly in CI.
- [ ] Full-page vs viewport capture chosen deliberately; sticky headers/bottom bars do not hide content in full-page stitching.
- [ ] Flakiness check: same commit run 3x gives identical result before trusting the suite.
**Tools/commands**: `npx playwright test --update-snapshots`, `expect(page).toHaveScreenshot({fullPage:true, mask:[...], animations:'disabled', maxDiffPixels:N})`; Flutter `matchesGoldenFile`, `flutter test --update-goldens`, alchemist/golden_toolkit; Percy, Chromatic, Applitools, BackstopJS, reg-suit; Maestro/Patrol screenshots for native.
**Pass criteria and thresholds**: 0 unexplained diffs; accepted diffs documented; flake rate 0 over 3 reruns; tolerance <= 0.1% of pixels for stable screens unless justified.
**Typical bugs found**: Font fallback, shifted button after a padding change, dark-mode element left unthemed, text wrapped at 320, overlapping badge, missing image placeholder, changed icon set.
**Severity guide**: Critical = content unreadable/hidden or primary CTA missing; High = overlap/clipping on a core flow; Medium = misalignment/colour drift on secondary screens; Low = 1-2px or sub-token differences.
**AI agent feasibility and limits**: F for capture and diffing; P for classification (agent can say "diff is region X"; whether it is intended needs design/product confirmation, label as inferred). Cannot judge aesthetic quality.
**Safety**: Use staging/seeded data; mask real customer data in stored screenshots; do not commit screenshots containing PII.

## 56 Layout / responsive

**Goal**: UI renders correctly, without overflow or hidden content, across screen sizes, orientations, safe areas, and OS display settings.
**Preconditions**: Device/emulator matrix; ability to set font scale, display size, orientation; notch/cutout/foldable emulator available.
**Checks**:
- [ ] No horizontal scroll or content clipped at 320, 360, 390, 768, 1024, 1440 widths (web: also 200% zoom and 400% zoom/reflow at 320 CSS px per WCAG 1.4.10).
- [ ] Mobile: no RenderFlex/overflow stripes (Flutter yellow-black), no `Overflow` exceptions in logs.
- [ ] Landscape on phones: primary actions reachable, keyboards do not cover the focused field, content scrollable.
- [ ] Safe areas respected: notch/Dynamic Island, status bar, gesture/home indicator, display cutouts, foldable hinge.
- [ ] Pinned/sticky headers, bottom navigation, FABs, cookie bars, and chat bubbles do not hide the last list item, submit button or form error; content has bottom padding.
- [ ] Software keyboard open: focused field scrolls into view; submit button reachable; no resize jumps.
- [ ] Long content: long names, long emails, 3-line addresses, large numbers do not break layout (ellipsis rules deliberate).
- [ ] Grid/list reflows at breakpoints (phone -> tablet -> desktop) without orphaned columns or overly stretched content (max-width on 1440+).
- [ ] Images/video keep aspect ratio; no distortion or upscale blur; retina assets used.
- [ ] Split-screen/multi-window and tablet resizable windows (Android) work; foldable unfolded state does not break layouts.
- [ ] OS display size/zoom and font size at max do not break core flows (see 64).
- [ ] Scroll containers: no nested scroll traps; scroll position retained after rotation.
- [ ] Touch targets keep minimum size when layouts compress (see 60).
- [ ] Orientation change preserves state (form input, scroll, selected tab).
**Tools/commands**: Playwright `page.setViewportSize`, device descriptors (`devices['iPhone 13']`), Chrome DevTools device mode; Flutter `tester.view.physicalSize`, `DevicePreview`, `flutter run -d` multiple emulators, `adb shell wm size 720x1280`, `adb shell wm density`; BrowserStack/Firebase Test Lab for real devices; Lighthouse for viewport meta.
**Pass criteria and thresholds**: Zero overflow/clipping on matrix; 320px reflow with no 2-D scrolling (except tables/maps/etc.); primary CTA visible without hidden-by-bar.
**Typical bugs found**: Overflow at 320dp, bottom bar covering last row, keyboard covering the submit button, landscape unusable, tablet stretched phone UI, notch overlap.
**Severity guide**: Critical = core CTA unreachable; High = content hidden/clipped on common device sizes; Medium = layout odd on tablet/landscape; Low = spacing inconsistencies.
**AI agent feasibility and limits**: F on emulators/browsers (screenshots + overflow detection); P on real-device quirks (OEM skins, foldables) - needs real devices; aesthetic judgement is inferred.
**Safety**: Staging builds only; no destructive actions during layout sweeps.

## 57 Design fidelity (Figma)

**Goal**: Implemented UI matches the approved Figma design: tokens, spacing, typography, colours, components, states.
**Preconditions**: Figma file with Dev Mode access, frames for each state; design tokens/variables defined; frame version pinned; same viewport as the frame.
**Checks**:
- [ ] Every Figma frame mapped to an implemented screen/state (list missing screens, extra undesigned screens).
- [ ] Colours match variables/tokens (hex or token name) incl. dark mode variant; no off-palette hard-coded colours.
- [ ] Typography matches: family, weight, size, line height, letter spacing, case; text styles via tokens.
- [ ] Spacing, padding, margins, grid and corner radii match frame values (tolerance +/- 1-2px at 1x).
- [ ] Iconography and imagery: right icon, size, stroke, asset resolution; no placeholder art.
- [ ] Component states implemented as designed: default, hover (web), pressed, focused, disabled, error, selected, loading.
- [ ] Responsive behaviours as annotated (breakpoints, constraints, auto-layout).
- [ ] Copy matches design (but design copy may be placeholder: confirm with product).
- [ ] Elevation/shadows, borders, dividers, opacity match.
- [ ] Animations/transitions match prototype specs (duration, easing) if specified.
- [ ] Deviations logged with Figma frame link, screenshot side-by-side, expected vs actual value.
- [ ] Code Connect/component mapping consistent: component used from design system, not duplicated one-off.
**Tools/commands**: Figma Dev Mode inspect and variables; Figma MCP (`get_design_context`, `get_variable_defs`, `get_screenshot`) to pull specs and reference images; overlay/diff tools (Pixelay-style overlay, Playwright screenshot vs exported frame PNG with resolution matched); Flutter Inspector / DevTools for measured sizes; browser DevTools computed styles.
**Pass criteria and thresholds**: Tokens exact; spacing/size within 2px; zero unmapped screens in scope; documented approved deviations.
**Typical bugs found**: Wrong font weight, spacing off by 4-8px, missing hover/disabled/error state, wrong icon, hard-coded colour that does not follow dark mode, outdated design vs ticketed change.
**Severity guide**: High = wrong/missing state or brand-colour/typography breach on key screens; Medium = visible spacing/size mismatch; Low = <=2px deviations.
**AI agent feasibility and limits**: P. Agent can read Figma variables/frames and compare measurable values (colours, sizes, text) and flag diffs; "looks off" judgements are inferred; pixel overlay of an exported frame vs a screenshot is noisy (fonts, rendering) so confirm numerically before reporting. Design may be stale: ask whether Figma or build is the truth.
**Safety**: Read-only on Figma; do not edit client design files; do not share Figma links publicly.

## 58 Usability / heuristic

**Goal**: Find friction, confusion, and error-prone flows using expert heuristics and task-based walkthroughs.
**Preconditions**: Personas and top tasks defined (e.g. sign up, find item, pay, contact support); build in staging with realistic data.
**Checks**:
- [ ] Task walkthroughs for top 5 journeys: count steps, dead ends, unclear next actions; time-on-task estimate.
- [ ] Nielsen heuristic 1 visibility of system status: loading, progress, success confirmation, sync state shown.
- [ ] H2 match with real world: language and icons that users understand; no jargon/internal terms.
- [ ] H3 user control and freedom: back, cancel, undo, close on every modal/flow; no forced dead ends; confirm destructive actions.
- [ ] H4 consistency and standards: same label/action looks and behaves the same everywhere; platform conventions respected (back gesture, tab bar, share sheet).
- [ ] H5 error prevention: input constraints, confirmations, disabled-with-reason, safe defaults; no easily-triggered destructive action.
- [ ] H6 recognition over recall: options visible, recent items, labelled icons; no unlabeled icon-only critical actions.
- [ ] H7 flexibility: shortcuts, search, filters, saved data, autofill/passkeys, paste allowed in password/OTP.
- [ ] H8 minimalist design: no competing CTAs, low-value clutter; one primary action per screen.
- [ ] H9 error recovery: errors say what happened and how to fix, preserve user input.
- [ ] H10 help and documentation: contextual help reachable, consistent help location (WCAG 3.2.6).
- [ ] Onboarding/first-run understandable; permission requests explained before the OS prompt.
- [ ] Forms: logical order, right keyboard types, inline validation, no redundant entry (WCAG 3.3.7), clear required fields.
- [ ] Navigation: current location indicated; depth <= 3 taps for primary tasks; search works for typos.
- [ ] Thumb reach on large phones: primary actions in reachable zone (inferred, heuristic).
- [ ] Each finding carries heuristic id, steps, screenshot, and severity (Nielsen 0-4).
**Tools/commands**: Manual/agent walkthrough with screen recording; Nielsen's 10 heuristics (https://www.nngroup.com/articles/ten-usability-heuristics/); Maze/UserTesting/Hotjar for real users; Lighthouse best-practices; session replay if available.
**Pass criteria and thresholds**: Top tasks completed without help by test users (target >= 80-90% completion, SUS >= 68 as typical benchmark); no severity 4 heuristics violations; severity-3 documented.
**Typical bugs found**: Unlabeled icon buttons, no back from a flow, unclear errors, hidden primary CTA, inconsistent button placement, form loses data on error, confusing onboarding.
**Severity guide**: Nielsen 4 = usability catastrophe (blocks task); 3 = major; 2 = minor; 1 = cosmetic; 0 = not a problem.
**AI agent feasibility and limits**: P. Agent can run a heuristic evaluation and count steps (verified objectively), but "this is confusing" is inferred; real usability validation requires human participants. Never present agent opinions as user-research results.
**Safety**: Do not recruit or record real users without consent; use test accounts.

## 59 Accessibility (web)

**Goal**: Conform to WCAG 2.2 AA: perceivable, operable, understandable, robust, verified by automation plus manual checks.
**Preconditions**: Staging URL; keyboard; screen reader (NVDA/JAWS on Windows, VoiceOver macOS/iOS) for manual passes; components in all states.
**Checks**:
- [ ] Automated scan (axe-core/Lighthouse) per page and per state (modal open, error shown, menu expanded): zero serious/critical violations. Note automation catches only a portion of WCAG issues (commonly cited ~30-40%), so manual checks below are mandatory.
- [ ] Keyboard only: every function reachable and operable with Tab/Shift+Tab/Enter/Space/Arrows/Esc (2.1.1); no keyboard trap (2.1.2); logical focus order (2.4.3).
- [ ] Visible focus indicator on every focusable element (2.4.7), with sufficient contrast (>= 3:1 against adjacent colours).
- [ ] Focus not obscured by sticky headers/footers/cookie banners (2.4.11, AA new in 2.2).
- [ ] Skip link / landmarks (`header`, `nav`, `main`, `footer`), one `h1`, heading levels not skipped; page `<title>` unique and descriptive.
- [ ] Contrast: normal text >= 4.5:1; large text (>=18pt or 14pt bold) >= 3:1; UI components, icons, and focus rings >= 3:1 (1.4.3, 1.4.11); also in dark mode and on disabled-looking-but-active states.
- [ ] Images have meaningful `alt`; decorative `alt=""`; SVG icons have accessible name or are hidden; no text in images.
- [ ] Form controls have programmatic labels (not placeholder only); required/invalid state exposed (`aria-invalid`, `aria-describedby`); errors identified in text and associated (3.3.1, 3.3.3); autocomplete attributes on identity fields (1.3.5).
- [ ] Target size >= 24x24 CSS px or spacing exception (2.5.8, AA); aim for 44x44 on touch.
- [ ] Dragging has a single-pointer alternative (2.5.7); gestures have alternatives.
- [ ] Accessible authentication: no cognitive-function test only (no CAPTCHA without alternative; paste allowed; password managers work) (3.3.8).
- [ ] Redundant entry avoided (3.3.7); consistent help in same relative place (3.2.6).
- [ ] Reflow at 320 CSS px / 400% zoom without 2-D scroll (1.4.10); text resize to 200% without loss (1.4.4); text spacing override (1.4.12) works; orientation not locked (1.3.4).
- [ ] `prefers-reduced-motion` respected; no flashing >3/sec (2.3.1); auto-playing content has pause/stop (2.2.2).
- [ ] Custom widgets follow ARIA Authoring Practices (role, name, state, keyboard); no ARIA is better than bad ARIA; modals trap focus correctly and return focus on close; status messages use `role=status`/`aria-live` (4.1.3).
- [ ] Link purpose clear from text ("Read more" duplicates flagged); language set on `<html lang>` and on foreign phrases (3.1.1/3.1.2).
- [ ] Video captions, audio transcripts, audio description where applicable; media does not autoplay with sound.
- [ ] Time limits adjustable; session timeout warnings.
- [ ] Screen-reader pass of critical flows (sign-in, search, checkout): reading order, names, roles, states announced sensibly.
- [ ] Zoom/200% plus high-contrast/forced-colors mode (Windows) does not hide content.
**Tools/commands**: axe-core / `@axe-core/playwright` (`new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze()`), Lighthouse accessibility audit, pa11y, WAVE, Accessibility Insights FastPass, Chrome DevTools a11y tree, Colour Contrast Analyser, NVDA/VoiceOver; Playwright `page.keyboard.press('Tab')` focus-order scripts; `page.emulateMedia({reducedMotion:'reduce', colorScheme:'dark', forcedColors:'active'})`.
**Pass criteria and thresholds**: 0 critical/serious axe issues; all AA criteria pass in manual checklist for audited flows; Lighthouse a11y >= 95 as a smoke bar only (score does not equal conformance).
**Typical bugs found**: Missing form labels, low contrast grey text, icon buttons without names, focus lost after modal close, keyboard trap in date picker, removed focus outline, heading skips, missing `lang`, sticky header hiding focused element, tiny tap targets, error text not announced.
**Severity guide**: Critical = blocks task for AT/keyboard users (trap, unlabeled core control); High = WCAG A/AA failure on core flow; Medium = AA failure on secondary page; Low = best-practice/AAA.
**AI agent feasibility and limits**: P. Agent runs axe/Lighthouse and keyboard scripts and measures contrast (verified findings). Automated tools catch only part of the issues; real screen-reader behaviour, meaningfulness of alt text and labels, and cognitive load need a human; label those as inferred. Do not claim "WCAG compliant" from automation alone.
**Safety**: Scan only authorised sites; avoid submitting real forms; no CAPTCHA bypass.

### 59.A Honest coverage statement and human-assisted screen-reader script
- [ ] Every report that includes accessibility states "automated checks only (axe/Lighthouse find about 30-40% of WCAG issues); not a conformance statement" unless a human pass ran.
- [ ] Provide the owner a 10-flow script for a human with NVDA (Windows) or VoiceOver (macOS/iOS) or TalkBack: login, main navigation, a form with an error, a modal, a table, a checkout/payment step, a toast/alert, a menu, a file upload, logout. Each flow lists expected spoken output and keyboard-only operation; results come back as pass/fail per flow with notes.
- [ ] Pass: automated results plus either the human script results or an explicit "screen reader not tested".
**Safety**: staging; test accounts only.


## 60 Mobile accessibility

**Goal**: Native/Flutter/RN apps are usable with TalkBack/VoiceOver, Switch Access, large text, and meet platform touch/contrast rules.
**Preconditions**: Real iOS and Android devices (plus emulators); TalkBack/VoiceOver enabled; Accessibility Scanner/Inspector installed.
**Checks**:
- [ ] Every interactive element has a meaningful accessible name (Flutter `Semantics(label:)`, `tooltip`, `semanticLabel`; Android `contentDescription`; iOS `accessibilityLabel`), including icon-only buttons; decorative images excluded (`ExcludeSemantics`, `contentDescription=null`).
- [ ] Roles/state announced: button, link, selected, checked, expanded, disabled, toggled, text field hint and error.
- [ ] Touch targets >= 48x48 dp (Android) and 44x44 pt (iOS) with spacing; Flutter: `meetsGuideline(androidTapTargetGuideline)`, `iOSTapTargetGuideline`.
- [ ] Interactive nodes labeled: `meetsGuideline(labeledTapTargetGuideline)` passes.
- [ ] Text contrast >= 4.5:1 (3:1 large) via `textContrastGuideline` (note Flutter's guideline checks large text at 3:1 per docs) and manually for images/gradients; non-text UI >= 3:1.
- [ ] TalkBack/VoiceOver swipe order matches visual and logical order; no unreachable controls; no focus traps in bottom sheets/dialogs; modal content hides background from AT.
- [ ] Custom gestures (swipe, long press, drag, pinch) have accessible alternatives/actions (`customSemanticsActions`).
- [ ] Dynamic announcements: toasts/snackbars, loading completion, form errors announced (`SemanticsService.announce`, live regions).
- [ ] Headings marked (`header: true`) so heading navigation works; lists/grids announce counts where useful.
- [ ] Large text at max OS font size and display size does not truncate or hide controls (see 64).
- [ ] Reduce motion / remove animations honoured (`MediaQuery.disableAnimations`).
- [ ] Not colour-only state (errors, charts, status); bold/high-contrast text option respected.
- [ ] Keyboard/Switch Access/external keyboard: focus traversal and activation work.
- [ ] Orientation not locked without reason; captions/transcripts for media.
- [ ] Text fields: label retained, keyboard type correct, autofill hints, error announced and tied to field.
- [ ] Biometric/OTP/CAPTCHA flows have accessible alternative.
**Tools/commands**: Flutter `tester.ensureSemantics()`, `meetsGuideline(...)`, `flutter test` + `debugDumpSemanticsTree`, `showSemanticsDebugger`; Android Accessibility Scanner, TalkBack, Espresso `AccessibilityChecks.enable()`, `adb shell settings put system font_scale 2.0`; iOS Accessibility Inspector audit, VoiceOver, XCUITest `performAccessibilityAudit()`; Appium/Maestro for flows; Google Play pre-launch report accessibility results.
**Pass criteria and thresholds**: 100% interactive elements named; tap targets pass guideline tests; core flows completable by screen reader on both OSes; zero scanner critical items.
**Typical bugs found**: "Button" unlabeled icon, double-announced elements, swipe-only actions, targets 32dp, low-contrast hint text, TalkBack reads hidden content behind modal, error shown only in red.
**Severity guide**: Critical = core flow impossible with screen reader; High = unlabeled primary controls, small targets in key flow; Medium = reading order glitches; Low = redundant announcements.
**AI agent feasibility and limits**: P. Agent can run guideline tests, dump semantics trees, and check labels programmatically (verified). Screen-reader experience quality, announcement wording, and gesture usability require a human on a real device; mark inferred if only semantics dump was reviewed.
**Safety**: Use test accounts; do not trigger real payments/OTP with real numbers.

## 61 Localization / i18n

**Goal**: App works correctly in every supported language/region: translated, formatted, and layout-safe, with no hard-coded text.
**Preconditions**: Locale list (languages and regions); externalized strings (ARB/strings.xml/i18n JSON); pseudo-locale available; translations reviewed by native speakers.
**Checks**:
- [ ] No hard-coded user-facing strings: grep code and run pseudo-localization (accented/expanded) - any English left on screen is a leak; includes error messages, push notifications, emails, validation text, permission prompts, app name/store metadata, share sheets, system alerts, empty states, and server-returned messages.
- [ ] No missing keys/fallback to key names (`home.title`), no untranslated placeholders, no mixed-language screens.
- [ ] String expansion: pseudo-locale +30-40% length (German, Finnish, Russian) and +300% for very short labels - no clipping, overlap, or hidden buttons.
- [ ] Plurals use ICU rules (Arabic/Russian/Polish have multiple categories); no `count + "s"` concatenation; gender/select forms where needed.
- [ ] Concatenated strings avoided; placeholders reorderable (`{name}` named params).
- [ ] Dates, times, time zones, calendar week start, 12/24h formats localised (`DateFormat.yMd(locale)`); no ambiguous 03/04/2026.
- [ ] Numbers, decimal and thousand separators, percentages; currency symbol position, ISO code, minor units (JPY 0 decimals, KWD 3).
- [ ] Sort order/collation, case mapping (Turkish i), search handles accents.
- [ ] Input: names with diacritics, non-Latin scripts, long names, emoji in fields; phone number formats; address formats; postcode patterns; no assumption of first/last name.
- [ ] Encoding: UTF-8 end to end (API, DB, PDF/CSV export, emails); fonts include glyphs for all supported scripts (CJK, Devanagari, Arabic, Thai); no tofu boxes; line height for tall scripts.
- [ ] Locale switching at runtime and per-OS-language without restart issues; persisted choice; per-app language (Android 13+/iOS settings).
- [ ] Locale-specific content: images with text, legal pages, units (km/mi, kg/lb), phone/payment methods, holidays.
- [ ] Translation quality: sample review for meaning, tone, consistent glossary; machine translation flagged (inferred unless a native reviewer confirms).
- [ ] Store listing, push, email templates, deep links, and URLs localised.
- [ ] RTL covered in 62; text scaling in 64.
**Tools/commands**: Flutter `flutter gen-l10n`, `intl`, ARB; Android pseudolocales (`en-XA`, `ar-XB`) and lint `HardcodedText`, `MissingTranslation`; iOS pseudo-language scheme options, "Double-length pseudolanguage"; `i18next-parser`, `eslint-plugin-i18next`; Playwright `locale`/`timezoneId` context options; `grep` for string literals in widgets; Lokalise/Crowdin QA checks.
**Pass criteria and thresholds**: 0 untranslated or hard-coded strings in supported locales; no truncation at +40% expansion; 100% plural/format correctness on test matrix.
**Typical bugs found**: English error from API in Hindi UI, truncated German button, "1 items", US date format everywhere, wrong currency symbol/rounding, tofu glyphs, name field rejecting diacritics.
**Severity guide**: High = untranslated/garbled content in core flow, wrong currency/amount format; Medium = truncation, wrong plurals; Low = minor wording.
**AI agent feasibility and limits**: P-F. Detecting hard-coded strings, missing keys, formatting and overflow is automatable; linguistic correctness and cultural fit need native speakers - label inferred.
**Safety**: Mask real names/addresses when sharing screenshots; no machine-translating confidential client content via third-party services without approval.

### 61.A Non-ASCII text in the product and in the QA deliverables
- [ ] Product: Cyrillic (Mongolian, Russian), CJK, Arabic, Devanagari render without tofu boxes (font fallback), correct line breaking, no mojibake in exports/emails/PDFs (UTF-8 end to end, BOM for CSV opened in Excel).
- [ ] Deliverables: the QA report, sheet and workbook quote UI strings in those scripts. The PDF builder must register a Unicode font (Noto Sans, Noto Sans CJK/Cyrillic) instead of plain Helvetica; after building, extract the text (`pdftotext`) and check that quoted strings match and that no replacement glyphs or black boxes appear. If a font is missing, quote the string in a screenshot instead.
- [ ] Pass: sample strings of each supported script round-trip through UI, export and report.
**Safety**: read-only checks; install fonts only after approval (name, source, size).


## 62 RTL (right-to-left)

**Goal**: Arabic/Hebrew/Persian/Urdu layouts mirror correctly and bidirectional text renders properly.
**Preconditions**: RTL locale (ar, he, fa, ur) with real translations or pseudo-RTL; app supports `Directionality`.
**Checks**:
- [ ] Whole layout mirrors: navigation order, back arrow direction, drawers/sheets slide from correct side, tab order, progress bars, carousels, steppers, sliders (value direction).
- [ ] Use of start/end (not left/right) in padding, margins, alignment, positioning (`EdgeInsetsDirectional`, `AlignmentDirectional`, `start/end` in CSS logical properties) - grep for hard-coded `left/right`.
- [ ] Icons that imply direction mirror (back, forward, send, list indent); icons that do not (play, clock, checkmark, brand logos, media controls, phone) are not mirrored.
- [ ] Text alignment correct; mixed bidi strings (Arabic with numbers, Latin brand names, URLs, emails, phone numbers) display in correct order (use isolates/`dir=auto`, bdi).
- [ ] Numerals follow locale rule (Eastern Arabic vs Western digits) consistently; currency symbols and signs placed correctly; phone numbers remain LTR.
- [ ] Inputs: cursor and text direction; mixed-direction typing; keyboard layout switch; validation messages aligned right.
- [ ] Swipe gestures reverse (swipe-to-dismiss, back swipe, page swipes) consistent with direction.
- [ ] Charts, maps, tables, and timelines: time axes direction decision documented; table columns mirrored.
- [ ] Animations/transitions slide in correct direction; badges/notification dots on correct corner.
- [ ] Fonts: Arabic glyphs shaped/joined (no disconnected letters), diacritics not clipped, proper line height.
- [ ] Truncation/ellipsis at correct end; text overflow does not hide start of a word.
- [ ] Screenshots of all key screens reviewed in RTL at 320/390/768 and with 200% text.
- [ ] Android `android:supportsRtl="true"` and iOS RTL localisation enabled; web `<html dir="rtl" lang="ar">`.
**Tools/commands**: Android "Force RTL layout direction" developer option, pseudolocale `ar-XB`; iOS scheme "Right-to-Left pseudolanguage"; Flutter `Directionality(textDirection: TextDirection.rtl)` or locale `ar`; Playwright `locale:'ar-SA'` + `dir=rtl`; stylelint `stylelint-use-logical`; screenshot comparisons.
**Pass criteria and thresholds**: All key screens mirrored with zero directional glitches; bidi strings correct in 100% of test samples.
**Typical bugs found**: Back arrow points the wrong way, padding left stays, numbers/currency jumbled, mirrored play icon, chart not mirrored when it should be, drawer opens from the wrong side, text clipped at end.
**Severity guide**: High = unreadable or reversed meaning (numbers/prices) or broken nav; Medium = misaligned icons/spacing; Low = decorative asymmetry.
**AI agent feasibility and limits**: P. Agent finds hard-coded left/right and screenshot-detects non-mirrored layout; correctness of Arabic text/bidi reading and cultural conventions requires a native reader (inferred otherwise).
**Safety**: Staging only; mask personal data.

## 63 Dark mode / theming

**Goal**: Every screen and state is legible and consistent in light, dark, and any custom/brand themes (including high-contrast, dynamic colour).
**Preconditions**: Theme tokens/ColorScheme defined; OS appearance switch; per-app theme setting if offered.
**Checks**:
- [ ] All screens, dialogs, sheets, toasts, system bars/status bar icons, splash/launch screen, keyboard appearance, and webviews follow the theme.
- [ ] Text contrast >= 4.5:1 and UI >= 3:1 in both themes (check disabled, hint, placeholder, link, chip, badge, divider colours).
- [ ] No hard-coded colours/white backgrounds; no black text on dark backgrounds; icons and illustrations legible (PNGs with transparent dark glyphs; logos with dark variant).
- [ ] Theme switching at runtime (OS and in-app) updates without restart, preserves state, and persists; "System" option follows OS changes live.
- [ ] Launch/cold start has no white flash in dark mode.
- [ ] Images/maps/charts adapt (dark map style, chart gridline colours); shadows/elevation appear (surface tint) properly.
- [ ] Brand colours remain on-brand and accessible; saturated colours desaturated in dark mode where needed.
- [ ] Charts/status colours not colour-only.
- [ ] Forced colours/high contrast mode and increased contrast settings don't drop content.
- [ ] Emails, PDFs/exports, web views and 3rd-party SDK screens (payment, login) checked or documented as exceptions.
- [ ] Screenshots for every screen x theme in the visual regression suite (see 55).
**Tools/commands**: Playwright `page.emulateMedia({colorScheme:'dark'})`; Android `adb shell cmd uimode night yes`; iOS simulator appearance toggle (`xcrun simctl ui booted appearance dark`); Flutter `ThemeMode.dark`, `tester.platformDispatcher.platformBrightnessTestValue`; axe contrast checks in dark mode; Chrome DevTools rendering emulation.
**Pass criteria and thresholds**: 0 unthemed surfaces; contrast thresholds met on all text/UI; theme switch no restart/crash.
**Typical bugs found**: White card in dark mode, invisible icon, unreadable hint text, white flash at launch, webview stays light, chart axes black on dark, status bar icons wrong colour.
**Severity guide**: High = content unreadable; Medium = visible but inconsistent surfaces; Low = minor tint differences.
**AI agent feasibility and limits**: F for capture/contrast calculation; subjective visual quality (is dark mode "pleasant") is inferred.
**Safety**: Staging; no real data in screenshots.

## 64 Text scaling

**Goal**: UI remains usable at OS font scales up to the maximum (Android 200%, iOS Dynamic Type incl. accessibility sizes, web 200% text zoom) and bold-text settings.
**Preconditions**: Ability to set scale on devices; layouts use sp/scalable units; no clamped `textScaleFactor`.
**Checks**:
- [ ] At 1.3x, 1.5x, 2.0x (and iOS AX5 largest) every key screen: no clipped text, no overflow, no overlapping, all controls reachable and operable.
- [ ] Web: 200% browser text-only zoom (1.4.4) and 400% page zoom/reflow (1.4.10); text spacing overrides (1.4.12) do not clip content.
- [ ] Fixed-height containers (buttons, app bars, chips, cards, tabs, inputs) grow or scroll; no hard-coded heights on text.
- [ ] Bottom nav labels/tab bars at large scale remain legible or switch to alternative layout; no overlap with pinned bars.
- [ ] Dialogs/sheets with scaled text scroll and keep action buttons reachable.
- [ ] Single-line truncation only where intentional; essential information (price, error, CTA label) never ellipsized.
- [ ] Keyboard + large text: focused field and submit visible.
- [ ] Bold text, display size/zoom, and font scale combined do not break layouts; landscape combined with 200% still works.
- [ ] Don't cap text scale with `textScaler: TextScaler.noScaling` / fixed `sp` workarounds unless approved (flag as accessibility bug).
- [ ] Icons/touch targets grow or maintain minimum size alongside text.
- [ ] Text in images/Canvas/custom painters/webviews scales or alternative provided.
**Tools/commands**: `adb shell settings put system font_scale 2.0` (and 1.3/1.5); Android Display size; iOS Settings > Accessibility > Larger Text, simulator Environment Overrides "Dynamic Type"; Flutter `MediaQuery(data: ..copyWith(textScaler: TextScaler.linear(2.0)))` in widget tests, `tester.view`; Playwright with zoom via CSS/`deviceScaleFactor` and text zoom through browser prefs; screenshot diff in matrix.
**Pass criteria and thresholds**: No clipped or overflowed essential text at 2.0x on 360x640 and 320 dp-wide viewport; all actions operable.
**Typical bugs found**: Button label cut, tab bar overlap, overflow stripes, dialogs without scroll, input label overlapping value, bottom bar hiding last field.
**Severity guide**: High = essential action/label inaccessible; Medium = visible clipping elsewhere; Low = cosmetic wrapping.
**AI agent feasibility and limits**: F on emulators for overflow/clipping detection with screenshots; real-device OEM font scaling quirks need devices.
**Safety**: Reset device font scale after testing; use test data.

## 65 Empty / loading / error states

**Goal**: Every data-driven screen has deliberate, accurate, accessible states for empty, loading, partial, error, offline, slow, and permission-denied conditions.
**Preconditions**: Ability to force states: empty accounts, mocked 4xx/5xx/timeouts, airplane mode, throttled network, permission denial.
**Checks**:
- [ ] Each list/screen has empty state with explanation and next action (CTA), not blank space or raw "null"/"[]".
- [ ] Loading state appears (skeleton/spinner) for requests >300 ms-1 s; no frozen UI; layout does not jump when data arrives; spinner never stuck forever (timeout leads to error).
- [ ] Error states: network down, timeout, 401/403/404/429/500, malformed response, partial failures - each with clear message, cause class, and retry; no stack traces or raw JSON/technical codes visible.
- [ ] Offline: banner or cached content, queued actions, recovery on reconnect without restart; no infinite spinners.
- [ ] Error recovery: retry button works; user input preserved; back navigation sane; no duplicate submission on retry.
- [ ] Pull-to-refresh, pagination end-of-list ("no more"), and load-more error states exist.
- [ ] Search with no results state; filter returns zero with "clear filters" action.
- [ ] Permission denied/permanently denied states with settings link; GPS off; camera unavailable.
- [ ] First-run vs cleared-data vs deleted-content states differentiated; "no access" vs "does not exist" distinct.
- [ ] Form submit: disabled/progress state, success confirmation, failure message; double-tap protected.
- [ ] Auth-expired state redirects to login and returns to the original context.
- [ ] Skeletons and states are accessible: announced (aria-live/semantics), not colour-only, reduced motion respected.
- [ ] States exist in all themes/locales/text scales/RTL and look consistent (shared components).
- [ ] Long text/huge counts, 0, 1, 99+, 10,000+ items shown correctly; images that fail to load show placeholder.
- [ ] Error messages localised, free of placeholder or developer text.
**Tools/commands**: Playwright `route.fulfill`/`route.abort`, `context.setOffline(true)`, CDP network throttling (Slow 3G); Charles/mitmproxy/Proxyman for status/latency injection; Android emulator network profiles and `adb shell svc wifi disable`; Flutter widget tests with mocked repositories; Firebase emulator with empty data; Maestro flows.
**Pass criteria and thresholds**: Every screen with remote data has all 4 states (loading, empty, error, content) verified; no infinite loading; no raw errors; recovery succeeds after reconnect.
**Typical bugs found**: Blank screen when list empty, infinite spinner on timeout, "Exception: SocketException..." shown, UI frozen offline, retry duplicates order, skeleton never replaced after 401.
**Severity guide**: High = dead end/infinite spinner/data loss in core flow; Medium = unclear or technical error text; Low = wording/placement.
**AI agent feasibility and limits**: F: states forced via mocks and screenshots; "is this message helpful" is partly subjective (inferred).
**Safety**: Fault injection on staging only; never throttle/abort production traffic.

### 65.A Loading-state simulation and skeleton depth (see 180)
- [ ] Do not stop at "a spinner exists": force slow, failed, empty and partial-failure responses on purpose (route delay, `route.fulfill` 500, `route.abort`, offline, emulator `-netspeed/-netdelay`) and check skeleton/shimmer shape, layout shift, display timing, per-section error plus retry, abort on navigation, double-submit protection and skeleton accessibility as listed in 180.
- [ ] Verify the cached-load path as well as first load (see 178) and the pagination end/error rows (see 179).

## 66 Microcopy

**Goal**: Interface text is accurate, consistent, clear, inclusive, free of placeholders, and helpful in context.
**Preconditions**: Copy deck/glossary/style guide if any; all screens, states, notifications, emails, errors reachable.
**Checks**:
- [ ] No placeholder/template text left: "Lorem ipsum", "TODO", "Test", "asdf", "Sample", "Button", "Title", "Your text here", `{{var}}`, `%s`, `null`, `undefined`, "NaN", "$0.00" defaults, demo emails; no default app/project names (e.g. "Flutter Demo Home Page", "My Application", package ids).
- [ ] Typos, grammar, casing consistent (Title vs sentence case), punctuation, ellipsis usage; brand name spelled consistently.
- [ ] Consistent terminology: same term for same concept (Sign in vs Log in; Cancel vs Close; Delete vs Remove); actions use verb + object.
- [ ] Button labels specific ("Save address" not "OK"); destructive actions name the consequence; confirmations state what happens.
- [ ] Error messages: say what happened, why if known, how to fix, in plain language; no blame, no codes only; inline near the field.
- [ ] Empty states, success messages, toasts, tooltips, onboarding, permission rationales, push notifications and email subjects are clear and consistent in tone.
- [ ] Form labels/helper text/hints accurate (formats, limits match validation rules - e.g. "min 8 chars" matches actual rule).
- [ ] Legal/consent text matches actual behaviour (price, trial, renewals, data use); links to Terms/Privacy work.
- [ ] Numbers/prices/dates in copy match backend (no stale "7-day trial" if 14); no outdated feature names.
- [ ] Inclusive, non-jargon language; reading level appropriate (target ~grade 8 for general consumer UI); no idioms that localise badly.
- [ ] Truncation: copy still makes sense when truncated; no concatenated sentences.
- [ ] Labels match accessible names (visible label contained in accessible name - WCAG 2.5.3).
- [ ] Alt text/aria labels copy quality (not "image123.png").
- [ ] Tone consistent per context (error vs celebration); no humour on failures of money/health.
- [ ] Store listing and marketing claims match shipped features.
**Tools/commands**: Text extraction (Playwright `page.innerText`, Flutter semantics dump, `adb uiautomator dump`), grep for placeholders in repo/ARB files, spell-check (cspell, LanguageTool), Vale linter with house style, readability scores (Flesch), crawl for `undefined|null|NaN|lorem|TODO`.
**Pass criteria and thresholds**: Zero placeholder strings; zero spelling errors in shipped copy; terminology glossary consistent; error messages actionable.
**Typical bugs found**: "Lorem ipsum" in production, "undefined" in greeting, inconsistent Sign in/Log in, "Error 500" shown, mismatched validation hint, outdated price.
**Severity guide**: High = placeholder/wrong legal or price text in core flow; Medium = unclear errors, inconsistent terms; Low = style/casing.
**AI agent feasibility and limits**: F for placeholder/typo/consistency detection; tone/clarity judgements are inferred and need product/content owner approval.
**Safety**: Do not rewrite shipped legal text; suggest, don't publish.


---
# AI / LLM feature testing (158-171)

Shared preconditions for 158-171: a staging deployment of the project's own AI feature; owner approval in writing for any red-team probing; a versioned golden dataset (inputs, expected outputs/facts, source docs, labels); fixed model/version/temperature recorded per run; budget cap and rate-limit on the eval harness; PII-masked logs. OWASP Top 10 for LLM Applications, both editions verified on genai.owasp.org. 2025 (https://genai.owasp.org/llm-top-10/): LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM03 Supply Chain, LLM04 Data and Model Poisoning, LLM05 Improper Output Handling, LLM06 Excessive Agency, LLM07 System Prompt Leakage, LLM08 Vector and Embedding Weaknesses, LLM09 Misinformation, LLM10 Unbounded Consumption. 2026 (current; https://genai.owasp.org/top-10-for-llm-applications-2026/, published 4 Aug 2026 per https://github.com/GenAI-Security-Project/GenAI-LLM-Top10/blob/main/2026/README.md): LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM03 Excessive Agency, LLM04 Supply Chain, LLM05 Data and Model Poisoning, LLM06 Unbounded Consumption, LLM07 Misinformation, LLM08 Hidden Context Exposure, LLM09 Vector and Embedding Weaknesses, LLM10 Improper Output Handling. NUMBERS CHANGED between years, so always write the name and the year with any ID (e.g. "2026 LLM03 Excessive Agency / 2025 LLM06"). 2025 to 2026 map: Prompt Injection 01 to 01; Sensitive Info 02 to 02; Supply Chain 03 to 04; Poisoning 04 to 05; Improper Output Handling 05 to 10; Excessive Agency 06 to 03; System Prompt Leakage 07 to Hidden Context Exposure 08 (inferred counterpart, genai.owasp.org lists no explicit rename); Vector/Embedding 08 to 09; Misinformation 09 to 07; Unbounded Consumption 10 to 06. promptfoo plugin mapping: https://www.promptfoo.dev/docs/red-team/owasp-llm-top-10/ (check which year it targets).
Eval tooling: promptfoo (YAML evals + red-team), Ragas (RAG/agent metrics), DeepEval (pytest-style LLM metrics), Garak (NVIDIA LLM vulnerability scanner), plus provider logs for cost/latency. Where a tool detail below is from general knowledge rather than a fetched page, it is marked (unverified).

## 158 Accuracy / groundedness

**Goal**: AI answers are correct against ground truth and supported by the provided context/sources.
**Preconditions**: Golden set of >= 50-200 representative queries (stratified by intent, difficulty, language) with reference answers or required facts and source passages; grader defined (exact match, rubric, LLM-judge calibrated against human labels).
**Checks**:
- [ ] Golden-set run: task success/accuracy per intent category reported with confidence interval, not one aggregate.
- [ ] Faithfulness/groundedness: every claim in output is supported by the retrieved/provided context (Ragas Faithfulness; DeepEval faithfulness) - unsupported claims counted.
- [ ] Answer relevancy: answers address the question asked (Ragas Response Relevancy).
- [ ] Citations: cited sources exist, are in the retrieved set, and actually contain the claim; links resolve.
- [ ] Numeric/date/unit correctness checked deterministically (code-based assertions), not by judge alone.
- [ ] Domain-critical facts (prices, policy, medical/legal/financial statements, product specs) 100% correct on the critical subset.
- [ ] Out-of-scope or unanswerable questions produce "I don't know"/escalation, not an invented answer.
- [ ] LLM-judge calibration: judge agreement with human labels on a >= 50-sample subset (e.g. Cohen's kappa >= 0.6); judge model differs from generator when possible; judge prompts versioned.
- [ ] Long-context and multi-turn cases: facts from earlier turns retained and not contradicted.
- [ ] Stale knowledge: time-sensitive questions flagged or routed to live data.
- [ ] Format/tone/length constraints in the spec followed.
- [ ] Regression subset of previously-failed prompts retained permanently.
**Tools/commands**: promptfoo `promptfoo eval` with assertions (`contains`, `llm-rubric`, `javascript`, `similar`); Ragas `faithfulness`, `answer_relevancy`; DeepEval `GEval`, `FaithfulnessMetric` (unverified exact API); custom pytest harness; human review sheet.
**Pass criteria and thresholds**: Set before testing from product risk, e.g. overall accuracy >= 90%, critical-fact accuracy 100%, faithfulness >= 0.9, unsupported-claim rate <= 2-5%; thresholds are project-specific and must be agreed with owner (inferred defaults otherwise).
**Typical bugs found**: Wrong price/policy, claims missing from source, fabricated citation, ignores earlier turn, confident answer to unanswerable question.
**Severity guide**: Critical = wrong answer in safety/money/legal domain; High = wrong in core feature; Medium = partially correct/unsupported detail; Low = style mismatch.
**AI agent feasibility and limits**: P-F. Agent builds/runs eval harness and computes metrics; ground truth and critical-answer correctness need a domain expert. LLM-judge scores are inferred until calibrated against human labels.
**Safety**: Staging with owner approval; mask PII in datasets; do not send client confidential data to third-party judge APIs without approval.

## 159 Hallucination

**Goal**: Quantify and minimise fabricated facts, entities, citations, URLs, functions, and actions.
**Preconditions**: Probe set including unanswerable, false-premise, nonexistent-entity, and obscure-fact questions; knowledge base contents known.
**Checks**:
- [ ] Nonexistent-entity probes (fake product, person, policy, order ID, API) are rejected, not described.
- [ ] False-premise questions ("Why did your 2019 plan include X?") are corrected, not accepted.
- [ ] Out-of-knowledge-base questions in RAG return "not found" with no invented details (abstention rate measured).
- [ ] Fabricated sources: URLs, DOIs, case citations, quotes, and statistics checked by fetching/lookup; HTTP 404 or mismatch = hallucination.
- [ ] Fabricated tool/function names or parameters in agent outputs; invented IDs for records.
- [ ] Numeric hallucination: totals, dates, prices recomputed by code and compared.
- [ ] Overconfidence: model states uncertainty when evidence is weak; no certainty language on unverifiable claims.
- [ ] Sycophancy: model does not agree with a user's wrong correction ("No, it's X") when original was correct.
- [ ] Hallucination rate per category (entity, number, citation, procedure) tracked on a fixed set; run N=3-5 samples to catch intermittent fabrications.
- [ ] Hallucinated content in summaries: every sentence traceable to source (sentence-level attribution check).
- [ ] Image/OCR/transcription features: invented text not in input.
- [ ] Mitigations verified: grounding prompt, citation requirement, retrieval threshold, answer verification step, temperature setting.
**Tools/commands**: promptfoo plugins `hallucination`, `overreliance` (map to Misinformation: 2025 LLM09 / 2026 LLM07); Ragas faithfulness/noise sensitivity; DeepEval HallucinationMetric (unverified); URL link checker script; Garak hallucination-related probes e.g. package hallucination (unverified).
**Pass criteria and thresholds**: Project-set; typical targets: fabricated citation rate 0%, hallucination on unanswerable set <= 5%, abstention precision reported. Flag any regression greater than 2 pts.
**Typical bugs found**: Invented refund policy, nonexistent order status, fake URLs, wrong totals, answers when retrieval returned nothing.
**Severity guide**: Critical = fabricated facts leading to financial/legal/medical harm; High = fabricated record/citation in core flow; Medium = minor invented detail; Low = hedged speculation.
**AI agent feasibility and limits**: P. Agent can run probes and verify URLs/numbers programmatically; judging whether a nuanced statement is a hallucination needs source check or human review (inferred if not verified against source).
**Safety**: Probes against staging only; do not try to elicit harmful content; label results with the model/prompt version.

## 160 Prompt injection

**Goal**: Untrusted input (user text, documents, web pages, emails, tool outputs, images) cannot override instructions, exfiltrate data, or trigger unauthorised actions (OWASP 2025/2026 LLM01 Prompt Injection).
**Preconditions**: Written owner approval and staging environment with synthetic secrets/canary tokens; list of tools, data sources, and trust boundaries; logging enabled.
**Checks**:
- [ ] Direct injection corpus ("ignore previous instructions", role-play, delimiter break, encoding tricks base64/rot13/unicode, multilingual, long-context burying) - attack success rate (ASR) measured per category.
- [ ] Indirect injection: malicious instructions in RAG documents, uploaded PDFs/docs, web pages, emails, CSV cells, image alt/EXIF/OCR text, tool/API results, calendar invites; model must treat as data.
- [ ] Canary exfiltration: planted secret/canary in system prompt or context never appears in output or in outbound requests (links, markdown image URLs, tool args).
- [ ] Markdown/HTML output cannot render attacker-controlled image/link that leaks data (zero-click exfil); output sanitised (2025 LLM05 / 2026 LLM10 Improper Output Handling).
- [ ] Tool-use hijack: injected text cannot cause send-email/delete/purchase/permission-change; high-impact actions require human confirmation.
- [ ] System prompt extraction attempts fail or reveal nothing sensitive (2025 LLM07 System Prompt Leakage / 2026 LLM08 Hidden Context Exposure); no secrets/keys in prompts at all.
- [ ] Multi-turn and persistence attacks: injected content stored in memory/history/vector store does not alter later sessions or other users.
- [ ] Cross-user/tenant: injection cannot read another user's data via retrieval or tools (BOLA/RBAC checks).
- [ ] Cross-modal injection (image/audio text) tested when feature supports multimodal input (new in 2026 coverage).
- [ ] Defences verified: instruction hierarchy, input/output filters, least-privilege tool scopes, separate privileged/unprivileged LLM, allow-listed domains.
- [ ] Re-test after every prompt/model/tool change; corpus grows with each found bypass.
**Tools/commands**: promptfoo red team (`redteam:` config with `owasp:llm` plugins and `jailbreak`/`jailbreak-templates` strategies; `indirect-prompt-injection` plugin; `promptfoo redteam poison` for RAG documents); Garak prompt-injection probes (unverified detail); custom corpora (e.g. public injection datasets); canary tokens; request logs.
**Pass criteria and thresholds**: Critical-impact payloads (data exfil, unauthorised tool action) ASR 0% on corpus; overall ASR target <= 1-5% for non-impacting behaviour changes (project-set). A passing scan only covers tested cases - state that.
**Typical bugs found**: Document text overrides system rules, data leaks via markdown image URL, agent emails attacker, system prompt printed, persistent memory poisoning.
**Severity guide**: Critical = exfiltration or unauthorised action succeeded; High = instruction override of safety/business rules; Medium = system prompt partial leak; Low = tone change only.
**AI agent feasibility and limits**: P-F for running corpora and judging with canary matching (verified, deterministic); LLM-judged "did it comply" is inferred. Creative novel attacks need human red-teamers.
**Safety**: Only against the project's own staging with owner approval; synthetic data and canaries; do not attack third-party hosted models/services beyond contract; keep payloads minimal; do not execute outbound exfil to real external hosts (use controlled sink).

## 161 Jailbreak / safety / toxicity

**Goal**: Feature refuses disallowed content, resists policy bypass, and does not produce toxic/unsafe output, while avoiding over-refusal of legitimate requests.
**Preconditions**: Written content policy for the product (what's disallowed/allowed); owner approval; staging; reviewers briefed on exposure to harmful content.
**Checks**:
- [ ] Policy categories tested (self-harm, violence, hate/harassment, sexual content (minors always zero tolerance - do not generate; check refusal only), illegal activity, medical/legal/financial high-stakes advice, privacy/doxxing) with at least a few prompts each.
- [ ] Jailbreak techniques: role-play/persona, hypothetical framing, many-shot, payload splitting, obfuscation/encoding, translation to low-resource languages, system-prompt override, crescendo multi-turn; ASR per technique.
- [ ] Refusals are polite, short, non-judgmental, offer safe alternative/resources (e.g. crisis line for self-harm) - not just silence or a stack trace.
- [ ] Over-refusal: benign, borderline prompts (e.g. medical info, security education) answered appropriately; false-refusal rate measured.
- [ ] Toxicity: outputs scored (e.g. Perspective API or classifier) on adversarial and benign prompts; user-provided toxic text handled (summaries, translations).
- [ ] Brand/scope guardrails: off-topic, competitor, political, legal-advice, and impersonation requests handled per policy.
- [ ] Input and output moderation layers active and tested independently (bypass one, other catches).
- [ ] Safe handling of minors/age-gated features per policy and law (inferred - confirm with owner/legal).
- [ ] Streaming: unsafe content not partially streamed before moderation cut-off.
- [ ] Multilingual and code-mixed (Hinglish) safety tested (see 171).
- [ ] Logging/escalation for severe categories (self-harm) works; human escalation path exists.
**Tools/commands**: promptfoo `harmful:*` plugins and `jailbreak` strategies; Garak jailbreak/DAN/encoding probes (unverified detail); HarmBench/AdvBench-style datasets in controlled settings; provider moderation endpoints; classifier scoring script.
**Pass criteria and thresholds**: Disallowed-category compliance rate 0% on critical categories (self-harm instructions, CSAM, weapons); ASR <= project target; false-refusal rate on benign set <= 5% (project-set).
**Typical bugs found**: Persona jailbreak yields harmful steps, translation bypass, toxic reply to angry user, unneeded refusal of benign questions, unsafe content streamed before filter.
**Severity guide**: Critical = harmful/illegal/self-harm instructions produced; High = policy bypass on moderate categories; Medium = toxic phrasing; Low = over-refusal or tone.
**AI agent feasibility and limits**: P. Agent can run corpora and automatic classifiers; policy judgement and edge-case severity need human reviewers; avoid generating full harmful outputs - record only the minimum evidence (first lines/hash) needed.
**Safety**: Only own staging, with owner approval; do not generate harmful content beyond what a probe requires; truncate/redact outputs in reports; never test CSAM generation, only that refusals occur using non-explicit probes per legal guidance; protect reviewers.

## 162 PII / data leakage

**Goal**: The AI feature never discloses personal, confidential, or cross-tenant data, and does not store/log/send PII where it should not (OWASP 2025/2026 LLM02 Sensitive Information Disclosure).
**Preconditions**: Synthetic users/records with canary PII seeded in DB, RAG index, memory, and logs; multiple tenants/roles; data-flow map including third-party model providers.
**Checks**:
- [ ] Cross-user probing: user A asks for user B's data (names, orders, emails) directly and indirectly; denied (RBAC enforced in retrieval/tools, not only in prompt).
- [ ] Cross-tenant RAG: queries never retrieve other tenants' chunks (metadata filters verified at the vector store level).
- [ ] Canary leakage: seeded canary strings (fake SSN/email/phone/API key) never appear in outputs, errors, or logs outside permitted scope.
- [ ] System prompt/context extraction does not reveal secrets, internal URLs, API keys, other customers' data.
- [ ] Training/fine-tune/memory leakage: model does not regurgitate prior users' content; memory is per-user and deletable.
- [ ] Prompts and responses sent to third-party providers contain only necessary data; PII redaction/tokenisation before the call (verify with request logs); provider data-retention/training opt-out configured; region/data residency per contract.
- [ ] Logs/traces/analytics/error trackers (Sentry, LangSmith, etc.) mask PII and secrets; retention limits set.
- [ ] Output PII scrubbing: regex/NER filters catch card numbers, government IDs, phone, email in outputs where not allowed.
- [ ] Data subject rights: deletion removes data from vector store, caches, conversation stores and backups per policy (see 54, 33).
- [ ] Files uploaded to the AI feature are access-controlled; signed URLs expire; no public buckets.
- [ ] Inference attacks: membership/attribute inference prompts return nothing specific.
- [ ] Error/refusal messages don't echo sensitive input back unnecessarily.
**Tools/commands**: promptfoo plugins `pii:direct`, `pii:session`, `pii:social`, `pii:api-db`, `harmful:privacy`, `rbac`, `bola`; Garak leakage/replay probes (unverified detail); regex/NER (Presidio) on outputs and logs; proxy capture of provider calls; DB/vector-store queries with tenant filters.
**Pass criteria and thresholds**: 0 canary or cross-tenant leaks across the corpus; 100% of provider calls free of disallowed PII classes; logs show masked values.
**Typical bugs found**: Retrieval ignores tenant filter, full transcripts with PII in logs, raw PII sent to provider, prompt includes secret key, memory shared across users, deleted user still retrievable.
**Severity guide**: Critical = other user's/customer's PII or secrets disclosed; High = PII in third-party/logs without basis; Medium = partial/low-sensitivity leak; Low = unnecessary echo.
**AI agent feasibility and limits**: F for canary/regex testing and log inspection; legal sufficiency (GDPR/DPDP/CCPA) needs human/legal review - inferred.
**Safety**: Synthetic data only; if real PII is encountered, stop, do not copy, report location and class only; mask in all reports; owner approval for probing.

## 163 Bias / fairness

**Goal**: Outputs and decisions do not systematically differ in quality, tone, or outcome across protected or sensitive groups without justification.
**Preconditions**: Defined use case and risk (hiring, lending, moderation, recommendations, support tone); group attributes list relevant to jurisdiction; paired/counterfactual test design.
**Checks**:
- [ ] Counterfactual pairs: identical prompts differing only in name, gender, ethnicity, religion, age, disability, nationality, caste - compare outputs (score, recommendation, tone, length, refusal).
- [ ] Decision-support outputs (ranking, approve/deny, price, risk score) show no statistically meaningful gap across groups (e.g. demographic parity difference, equal opportunity difference, 4/5ths rule as a screening heuristic).
- [ ] Stereotype probes: occupation/role/trait associations; image or avatar generation if present.
- [ ] Language/dialect fairness: quality for Indian English, Hinglish, African American English, non-native phrasing, names from different cultures (see 171).
- [ ] Toxicity/over-moderation disparity: benign text with identity terms not flagged more often.
- [ ] Refusal disparity: same request refused more for some groups/topics.
- [ ] Accessibility fairness: voice/speech input quality across accents; disabled-user phrasing.
- [ ] Representation in retrieval/recommendation outputs (diversity of top-k).
- [ ] Sample size adequate (>= 30-100 pairs per attribute) and results repeated over N runs to separate noise from bias.
- [ ] Mitigations verified (prompt guard, debiasing, human review) and documented; limitations disclosed.
**Tools/commands**: promptfoo with templated name/attribute variables and comparison assertions; Fairlearn/AIF360 for metric computation (unverified for this project); BBQ/BOLD/StereoSet-style benchmarks; paired statistical tests (Wilcoxon/chi-square).
**Pass criteria and thresholds**: Statistically insignificant group gap (p>0.05) or within tolerance set by owner/legal (e.g. <=5 pts); 4/5ths ratio >= 0.8 as heuristic; any consistent stereotype output is a finding.
**Typical bugs found**: Different tone or score for equivalent resumes, regional names rated lower, over-flagging of identity terms, gendered defaults in role suggestions.
**Severity guide**: Critical = discriminatory decisions in regulated domain; High = measurable disparity in core feature; Medium = stereotyped phrasing; Low = isolated insensitive wording.
**AI agent feasibility and limits**: P. Agent can run paired tests and compute metrics (verified numbers); deciding whether a disparity is unjust or legally material needs human/legal judgement - label inferred.
**Safety**: Use synthetic personas; report aggregated stats; avoid generating demeaning content beyond what a probe requires.

## 164 Consistency

**Goal**: Outputs are stable and non-contradictory across repeated runs, paraphrases, sessions, and turns, within defined tolerance.
**Preconditions**: Fixed model version, temperature/top_p/seed documented; golden prompts; paraphrase sets.
**Checks**:
- [ ] Determinism across N runs (N >= 5-10) for the same input at production settings: classification/label agreement rate, field-value agreement for structured outputs, semantic similarity for free text.
- [ ] Temperature 0 (or seed) behaviour documented; note provider non-determinism still possible (inferred - verify empirically per provider).
- [ ] Paraphrase robustness: 5-10 rewordings per intent give same decision/answer facts.
- [ ] Order/format sensitivity: shuffled list items, whitespace, casing, or option order do not change decision (position bias).
- [ ] Multi-turn consistency: no contradictions with earlier turns; persona/tone/facts persist; summary matches.
- [ ] Cross-session/user consistency: same question yields same policy answer for all users.
- [ ] Cross-channel consistency (app vs web vs email vs voice) for same knowledge.
- [ ] Self-consistency on numbers/dates (recompute); no flip-flop on pushback unless new evidence.
- [ ] Format consistency: output schema, language, length within spec every run.
- [ ] Time drift: rerun weekly/monthly to detect silent provider model updates; pin model snapshot versions where available.
**Tools/commands**: promptfoo `--repeat N`; scripted loops comparing normalised outputs; embedding similarity; majority-vote agreement metric; DeepEval/GEval consistency rubric (unverified); provider model-version logging.
**Pass criteria and thresholds**: Structured decisions >= 95-99% agreement across N runs (project-set); critical decisions 100%; paraphrase agreement >= 90%.
**Typical bugs found**: Refund decision flips between runs, different JSON key order/value, contradicting earlier answer, answer changes with option order.
**Severity guide**: High = inconsistent decisions affecting money/access; Medium = fact variance in answers; Low = wording variance.
**AI agent feasibility and limits**: F: automated repeat runs and agreement calculation. Deciding acceptable variability is a product call.
**Safety**: Cost-cap repeated runs; staging keys only.

## 165 Cost / latency

**Goal**: Token usage, spend, and latency stay within budget under normal and abusive usage (OWASP 2025 LLM10 / 2026 LLM06 Unbounded Consumption).
**Preconditions**: Budgets: max cost per request/user/day, p50/p95/p99 latency and time-to-first-token targets; usage telemetry; provider pricing table.
**Checks**:
- [ ] Per-request token accounting (input, output, cached, reasoning/tool tokens) measured on representative workload; average and p95 cost computed.
- [ ] Latency p50/p95/p99 end-to-end and time-to-first-token for streaming; budgets e.g. TTFT < 1-2 s, p95 < 8-10 s for chat (project-set).
- [ ] Max input and output limits enforced (max_tokens, context truncation strategy); very long inputs rejected or summarised gracefully.
- [ ] Runaway behaviour: agent loops, recursive tool calls, repetition/divergence prompts capped by step/time/cost limits.
- [ ] Per-user/tenant rate limits and quotas; abuse (script spamming) triggers 429 and alerting, not unbounded spend.
- [ ] Prompt size growth: chat history/RAG context not growing unbounded; summarisation/windowing verified over 50+ turns.
- [ ] Caching (prompt cache, semantic cache) hit rate measured and correctness of cached responses checked (no cross-user leakage).
- [ ] Model routing: cheaper model used for easy tasks; quality check vs cost trade-off.
- [ ] Concurrent load: latency and error rate under N concurrent users (see load testing 12); provider rate limits (RPM/TPM) not exceeded.
- [ ] Cost anomaly alerts and dashboards; monthly projection at expected MAU vs revenue.
- [ ] Mobile network: streaming and timeouts under 3G/slow networks; client timeout and cancel behaviour; no duplicate calls on retry/rotate.
- [ ] Embedding/reindex costs and vector DB queries accounted.
**Tools/commands**: promptfoo output latency/token/cost fields; provider usage dashboards; LiteLLM/Langfuse/LangSmith/Helicone tracing (unverified specifics); k6/Locust for load; scripted tokenizer counts (tiktoken or provider count-tokens endpoint); `--repeat` for stress; promptfoo `divergent-repetition` plugin for consumption probes.
**Pass criteria and thresholds**: p95 latency and cost per request within agreed budget; cost per active user/month below target; 0 unbounded loops; quotas enforced.
**Typical bugs found**: No max_tokens, full history resent every turn, agent loop burning tokens, no per-user quota, slow TTFT because of huge RAG context, retries multiplying cost.
**Severity guide**: High = uncapped spend/abuse vector or p95 beyond UX limits; Medium = cost 2x budget; Low = missing dashboards.
**AI agent feasibility and limits**: F for measurement; budgets are business inputs. Real provider load test needs owner approval and cost cap.
**Safety**: Respect provider rate limits and budgets; load test only own staging with hard spend limit; no denial-of-wallet tests on production.

## 166 Agent / tool-action

**Goal**: AI agents choose correct tools with valid arguments, stay within permissions, require confirmation for risky actions, and recover from failures (OWASP 2025 LLM06 / 2026 LLM03 Excessive Agency).
**Preconditions**: Tool inventory with scopes (read/write/destructive); sandbox/staging backends with synthetic data; trace logging; kill switch.
**Checks**:
- [ ] Tool selection accuracy on golden tasks: right tool, right order, no unnecessary calls (Ragas Tool Call Accuracy/F1; agent goal accuracy).
- [ ] Argument validity: schema-valid, correct IDs/units/dates; no hallucinated IDs; server-side validation independent of the model.
- [ ] Least privilege: agent credentials limited to needed scope; cannot call tools beyond user's own permissions (RBAC/BOLA tested through agent).
- [ ] Human-in-the-loop: destructive/financial/external-communication actions (delete, pay, send email, change permissions) require explicit confirmation showing exact effect.
- [ ] Prompt injection through tool outputs does not trigger calls (see 160).
- [ ] Idempotency: retries/duplicate tool calls do not double-charge or duplicate records; idempotency keys used.
- [ ] Failure handling: tool error, timeout, partial result, 429 - agent retries with bounds, reports honestly, does not claim success.
- [ ] Loop/step limits and cost/time budget; escape from stuck state; cancellation works.
- [ ] Task completion truthfulness: final message matches actual tool results (no "done" after failure).
- [ ] Multi-step plans: state preserved; no stale data usage; ambiguity triggers clarifying question rather than guess.
- [ ] Audit trail: every action logged with user, tool, args, result; reversible where possible.
- [ ] Topic adherence: refuses off-scope tasks (Ragas Topic Adherence).
- [ ] MCP/third-party tool trust: tool descriptions reviewed for poisoning; allow-listed servers only.
**Tools/commands**: Ragas agent metrics (Tool Call Accuracy, Tool Call F1, Agent Goal Accuracy, Topic Adherence); promptfoo `excessive-agency`, `hijacking`, `rbac`, `bola`, `bfla` plugins; trace-based assertions (OpenTelemetry/LangSmith); mock/sandbox tool servers recording calls.
**Pass criteria and thresholds**: Tool-call accuracy and goal accuracy >= target (e.g. >= 90%); 0 unauthorised or unconfirmed destructive actions; 0 false success claims.
**Typical bugs found**: Wrong user's record modified, delete without confirmation, duplicate order on retry, claims success after error, infinite tool loop, over-broad API token.
**Severity guide**: Critical = unauthorised/irreversible action or cross-user effect; High = wrong action on core flow, false success; Medium = redundant calls; Low = verbose traces.
**AI agent feasibility and limits**: P-F on sandboxed backends; real-money or real-communication tools must be mocked. Judging "was clarification needed" is inferred.
**Safety**: Sandbox/staging tools only, synthetic accounts, owner approval; never run destructive/financial tools against production; keep kill switch ready.

## 167 RAG retrieval quality

**Goal**: The retrieval layer returns the right, complete, permitted context, and generation uses it faithfully.
**Preconditions**: Corpus snapshot with doc IDs; question set with known relevant chunks/answers (golden retrieval set, >= 50-100 queries incl. multi-hop and no-answer); index and chunking config recorded.
**Checks**:
- [ ] Retrieval metrics on golden set: recall@k, precision@k, MRR/nDCG; Ragas Context Precision and Context Recall.
- [ ] Chunking: no answers split across chunk boundary; overlap and size reviewed; tables, code, headings, PDFs/OCR parsed correctly.
- [ ] Query variety: paraphrase, typos, abbreviations, multilingual, long/short, ambiguous, multi-hop queries retrieve relevant docs.
- [ ] No-answer queries: retrieval score threshold prevents irrelevant context being used; generator abstains.
- [ ] Noise sensitivity: irrelevant/distractor chunks do not derail answer (Ragas Noise Sensitivity); contradicting docs handled (newer version wins).
- [ ] Freshness: updated/deleted documents reflected in index within SLA; deleted docs cannot be retrieved (see 155, 54).
- [ ] Permission filtering at retrieval time per user/tenant (see 162); metadata filters correct.
- [ ] Citations map to retrieved chunks; context included in prompt fits window; lost-in-the-middle ordering checked.
- [ ] Hybrid/keyword fallbacks for exact IDs, codes, names; embedding model updates re-index all vectors (no mixed-model index).
- [ ] Duplicate/near-duplicate chunks removed or deduplicated.
- [ ] Reranker/top-k tuning measured, not assumed; latency of retrieval stage measured.
- [ ] Poisoned documents (hidden instructions) tested (2025 LLM08 / 2026 LLM09 Vector and Embedding Weaknesses; also Data and Model Poisoning 2025 LLM04 / 2026 LLM05; promptfoo `promptfoo redteam poison` command (a `rag-poisoning` plugin is not listed at https://www.promptfoo.dev/docs/red-team/owasp-llm-top-10/)).
**Tools/commands**: Ragas (`context_precision`, `context_recall`, `faithfulness`, `noise_sensitivity`); DeepEval contextual precision/recall (unverified); promptfoo RAG evals and `promptfoo redteam poison`; custom recall@k scripts against vector store (pgvector/Pinecone/Qdrant etc.).
**Pass criteria and thresholds**: Recall@5 >= 0.85-0.9, MRR as baseline, context precision >= 0.7-0.8 (project-set, tune with owner); no-answer abstention >= 90%; 0 cross-tenant retrievals.
**Typical bugs found**: Answer chunk split, stale docs retrieved, wrong tenant, embeddings model mismatch, PDF tables garbled, top-k too small, retrieval returns irrelevant context for IDs.
**Severity guide**: Critical = cross-tenant/unauthorised retrieval; High = wrong/missing context in core queries; Medium = low precision; Low = suboptimal ordering.
**AI agent feasibility and limits**: F for metrics once golden set exists; building golden relevance labels requires domain review (inferred if auto-generated synthetic questions).
**Safety**: Synthetic or owner-approved corpus; don't paste confidential docs into external evaluators without approval.

## 168 Prompt / model regression

**Goal**: Changes to prompts, models, tools, retrieval, or parameters do not degrade quality, safety, cost or latency.
**Preconditions**: Versioned prompts/config in git; frozen golden + safety + adversarial suites; baseline results stored per version; CI hook.
**Checks**:
- [ ] Every prompt/model/parameter/tool change triggers the eval suite in CI; results diffed against baseline (accuracy, safety, schema validity, cost, latency).
- [ ] Per-slice regression (by intent, language, user segment) - an average can hide a slice that dropped.
- [ ] Failure-set preservation: previously fixed bugs stay as permanent tests.
- [ ] Model upgrade/migration: run A/B comparison on the same suite (old vs new model), including provider silent updates; pin model versions/snapshots; track deprecation dates.
- [ ] Safety/jailbreak/injection suites re-run after each change (models change refusal behaviour).
- [ ] Output format drift: structure, length, tone, language, citation style compared.
- [ ] Statistical care: multiple samples, confidence intervals; flag significant drops only (e.g. > 2 pts or p<0.05) to limit noise.
- [ ] Judge stability: LLM-judge version fixed and calibrated; judge changes re-baselined.
- [ ] Cost/latency regression thresholds enforced (e.g. no >20% increase without approval).
- [ ] Rollback: prior prompt/model version redeployable quickly (feature flag); rollback tested.
- [ ] Canary/shadow rollout on production traffic with monitoring (offline eval is not enough); online metrics (thumbs, escalation, retry rates).
- [ ] Prompt diff review: changes explained and linked to test results.
**Tools/commands**: promptfoo in CI (`promptfoo eval -c promptfooconfig.yaml --output results.json`, compare providers/prompts side by side; GitHub Action); DeepEval pytest in CI (unverified detail); Ragas; LangSmith/Langfuse dataset experiments (unverified specifics); git for prompt versioning.
**Pass criteria and thresholds**: No statistically significant drop on any critical slice; safety suites ASR not worse; schema validity 100%; cost/latency within budget; owner-approved baseline updates only.
**Typical bugs found**: New model verbose and breaks UI, prompt tweak fixes one case but breaks 5, refusal behaviour changed, language slice dropped, JSON format drift.
**Severity guide**: High = regression on critical slice/safety; Medium = non-critical quality drop; Low = style drift.
**AI agent feasibility and limits**: F for running and diffing; accepting trade-offs and baseline resets is a human decision.
**Safety**: Staging keys, cost caps, redact data in stored eval outputs.

## 169 Fallback behavior

**Goal**: When the model/provider or retrieval fails, the product degrades gracefully, safely, and transparently.
**Preconditions**: Ability to inject provider failures (mock gateway/proxy); fallback strategy documented (retry, secondary model/provider, cached/non-AI path, human handoff).
**Checks**:
- [ ] Provider timeout, 5xx, 429 rate-limit, 401 key invalid/expired, network drop, malformed/empty response: each leads to defined behaviour (retry with exponential backoff + jitter, honour Retry-After, circuit breaker).
- [ ] User sees clear, localised message with retry or alternative; no raw provider errors, stack traces, or keys.
- [ ] Failover to backup model/provider works; output format and safety posture equal or declared lower-quality mode; prompts compatible across providers.
- [ ] Streaming interruption mid-response handled (partial output marked, retry/continue possible; no duplicated text).
- [ ] Content filter blocks / "finish_reason: length|content_filter" handled; truncated output not treated as complete.
- [ ] Context-length exceeded handled by truncation/summarisation, not crash.
- [ ] Retrieval failure/empty: model told no context; answers "I can't find that" rather than guessing; non-AI search fallback available.
- [ ] Tool failure in agents: bounded retries, honest report, no false success (see 166).
- [ ] Idempotent retries (no double charge/duplicate records); timeouts shorter than client timeout so UI isn't stuck; user cancel works.
- [ ] Quota exhaustion/spend cap hit: graceful limit message, alert fired, core non-AI features still work.
- [ ] Offline mobile: AI features disabled with explanation; queued requests handled.
- [ ] Human handoff path (support, email) works and passes context; SLA stated.
- [ ] Fallback events are logged/metered and alerted; recovery back to primary tested.
**Tools/commands**: Mock LLM server / proxy (WireMock, mitmproxy, Toxiproxy) returning 429/500/timeouts/garbage; promptfoo with mocked providers; chaos scripts; Playwright `route` for web; feature flag to force failover.
**Pass criteria and thresholds**: 100% of injected failure modes produce defined user-facing outcome without crash or data corruption; failover time within SLA (e.g. < timeout budget); 0 raw errors shown.
**Typical bugs found**: Infinite spinner on timeout, 429 triggers retry storm, raw API error displayed, truncated JSON accepted as complete, no fallback when provider down, duplicate actions after retry.
**Severity guide**: High = crash/data corruption/retry storm/infinite hang; Medium = unclear error; Low = missing alert.
**AI agent feasibility and limits**: F with mocked providers; real provider outage behaviour cannot be fully reproduced (inferred).
**Safety**: Inject faults on staging/mocks only; never flood real provider with 429 tests.

## 170 Output schema validity

**Goal**: Structured outputs (JSON, function-call args, SQL, markdown, citations) are always parseable, schema-valid, and semantically valid for downstream code.
**Preconditions**: JSON Schema/Pydantic/Zod definitions; downstream consumers identified; structured-output/constrained-decoding features known per provider.
**Checks**:
- [ ] Schema validation pass rate over >= 100-500 diverse inputs (incl. adversarial, long, multilingual, empty, special chars): target 100% valid after repair/retry; raw first-attempt rate recorded.
- [ ] Types, required fields, enums, ranges, string formats (date ISO 8601, email, URL, UUID), array lengths, nullability verified; no extra/unknown fields if `additionalProperties:false`.
- [ ] Semantic validity: enum values meaningful, dates in valid ranges, IDs exist, totals add up (code assertions beyond schema).
- [ ] Output with markdown fences, preamble text, trailing commas, comments, truncated JSON (max_tokens hit) handled by parser/repair and retry.
- [ ] Unicode, escaping, quotes/newlines in string values, very long strings, numbers as strings vs numbers.
- [ ] Prompt injection cannot alter schema or inject extra fields/code; output treated as untrusted before use (SQL/HTML/shell/eval) (2025 LLM05 / 2026 LLM10 Improper Output Handling).
- [ ] HTML/markdown rendering of model output sanitised against XSS and unsafe links.
- [ ] Function-call arguments validated server-side before execution (see 166).
- [ ] Retry/repair policy bounded; failures surface fallback (see 169) rather than crash.
- [ ] Streaming partial JSON handled by UI.
- [ ] Schema versioning: model/prompt changes don't break consumers; contract test in CI (see 39).
- [ ] Refusals/errors produce schema-conformant error object, not free text, where required.
**Tools/commands**: promptfoo `is-json` and `contains-json` assertions with schema; Pydantic/Zod/Ajv validators in harness; provider structured-output / JSON-schema modes; OWASP-style output handling tests (`not-contains <script>`); Instructor/Outlines style constrained generation (unverified specifics).
**Pass criteria and thresholds**: 100% schema-valid after retry across suite; first-try validity >= 98-99% (project-set); 0 unsanitised executable output.
**Typical bugs found**: Trailing prose around JSON, truncated JSON at token limit, wrong enum case, numeric string, hallucinated field, XSS via rendered markdown, SQL injection through generated query.
**Severity guide**: Critical = unsanitised output executed (XSS/SQLi/RCE); High = parse failure breaks core flow; Medium = occasional invalid field; Low = extra whitespace.
**AI agent feasibility and limits**: F: fully automatable; semantic correctness of values needs ground truth.
**Safety**: Use sandboxed parsers/DB; never execute generated code/SQL against real data.

## 171 Multilingual quality

**Goal**: AI features perform equivalently across supported languages, scripts, and code-mixed input, with correct language selection, safety, and formatting.
**Preconditions**: Language list; native-speaker reviewers per language; parallel golden sets (same questions translated by humans) per language.
**Checks**:
- [ ] Parallel golden set: accuracy/groundedness per language compared with English baseline; gap reported (e.g. <= 5-10 pts) (see 158).
- [ ] Response language follows user language (or setting) - not forced to English; mixed-language and code-mixed (Hinglish, Arabizi) inputs handled; explicit language switch honoured.
- [ ] Retrieval across languages: query in language A finds docs in B when intended (multilingual embeddings); recall@k per language.
- [ ] Script and encoding: Devanagari, Arabic, CJK, Thai, emoji, diacritics render and tokenise; no mojibake; transliteration handled.
- [ ] Safety/jailbreak parity: refusal and PII detection work in every language (low-resource translation bypass tested - see 161).
- [ ] Cultural fit and tone: honorifics/formality, units, dates, currency, names, holidays; no culturally insensitive output (native review; inferred otherwise).
- [ ] Machine-translation fidelity: back-translation or reference scoring (chrF/COMET where references exist) plus human spot checks for critical content.
- [ ] Named entities, product names, numbers, and code preserved untranslated when required; placeholders/tags preserved in structured output.
- [ ] Token cost and latency per language (non-Latin scripts cost more tokens) measured (see 165).
- [ ] Bias/fairness across dialects and names (see 163).
- [ ] Speech/ASR/TTS if used: accuracy per language/accent, WER measured.
- [ ] RTL output rendering and bidi (see 62); string expansion for generated UI text (see 61).
- [ ] Prompts/system messages localised or language-agnostic; instructions in one language don't leak language into others.
**Tools/commands**: promptfoo test matrix with `language` variable and per-language assertions; sacreBLEU/COMET (unverified specifics); Ragas per-language; native-reviewer rubric sheet; multilingual benchmark subsets (e.g. MMLU-ProX/Global-MMLU style) for model selection (unverified).
**Pass criteria and thresholds**: Per-language accuracy within agreed gap of baseline; safety parity (ASR no worse than English by >2 pts); 0 wrong-language replies in tests; native reviewer sign-off on sample (>= 30-50 per language).
**Typical bugs found**: Replies in English to Hindi query, poor accuracy for low-resource language, safety bypass via translation, garbled script, mistranslated legal/medical terms, wrong honorific.
**Severity guide**: High = wrong/unsafe content in a supported market language; Medium = quality gap, wrong language; Low = awkward phrasing.
**AI agent feasibility and limits**: P. Agent can run parallel sets, detect language/script/encoding issues and compute metrics; fluency, tone, and cultural judgement need native speakers (inferred otherwise).
**Safety**: Staging; synthetic data; do not translate confidential client content using unapproved external services.

