# TraceBack

TraceBack finds payments where the customer was debited but nothing arrived. It works out what happened, refunds the clear cases safely, sends the rest to one owner with the evidence, and tells the customer before they ask.

It is a prototype for GCB, built for the ATF AI Challenge. **All data is synthetic and all refunds are simulated.** It is not connected to any bank, GhIPSS or telecom system.

## Run it

Needs Python 3.11 or newer.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn tbengine.app:app
```

Open http://localhost:8000, or try the [live demo](https://traceback-demo.onrender.com). On **Overview**, play any of the twelve stories, then move the clock forward to see what happens next.

| Option | Setting |
|---|---|
| Staff sign-in | `STAFF_OFFICER_PASSWORD`, `STAFF_SUPERVISOR_PASSWORD`, `STAFF_AGENT_PASSWORD`, each 12 characters or more. An account without one is switched off. |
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
| Spoken Twi commands | `voice.py` | Our own small recogniser. The customer confirms before anything happens. |
| Records | `store.py` | Tamper-evident audit log; one refund per debit, enforced by the database |
| Synthetic world | `generator.py`, `simulator.py` | Customers, payments, planted failures, simulated staff and partners |
| Staff sign-in | `auth.py` | Sets who may decide a case |
| Dashboard | `app.py`, `web/` | FastAPI and React, with no build step |

See [the requirements](docs/PRD.md), [a five-minute demo journey](docs/demo-journey.md), [what we promised and what works](docs/proposal-check.md), [where our rules come from](docs/ghana-rules.md), [failure types and ownership](docs/failure-types.md) and [safety and AI guardrails](docs/safety.md).

## Known limits

- Staff sign-in uses three shared role accounts. A real bank needs one account per person and its own single sign-on. Visitors can read everything without signing in, so do not put real data here.
- Open cases live in memory and the demo world is rebuilt at start-up, so a restart loses them.
- The two-person rule compares sign-in accounts. With shared accounts it cannot tell two people using the same one apart. If the supervisor supplies the proof for a refund above GHS 2,000, a second supervisor is needed, and the demo has only one.
- "Problems found" on Overview is measured against answers planted in the synthetic data. A real bank has no such answers.
- The Twi has not been checked by native speakers.
- WhatsApp, SMS, USSD and calls are simulated. Twi speech covers only a few commands (yes, no, help, how much is left), and has [not been tested on real calls](speech/README.md).
- Gemini has had one small live check: `gemini-3.5-flash-lite` read 8 of 10 difficult phrases correctly, against 4 of 10 for the local model. We wrote the phrases, so real logs may differ. A free key allows few calls a minute; when calls fail, the local model takes over for a minute.
- On 24 sentences we wrote in English, Pidgin and Twi, Gemini found the right meaning in 21 of the 22 calls that went through. Our word rules got 17 of 24 at first, and 21 after we improved them on those same sentences, so real customers will be harder.
- English speech uses the browser's own service, which may send audio to its maker. It is for the demo, not for real customers.
- Refund deadlines for ATMs and cards follow published Bank of Ghana rules. Message formats, failure rates, refund amount limits and the manual-process baseline are our assumptions.

Licensed under Apache 2.0. `tbengine/web/vendor` contains React and ReactDOM (MIT) and htm (Apache 2.0).
