# intelius-background-skill

A [Claude Code](https://claude.com/claude-code) skill that looks people up on Intelius: phones, emails, addresses, relatives, associates, jobs and property records, from a name. It is a single stdlib-only Python client for the same private API the Intelius web app uses, plus the instructions Claude needs to drive it.

You need your own paid Intelius account. No credentials ship with this repo.

## Install

```bash
git clone https://github.com/dhruvkar/intelius-background-skill ~/.claude/skills/intelius-background
mkdir -p ~/.config/intelius
cp ~/.claude/skills/intelius-background/env.example ~/.config/intelius/env
chmod 600 ~/.config/intelius/env     # then edit: your Intelius email + password
```

Check it works:

```bash
. ~/.config/intelius/env
python3 ~/.claude/skills/intelius-background/scripts/intelius.py me
```

That should print your account and plan balances. If login fails with HTTP 424, see the device verification note in [SKILL.md](SKILL.md).

## Use

In Claude Code, just ask: "look up John Doe in Austin, TX on Intelius". Or run the client directly:

```bash
python3 scripts/intelius.py search --first john --last doe --state TX
python3 scripts/intelius.py report <tcg_id>      # full report for one search result
python3 scripts/intelius.py phone 5125550123     # reverse phone
python3 scripts/intelius.py email a@b.com        # reverse email
```

Output is JSON on stdout. [SKILL.md](SKILL.md) has the full reference: auth, session files, proxy notes and error codes.

## Things to know

- **Reports cost money.** Pulling a report on a new person creates a billable record on your Intelius plan. Reverse phone and email lookups draw down their own balances.
- **Servers need a proxy.** Datacenter IPs get a Cloudflare 429 on search. From a home or office connection it works as is.
- **Unofficial.** This talks to a private API and can break whenever Intelius changes their web app. Using it is subject to Intelius's terms and to the laws on background data (in the US, the FCRA bars using this kind of data for employment, tenant or credit screening).
- **It returns real personal data about real people.** Look up only who you need to.
