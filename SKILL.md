---
name: intelius-background
description: Look up a person's background on Intelius — find someone's phone numbers, email addresses, past addresses, relatives, associates, jobs, and property records from a name (optionally city/state/age). Use for "background check", "look up a person", "find contact info / phone / address for <name>", "who is <name>", "run them on Intelius", skip-tracing, or enriching a lead with personal contact data. Read-only; returns JSON.
---

# Intelius Background Lookup

Queries the Intelius private web API (`api.intelius.com/v1`, the same one app.intelius.com uses) via a stdlib Python client. Given a name, returns candidate people (masked teaser) and, for a chosen person, a full unmasked report: phones, emails, addresses, relatives, associates, jobs/businesses, and properties.

## Setup (once)

Requires your own paid Intelius account and Python 3 (no pip installs).

```bash
git clone https://github.com/dhruvkar/intelius-background-skill ~/.claude/skills/intelius-background
mkdir -p ~/.config/intelius
cp ~/.claude/skills/intelius-background/env.example ~/.config/intelius/env
chmod 600 ~/.config/intelius/env        # then edit: your Intelius email + password
. ~/.config/intelius/env && python3 ~/.claude/skills/intelius-background/scripts/intelius.py me   # should print your account
```

If that first login fails with **HTTP 424** (device verification), see "Session, auth, and the proxy".

## Quick start

```bash
cd ~/.claude/skills/intelius-background
. ~/.config/intelius/env                           # loads login creds (+ proxy, if set)

# 1. Search by name -> list of candidates with tcg_id, masked phones, locations
python3 scripts/intelius.py search --first john --last doe
python3 scripts/intelius.py search --first john --last doe --state TX --city Austin --age 59 --middle R

# 2. Full unmasked report for one candidate (use its tcg_id from the search)
python3 scripts/intelius.py report <tcg_id>

# other lookups
python3 scripts/intelius.py phone 5125550123      # reverse phone (draws down phone_report balance)
python3 scripts/intelius.py email a@b.com          # reverse email (draws down email_report balance)
python3 scripts/intelius.py records                # reports already pulled on this account
python3 scripts/intelius.py me                     # account + plan balances
```

Output is JSON on stdout — pipe to `jq`/`python3` to pick fields. A search returns an array;
each item has `tcg_id`, `names`, masked `phones`, `locations`, `dobs` (with `age`). The report is a
large object keyed by section (`phones`, `emails`, `locations`, `related_persons`, `associates`,
`jobs`, `current_properties`, `past_properties`, `vehicles`, `criminalRecords`, …).

## Typical flow (name -> contact info)

1. `search` with first/last (narrow with `--state`/`--age` when you have them — the unfiltered search can return many states).
2. Pick the right `tcg_id` by matching age + city/state from the search results.
3. `report <tcg_id>` for the unmasked phones/emails/addresses.

## Session, auth, and the proxy (IMPORTANT)

State lives outside the skill:
- `~/.config/intelius/env` — `INTELIUS_EMAIL`, `INTELIUS_PASSWORD`, optional `HTTPS_PROXY`. Mode 600.
- `~/.config/intelius/cookies.json` — live session, created automatically: `device-id` (trusted device), `accessToken` (20 min, auto-refreshed), `refreshToken` (~30 days). Mode 600.

How auth self-heals: the client checks the access-token JWT and refreshes proactively when expired
(a `/people` call silently returns a *masked teaser* at HTTP 200 with a dead token — it never 401s —
so lazy refresh-on-401 is not enough). If the refresh token is dead too, it logs in with
`INTELIUS_EMAIL`/`INTELIUS_PASSWORD`.

**HTTP 424 on login = device verification.** Trust rides on the `device-id` cookie, not the IP. Log in
to app.intelius.com in a browser, copy that browser's `device-id` cookie value (DevTools > Application >
Cookies), and write it to `~/.config/intelius/cookies.json` as `{"device-id": "<value>"}` (chmod 600).
Do **not** loop on login: 423 = account locked, 429 = rate limit.

**Datacenter/VPS IPs get a Cloudflare 429 on `/people`** (search is bot-protected; `/me` is not).
From a home/office connection no proxy is needed. On a server, set `HTTPS_PROXY` in the env file to a
US residential proxy — `urllib` honors it automatically.

## Guardrails

- Read-only lookups, but not free: `report` on a new person **creates a billable record** on the
  account (counts against the plan), and `phone`/`email` draw down their balances. Pull a report once
  per person, not repeatedly — re-running `report` on an existing `tcg_id` just re-reads it.
- Don't bulk-hammer search: no documented rate limit. For a list, space calls out.
- This is real PII on real people. Use only for the lookup you were asked to do; don't fan out to
  relatives/associates unless asked.
- Unofficial client for a private API; it can break whenever Intelius changes their web app.

## Files

- `scripts/intelius.py` — the client (stdlib only).
- `env.example` — template for `~/.config/intelius/env`.
