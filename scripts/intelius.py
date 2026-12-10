#!/usr/bin/env python3
"""Intelius private web API client (reverse-engineered from app.intelius.com HAR, 2026-11-16).

  intelius.py search --first john --last doe [--state TX] [--city Spring] [--age 59] [--middle R]
  intelius.py report <tcg_id>          # full report JSON; creates the record on first use
  intelius.py phone 9035551234 | email a@b.com | records | me

Session: ~/.config/intelius/cookies.json (device-id + accessToken 20min + refreshToken 30d).
When the refresh token dies, set INTELIUS_EMAIL / INTELIUS_PASSWORD and it logs in again.
"""
import argparse, base64, json, os, sys, time, urllib.error, urllib.parse, urllib.request, uuid

BASE = "https://api.intelius.com/v1"
JAR = os.path.expanduser("~/.config/intelius/cookies.json")
HEADERS = {  # App-Id + Api-Key are static, baked into the public JS bundle; without them -> 401
    "App-Id": "intelius-web",
    "Api-Key": "KMyvOP3HPen9GqoWGSQJ1HcZz4vuh01mVLpyqVRIDgE",
    "Origin": "https://app.intelius.com",
    "Referer": "https://app.intelius.com/",
    "Accept": "*/*",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36",
}


def _load():
    try:
        return json.load(open(JAR))
    except FileNotFoundError:
        return {"device-id": str(uuid.uuid4())}


def _save(c):
    os.makedirs(os.path.dirname(JAR), exist_ok=True)
    fd = os.open(JAR, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.write(fd, json.dumps(c).encode())
    os.close(fd)


def _raw(method, path, body=None):
    c = _load()
    # device-id must accompany accessToken (token is device-bound; token alone -> 403)
    cookie = "; ".join(f"{k}={v}" for k, v in c.items())
    req = urllib.request.Request(BASE + path, method=method, headers={**HEADERS, "Cookie": cookie})
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as e:
        resp = e
    for sc in resp.headers.get_all("Set-Cookie") or []:
        k, v = sc.split(";")[0].split("=", 1)
        if k in ("accessToken", "refreshToken", "device-id"):
            c[k] = v
    _save(c)
    raw = resp.read()
    return resp.status if hasattr(resp, "status") else resp.code, resp.headers, raw


def login():
    email, pw = os.environ.get("INTELIUS_EMAIL"), os.environ.get("INTELIUS_PASSWORD")
    if not (email and pw):
        sys.exit("session expired: set INTELIUS_EMAIL and INTELIUS_PASSWORD to re-login")
    # googleFraudDefense is a reCAPTCHA Enterprise token in the browser; the HAR login sent {} and got 200
    s, _, b = _raw("POST", "/authenticate", {"email": email, "password": pw, "googleFraudDefense": {}})
    if s != 200:
        sys.exit(f"login failed: HTTP {s} {b[:200]!r}")  # 423 locked, 429 rate limit: do not loop on this


def _access_expired():
    tok = _load().get("accessToken")
    if not tok:
        return True
    try:
        p = tok.split(".")[1]
        exp = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)))["exp"]
        return exp - time.time() < 60
    except Exception:
        return True


def _reauth():
    # /people returns 200 (a masked teaser) even with a dead token, so a 401 never
    # fires -> refresh proactively when the JWT is expired, else we silently get junk.
    if _raw("POST", "/refresh-access-token", {})[0] != 200:
        login()


def api(method, path, body=None):
    if _access_expired():
        _reauth()
    s, h, b = _raw(method, path, body)
    if s == 401:  # token rejected anyway -> same dance as the web app
        _reauth()
        s, h, b = _raw(method, path, body)
    if s == 409 and "Location" in h:  # record already exists
        return {"reportId": h["Location"].rsplit("/", 1)[-1]}
    if s >= 400:
        sys.exit(f"{method} {path} -> HTTP {s} {b[:300]!r}")
    return json.loads(b) if b else None


def search(first, last, state="ALL", city=None, age=None, middle=None):
    q = {"firstName": first, "lastName": last, "state": state}
    q.update({k: v for k, v in (("city", city), ("age", age), ("middleInitial", middle)) if v})
    return api("GET", "/people?" + urllib.parse.urlencode(q))


def _nonnull(d):
    return {k: v for k, v in d.items() if v not in (None, "")}


def report(tcg_id):
    s, _, b = _raw("GET", f"/me/records/{tcg_id}")
    if s == 401 or s == 404:
        p = api("GET", f"/people/{tcg_id}?fields=names,locations,dobs,dods,tcg_id,searchPointer")
        n = p["names"][0]
        # the create endpoint rejects null fields ("Invalid new record parameters") -> omit them.
        data = {"pointer": p["searchPointer"], "tcg_id": p["tcg_id"],
                "name": _nonnull({k: n.get(k) for k in ("first", "middle", "last", "suffix")})}
        if p.get("locations"):
            data["location"] = {"address": _nonnull(p["locations"][0]["address"])}
        if p.get("dobs") and p["dobs"][0].get("date"):  # a {date_range:...} dob also -> 400
            data["dobs"] = p["dobs"][0]
        tcg_id = api("POST", "/me/records", {"data": data, "type": "person"})["reportId"]
    # the data service is briefly not-ready right after creation (410/500) -> poll.
    for attempt in range(6):
        s, h, b = _raw("GET", f"/me/records/{tcg_id}/report")
        if s < 400:
            return json.loads(b) if b else None
        if s not in (410, 500, 503):
            break
        time.sleep(3)
    sys.exit(f"GET report {tcg_id} -> HTTP {s} {b[:200]!r}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--first", required=True); s.add_argument("--last", required=True)
    s.add_argument("--state", default="ALL"); s.add_argument("--city"); s.add_argument("--age"); s.add_argument("--middle")
    for name in ("report", "phone", "email"):
        sub.add_parser(name).add_argument("arg")
    sub.add_parser("records"); sub.add_parser("me")
    a = ap.parse_args()
    out = {
        "search": lambda: search(a.first, a.last, a.state, a.city, a.age, a.middle),
        "report": lambda: report(a.arg),
        "phone": lambda: api("GET", f"/phones/{a.arg}"),
        "email": lambda: api("GET", "/emails/" + urllib.parse.quote(a.arg)),  # draws down email_report balance
        "records": lambda: api("GET", "/me/records"),
        "me": lambda: api("GET", "/me"),
    }[a.cmd]()
    json.dump(out, sys.stdout, indent=1)
