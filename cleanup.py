#!/usr/bin/env python3
"""Delete every post of one X account (to repurpose it for a new niche).

1. Deletes every post and link reply the bot published (ids in accounts/<id>/posted.json).
2. Then reads the account's timeline (posts, replies, reposts) and deletes what is left,
   page by page, so posts made by hand go too.
3. Archives the old posted.json and starts a fresh one, so the bot ramps up again from zero.

Env: X_API_KEY, X_API_SECRET, X_TOKEN_<ID>, X_TOKEN_SECRET_<ID>, ACCOUNT=<id>, DRY_RUN=1 (list only)
"""
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

import oauth1

ACC = os.environ.get("ACCOUNT", "").strip()
DRY = os.environ.get("DRY_RUN") == "1"
ROOT = Path(__file__).parent
STATE = ROOT / "accounts" / ACC / "posted.json"


def creds():
    g = lambda n: re.sub(r"\s", "", os.environ.get(n, ""))
    a = ACC.upper()
    return g("X_API_KEY"), g("X_API_SECRET"), g(f"X_TOKEN_{a}"), g(f"X_TOKEN_SECRET_{a}")


def call(method, url, params=None):
    key, secret, tok, tok_secret = creds()
    for attempt in range(5):
        auth = oauth1.auth_header(method, url, key, secret, tok, tok_secret, params=params or {})
        r = requests.request(method, url, params=params, headers={"Authorization": auth}, timeout=60)
        if r.status_code == 429:
            wait = int(r.headers.get("x-rate-limit-reset", time.time() + 60)) - int(time.time())
            print(f"rate limit, aspetto {max(wait, 15)} s", flush=True)
            time.sleep(min(max(wait, 15), 900))
            continue
        return r
    return r


def delete(tid):
    if DRY:
        print(f"[dry] cancellerei {tid}")
        return True
    r = call("DELETE", f"https://api.x.com/2/tweets/{tid}")
    if r.status_code == 200:
        if not r.json().get("data", {}).get("deleted", False):
            print(f"X dice NON cancellato {tid}: {r.text[:200]}", flush=True)
            return False
        return True
    if r.status_code == 404:
        return True  # already gone
    print(f"errore cancellando {tid}: {r.status_code} {r.text[:200]}", flush=True)
    return False


def main():
    if not ACC or not STATE.exists():
        sys.exit("ACCOUNT mancante o sconosciuto")
    if not all(creds()):
        sys.exit("credenziali X mancanti")
    state = json.loads(STATE.read_text(encoding="utf-8"))
    ids = []
    for p in state.get("posts", []):
        for k in ("reply_id", "thread_id"):
            if p.get(k):
                ids.append(str(p[k]))
    print(f"post del bot da cancellare: {len(ids)}", flush=True)
    ok = sum(delete(i) for i in ids)
    print(f"cancellati dal registro: {ok}/{len(ids)}", flush=True)

    # timeline sweep: anything left (posts made by hand, reposts)
    me = call("GET", "https://api.x.com/2/users/me")
    swept = 0
    if me.status_code == 200:
        uid = me.json()["data"]["id"]
        print(f"account collegato: @{me.json()['data'].get('username')} (id {uid})", flush=True)
        if DRY:
            import glob
            for a in sorted(glob.glob(str(STATE.parent / "posted_archive_*.json")))[-1:]:
                old = json.loads(Path(a).read_text(encoding="utf-8")).get("posts", [])[:5]
                for p in old:
                    tid = str(p.get("thread_id") or "")
                    if tid:
                        c = call("GET", f"https://api.x.com/2/tweets/{tid}", {"tweet.fields": "author_id"})
                        print(f"controllo {tid}: {c.status_code} {c.text[:160]}", flush=True)
        token = None
        for _ in range(10):
            params = {"max_results": 100}
            if token:
                params["pagination_token"] = token
            r = call("GET", f"https://api.x.com/2/users/{uid}/tweets", params)
            if r.status_code != 200:
                print(f"lettura timeline non riuscita: {r.status_code} {r.text[:200]}", flush=True)
                break
            data = r.json()
            for t in data.get("data", []):
                if t["id"] not in ids and delete(t["id"]):
                    swept += 1
            token = data.get("meta", {}).get("next_token")
            if not token:
                break
    else:
        print(f"users/me non riuscito: {me.status_code} {me.text[:200]}", flush=True)
    print(f"altri post trovati e cancellati dalla timeline: {swept}", flush=True)

    if not DRY:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
        (STATE.parent / f"posted_archive_{stamp}.json").write_text(STATE.read_text(encoding="utf-8"), encoding="utf-8")
        STATE.write_text(json.dumps({"counter": 0, "posts": []}, indent=2) + "\n", encoding="utf-8")
        print("registro azzerato: il bot ripartirà con la rampa dal giorno 1", flush=True)


if __name__ == "__main__":
    main()
