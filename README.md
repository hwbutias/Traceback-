# TraceBack

TraceBack finds payments where the customer was debited but nothing arrived. It works out what happened, refunds the clear cases safely, sends the rest to one owner with the evidence, and tells the customer before they ask.

**Live demo:** https://traceback-demo.onrender.com. It runs on a free server, so the first page can take a minute or more to wake up.

**Built by Team IntegraFlow** as a prototype for GCB, for the ATF AI Challenge. **All data is synthetic and all refunds are simulated.** It is not connected to any bank, GhIPSS or telecom system.

## What works

| Area | What it does |
|---|---|
| **Detection and reconciliation** | Matches every debit with the switch, the other side's proof and core banking, across ATMs, transfers and shops |
| **Diagnosis** | Real failure, temporary hold, or delivered but unconfirmed, with the cause and the evidence |
| **Safe refunds** | Fixed rules and hard evidence only. Small, clear failures are refunded once, automatically. Everything else needs a person |
| **Two-person rule** | Whoever supplies the proof cannot approve the refund |
| **Case management** | One owner and deadline per case, a fair priority score, taking a case, notes, claims to other banks and escalation |
| **Customers** | Told first by SMS, WhatsApp or voice, in English or draft Twi. They can also report a problem in their own words |
| **Customers who cannot read** | GCB rings them and TraceBack speaks, in Twi or English. They answer, press 1 and listen: 8 plays it again, 0 calls a person. Every menu choice is read aloud too |
| **Dashboard** | Problems found, time to return money, failure hotspots, monthly report and savings calculator |
| **Everyone's own work** | Agent, officer and supervisor each see only what is with them, and pass it on when done. A manager sees all three and what is late, but cannot approve money |
| **Audit log** | Every step is chained to the one before, and the database refuses edits |

**AI never moves money.** It reads unfamiliar wording and suggests. [Rules and people decide](docs/safety.md).

### Results on 3,000 synthetic payments

| Measure | Result | Target |
|---|---|---|
| Problems found, weakest channel | 96.4% | 90% |
| Correct case type, weakest channel | 96.0% | 85% |
| Customers told within an hour | 100% | 100% |
| Wrong or double automatic refunds | 0 | 0 |

These are not real bank results. [Full results](docs/results.json).

**Try to break it:** open the live demo and choose **Try to break it**. Set up a payment, choose the proof and who approves, and the real engine decides. An automatic test runs all 1,080 combinations and checks that money moves only when the rules allow it.

**See it in five minutes:** follow [one complete recovery, start to finish](docs/demo-journey.md).

## Questions reviewers ask

| Question | Short answer | Detail |
|---|---|---|
| How many failures could GCB have? | Not published. If 1 in 1,000 ATM transactions fail, about 9,000 a year | [Our estimate and its limits](docs/ghana-rules.md#an-estimate-for-gcbs-atms) |
| What stops the AI from going wrong? | Nine guardrails, with the automatic tests that check them | [Prompt guardrails](docs/safety.md#gemini-prompt-guardrails-one-by-one) |
| How good must Twi speech be? | 90% understood, and yes mixed up with no at most 0.5% of the time. Amounts and dates have not passed, so they stay on the keypad | [Speech gate](docs/safety.md#speech-recognition-gate) |
| What does it take to connect and look after? | About 100 days to connect and 120 days a year, by our estimate | [From prototype to GCB](docs/rollout.md) |
| Who else does the team need? | A payment-switch engineer, a telephony mentor and a GCB contact | [People](docs/rollout.md#people) |

## Run it

Needs Python 3.12 or newer.

```bash
git clone https://github.com/hwbutias/Traceback-.git && cd Traceback-
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn tbengine.app:app
```

Open http://localhost:8000, or use the live demo. On **Overview**, play any of the twelve stories, then move the clock forward to see what happens next.

To see or decide cases, staff must sign in. Set the passwords before you start the server. All settings are optional and listed in [`.env.example`](.env.example).

| Option | Setting |
|---|---|
| Staff sign-in | `STAFF_OFFICER_PASSWORD`, `STAFF_SUPERVISOR_PASSWORD`, `STAFF_AGENT_PASSWORD`, `STAFF_MANAGER_PASSWORD`, each 12 characters or more. An account without one is switched off. |
| PostgreSQL instead of in-memory SQLite | `DATABASE_URL=postgresql+psycopg://user@host/db`. **Use an empty database: TraceBack's tables are dropped at every start.** |
| Different limits and deadlines | `BANK_RULES=rules.json`, with any field from `tbengine/config.py` |
| Gemini reads unfamiliar log wording and customers' own words, and shortens case briefs | `GEMINI_API_KEY` and `GEMINI_MODEL`. List two models with a comma, and the second is used when the first is busy. Without them, local models and rules take over. Never commit the key. |

## Test and measure

```bash
pytest                                  # add TEST_PG_URL=... to run the engine tests on PostgreSQL too
python -m tbengine.evaluate --save      # rewrites docs/results.json, shown on the Results page
python -m tbengine.check_gemini         # live Gemini check, about a minute
python -m tbengine.check_words          # customers' own words; add --gemini for the live model
```

GitHub runs all the tests on every push, with a real PostgreSQL, and checks that the published results can be reproduced.

## Security

- **Passwords** come from the server's settings, never the code, and are kept in memory only as slow, salted hashes (scrypt). Eight wrong tries in five minutes blocks that visitor.
- **Sessions** use a random token in an `HttpOnly`, `SameSite=Strict` cookie, `Secure` over HTTPS. They end after 8 hours or at sign-out.
- **Cases, the audit log and the report** need a staff sign-in. Visitors see only the demo controls, invented customers' phones and headline figures.
- **Roles** are checked on the server for every decision. Nothing the browser sends can change them.
- **Other websites** cannot act for signed-in staff, show TraceBack inside their page, or run scripts in it.
- **HTTPS** is forced on the live site.
- **No secrets or real customer data** are in this repository.

## Hosting

[`render.yaml`](render.yaml) describes the web service, so Render can rebuild it from this repository. It asks for the passwords and never stores them here.

## How it works

| Part | File | What it does |
|---|---|---|
| Matching, diagnosis, routing, money checks | `engine.py` | Rules only. Decides everything about money. |
| Limits, deadlines, owners | `config.py` | Bank of Ghana refund limits, plus placeholders for GCB to replace |
| Known message formats | `codes.py` | Maps them to standard reason codes |
| AI | `ai.py` | Reads unfamiliar wording; suggests a case type when no proof exists |
| Hotspots | `hotspots.py` | Finds ATMs, partners, shops and hours failing more than normal |
| Customer assistant | `assistant.py`, `messages.py` | WhatsApp, app, USSD and phone, English and draft Twi |
| Customers' own words | `listen.py` | Links a sentence in English, Pidgin or Twi to one of the customer's payments, for them to confirm |
| Case brief | `brief.py` | What happened, what proves it, what to do and what to say, each with its source |
| Speaking Twi | `speak.py`, `web/twi/` | Reads messages and menus aloud from short recorded clips. Amounts and times are said in Twi words. |
| Spoken Twi commands | `voice.py` | Our own small recogniser. The customer confirms before anything happens. |
| Records | `store.py` | Tamper-evident audit log; one refund per debit, enforced by the database |
| Synthetic world | `generator.py`, `simulator.py` | Customers, payments, planted failures, simulated staff and partners |
| Staff sign-in | `auth.py` | Sets who may decide a case |
| Try to break it | `lab.py` | Runs a visitor's payment through the real engine in a private copy |
| Dashboard | `app.py`, `web/` | FastAPI and React, with no build step |

See [the audit report](docs/audit-report.md), [the requirements](docs/PRD.md), [a five-minute demo journey](docs/demo-journey.md), [what we promised and what works](docs/proposal-check.md), [where our rules come from](docs/ghana-rules.md), [failure types and ownership](docs/failure-types.md), [the rollout plan](docs/rollout.md) and [safety and AI guardrails](docs/safety.md).

## Known limits

- Staff sign-in uses three shared role accounts. A real bank needs one account per person and its own single sign-on. Visitors can play the stories, move the clock, reset the demo and open the invented customers' phones without signing in, so do not put real data here.
- Open cases live in memory and the demo world is rebuilt at start-up, so a restart loses them.
- The two-person rule compares sign-in accounts. Work is assigned to a role, not to a named person, because each role has one shared account. With shared accounts it cannot tell two people using the same one apart. If the supervisor supplies the proof for a refund above GHS 2,000, a second supervisor is needed, and the demo has only one.
- "Problems found" on Overview is measured against answers planted in the synthetic data. A real bank has no such answers.
- The Twi has not been checked by native speakers, and neither has the Twi voice. A computer made it, so some words may sound wrong. It cannot say 50, 90 or 4 o'clock clearly, so it leaves out an amount or time that needs one; the screen still shows it. Each clip in `web/twi/` can be replaced with a real person's recording. [How we made it](speech/README.md#the-twi-voice).
- WhatsApp, SMS, USSD and calls are simulated. Twi speech covers only a few commands (yes, no, help, how much is left), and has [not been tested on real calls](speech/README.md).
- Gemini has had one small live check: `gemini-3.5-flash-lite` read 8 of 10 difficult phrases correctly, against 4 of 10 for the local model. We wrote the phrases, so real logs may differ. A free key allows few calls a minute; when calls fail, the local model takes over for a minute.
- On 24 sentences we wrote in English, Pidgin and Twi, Gemini found the right meaning in 21 of the 22 calls that went through. Our word rules got 17 of 24 at first, and 21 after we improved them on those same sentences, so real customers will be harder.
- English speech uses the browser's own service, which may send audio to its maker. It is for the demo, not for real customers.
- Refund deadlines for ATMs and cards follow published Bank of Ghana rules. Message formats, failure rates, refund amount limits and the manual-process baseline are our assumptions.

The code is licensed under Apache 2.0. The computer-made Twi voice clips in `tbengine/web/twi` are [CC BY-SA 4.0](tbengine/web/twi/LICENSE.md). `tbengine/web/vendor` contains React and ReactDOM (MIT) and htm (Apache 2.0).
