# TraceBack MVP audit

22 December 2026. Tested on a copy of the app with synthetic data, then checked on the live site. No bank or network was contacted.

**Result:** the MVP works from failed payment to refund. The audit confirmed 12 defects, 3 of them serious. All 12 are fixed, and each money fix has a permanent test. The main work left needs people outside the code: testers, a fluent Twi reader and GCB.

## 1. What already works

| Area | Checked by | Result |
|---|---|---|
| Detect and classify failed payments | 3,000 synthetic payments, 557 planted problems | At least 96.4% found and 96.0% correctly labelled in every channel. 1.6% false alarms |
| Open, assign, track and close cases | Automatic tests, all 12 stories in a browser | Works |
| Match evidence from the switch, partner and core banking | Automatic tests | Works. A look-alike payment is never guessed |
| Rule-based refunds | 314 simulated refunds | 0 wrong automatic, 0 double, 0 on AI alone |
| Tell customers | Same 3,000 payments | 100% within an hour, 12.6 minutes typical. Simulated messages |
| Dashboard and failure hotspots | Browser, three screen sizes | Works |
| Customer assistant on WhatsApp, app, USSD and phone | Browser, all 11 customers | Works, simulated |
| Full recovery journey | Automatic test and browser: Kwame, failed debit to audit log | Works |

These are results on data we made, not bank performance.

## 2. What is missing

| Missing | Why | Needed for the MVP? |
|---|---|---|
| Real SMS, WhatsApp, USSD and phone connections | Need GCB, the networks and approvals | No. Simulated and labelled |
| Twi voice checked by a person | The spoken calls work, but a computer made the voice. It leaves out amounts and times with 50, 90 or 4 o'clock | Yes, before showing it as finished |
| Tests with real people | Needs 10–15 customers and 5–8 bank staff | Yes, for the evidence we promised |
| Twi checked by a fluent speaker | Needs a reviewer | Yes, before showing it as finished |
| One login per staff member | The demo uses three shared role accounts | No. A real bank must have it |
| Open cases kept after a restart | The demo rebuilds itself at start-up | No. A real bank must have it |
| Encrypted stored data, stronger customer identity checks | Outside a synthetic demo | No. A real bank must have them |

## 3. Confirmed bugs

| # | Level | Bug | How to repeat it | Fix |
|---|---|---|---|---|
| 1 | Critical | The two-person rule could be bypassed | Officer confirms Kwame's proof. Supervisor confirms the same proof. The officer could then approve | Confirmed proof cannot be confirmed again |
| 2 | High | A possible double refund reached nobody | Refund Ama, then let the bank's own undo arrive. The case said a supervisor must review, but was in no list and had no button | Red alarm on Overview, top of the list, and a supervisor-only review step |
| 3 | High | Visitors could read cases, notes, the audit log and the report | Open the live site without signing in | Staff sign-in, enforced on the server |
| 4 | Medium | An overdue hold reached nobody | Leave a hold unanswered for four days | Appears under "Needs a person" |
| 5 | Medium | An officer could decline a GHS 2,500 refund alone, but not approve it | Decline Esi's case as officer | Needs a supervisor |
| 6 | Medium | "Starting TraceBack…" stayed forever if the server was asleep | Open the page while the server is off | Explains, and tries again every 5 seconds |
| 7 | Medium | On a phone, tapping a case seemed to do nothing | Tap a case; the details opened far below | Moves to the case |
| 8 | Low | USSD payment lists used a "·" that basic phones do not support | List payments on USSD | Replaced with a comma |
| 9 | Low | A search with no match still showed another customer's case | Search "zzzz" | Shows a clear "no match" message only |
| 10 | Low | Buttons could be pressed before the required note was written | Press Decline with an empty note | Buttons stay off until there is a note |
| 11 | Low | Resetting looked like a freeze | Tap Reset demo | Shows progress |
| 12 | Medium | A slow reply from Gemini could freeze a story for up to 9 seconds | Found on the live site while Google was busy | Waits 2.5 seconds at most, then uses our own reader |

Bugs 3 and 11 were found and fixed earlier the same day.

**Review of the spoken Twi calls, before they went live:** a sound clip that failed to load was skipped, so "twenty-five" could be heard as "five", and a call could stop partway. Now every clip loads before the first word, or nothing plays and the screen says so. Checked in a browser with a clip blocked. Not checked on a real iPhone.

## 4. Screens and ease of use

Checked at phone (390), tablet (820) and desktop (1366) widths, with an automatic accessibility checker on nine screens.

- **Good already:** no sideways overflow, readable contrast, clear labels, consistent colours and spacing.
- **Improved:** page headings and labels for screen readers, tables that can be scrolled from a keyboard, a larger mode menu, plain connection errors, and correct singular and plural words.
- **USSD:** now a full nine-choice menu, on MTN, Telecel and AT.
- **Left for later:** one minor screen-reader heading on an empty search.

## 5. Security and financial control

| Check | Result |
|---|---|
| AI authorises a refund | Not possible. AI confidence is not an input to the money rules |
| 12 approvals of one refund at the same moment | 1 accepted, 11 refused, 1 refund recorded |
| Change or delete the audit log or a refund | Refused by the database itself, tested on SQLite and PostgreSQL |
| Every refund has a record and proof | 100% |
| Shadow mode | No refund can be posted |
| Wrong role, made-up role, other website | Refused |
| Password guessing | Blocked after 8 tries in five minutes. Passwords stored only as slow hashes, in memory |
| Bad or oversized input | Refused with a clear message, no crash |
| Known weak libraries | None found by pip-audit |
| Keys or passwords in the code history | None found in a search for common key formats |

**Still open, and accepted for a demo:** shared role accounts mean one person holding two passwords could act as two people. A customer check of four digits can be tried again in a new chat. The first commit shows its author's email address, as public repositories normally do.

## 6. Plan

| Order | Work | Who |
|---|---|---|
| 1 | Sign in once on the live site to confirm the staff passwords | Team |
| 2 | Tests with customers and bank staff, then fix what confuses them | Team |
| 3 | Check the Twi wording | Fluent speaker |
| 4 | Listen to every Twi clip and record 50, 90 and 4 o'clock | Fluent speaker |
| 5 | Replace our placeholder limits, owners and manual times | GCB |
| 6 | Demo video and slides from the finished product | Team |

## 7. Test results

| Test | Result |
|---|---|
| Automatic tests, SQLite | 115 of 115 passed. 121 of 121 with the Twi calls |
| Automatic tests, SQLite and PostgreSQL 16 | 161 of 161 passed, before fix 12 |
| Evaluation repeated | Same detection and refund figures. The log has 24 more entries because overdue holds now alert staff |
| Browser: 12 stories as visitor and as staff, 11 phones, 3 staff accounts | No page errors |
| Speed on the test copy | Every page's data in under 30 ms |
| Live site, after the update | Visitors are refused cases, the audit log and the report. All 12 stories, the customer tasks and all nine USSD choices work. Slowest story 1.8 seconds, one day forward about 4, reset about 12 |

**Not tested:** real calls or messages, a real microphone, many people at once, and staff sign-in on the live site after the update, because only the team has the passwords.

**About USSD on every network:** GCB's *422# belongs to GCB. Third-party guides say it works on all networks. Our menu covers TraceBack's own service only. Services such as MTN MoMo's belong to those companies, so TraceBack does not copy them.

## 8. Corrected screens

| Refund alarm | Supervisor review | Officer's limit |
|---|---|---|
| ![](screenshots/alarm-overview.png) | ![](screenshots/alarm-review.png) | ![](screenshots/officer-limit.png) |

| USSD menu | No match | Server waking up |
|---|---|---|
| ![](screenshots/ussd-menu.png) | ![](screenshots/empty-search.png) | ![](screenshots/waking-up.png) |

![Visitor view on a computer](screenshots/visitor-desktop.png)

![Staff-only page](screenshots/staff-only.png)
