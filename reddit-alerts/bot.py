#!/usr/bin/env python3
"""Subastis Reddit job alerts: new Reddit posts from people who NEED something built
(bots, automations, scrapers, websites, AI) -> private Telegram message + reply draft.

Source 1 (free): Reddit RSS of all subreddits in one request, every POLL_SECONDS.
Source 2 (fallback, paid, Apify automation-lab/reddit-scraper): used only while Reddit
blocks the server (403/429), at most every APIFY_EVERY seconds.

Env (from /opt/reddit-alerts/env): TG_TOKEN, TG_CHAT, ANTHROPIC_API_KEY, APIFY_TOKEN
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

DIR = Path(__file__).parent
STATE = DIR / "seen.json"
CONF = json.loads((DIR / "config.json").read_text(encoding="utf-8"))
SUBS = CONF["subreddits"]
POLL = int(CONF.get("poll_seconds", 120))
APIFY_EVERY = int(CONF.get("apify_every_seconds", 3600))
ACTIVE_FROM = int(CONF.get("active_from_hour", 8))  # Apify only from this hour (Europe/Madrid) to midnight
FREEBIE_SUBS = {s.lower() for s in CONF.get("freebie_subreddits", [])}
MODEL = CONF.get("model", "claude-haiku-5-5")
UA = "Mozilla/5.0 (X11; Linux x86_64) subastis-alerts/1.0"

TG_TOKEN = os.environ.get("TG_TOKEN", "").strip()
TG_CHAT = os.environ.get("TG_CHAT", "").strip()
AKEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
APIFY = os.environ.get("APIFY_TOKEN", "").strip()

OFFER = re.compile(r"\[\s*(for\s*hire|offer|offering)\s*\]|^for hire\b", re.I)
HIRING = re.compile(r"\[\s*(hiring|task|request|paid|job)\s*\]|\bhiring\b|\blooking for (a|an|someone|somebody|freelancer|developer|dev)\b|\bneed (a|an|someone|somebody|help)\b|\bwill pay\b|\bpaying\b|\bcan (someone|anyone) (build|make|create|help)\b|\bwho can (build|make|create)\b|\b(budget|bounty)\b|\b(someone|anyone|somebody) to (fix|solve|set ?up|build|automate|handle|sort out)\b|\b(help|need) (me )?(to )?(fix|solve|set ?up|automate)\b|\bcan (someone|anyone) (fix|solve|set ?up|automate)\b|\b(looking for|need) (a )?(tool|software|saas|app|service|solution) (to|that|for)\b", re.I)
TECH = re.compile(r"\bbots?\b|automat|scrap|crawler|\bscript|python|javascript|node\.?js|telegram|discord|\bai\b|\bgpt\b|\bllm\b|chatbot|claude|openai|website|web ?site|web ?app|landing page|shopify|wordpress|webflow|\bapi\b|excel|google sheets?|spreadsheet|zapier|\bn8n\b|make\.com|integration|data entry|extension|\bapp\b|\bsaas\b|dashboard|video edit|thumbnail|content", re.I)
JOB_SUBS = {s.lower() for s in CONF.get("job_subreddits", [])}
# subs where people post "somebody make this" tool ideas: every tech/business post is a candidate
REQUEST_SUBS = {s.lower() for s in CONF.get("request_subreddits", [])}
# people asking for recommendations: "anyone got recommendations for ..." and close variants
REC = re.compile(r"\bany(one|body|1)\s+(got|have|has)\s+(any\s+)?(recommendations?|recs?|suggestions?)\b|\bany\s+(recommendations?|recs?|suggestions?)\s+(for|on)\b|\bcan\s+(any(one|body)|someone|somebody)\s+recommend\b|\blooking\s+for\s+(a\s+)?(recommendations?|recs?|suggestions?)\b|\bwhat\s+(software|tool|app|platform|system|crm|service)s?\s+(do|does|are|would)\s+(you|people|y'?all)\b|\b(recommend|suggest)\s+(a|an|any)\s+(good\s+)?(software|tool|app|platform|crm|system|service|website|developer|agency)\b", re.I)
BIZTECH = re.compile(r"software|\btool|\bapp\b|\bapps\b|platform|\bcrm\b|booking|scheduling|schedul|invoic|quot(e|ing)|estimat|\bleads?\b|marketing|\bseo\b|social media|\bads?\b|google business|email|newsletter|\bpos\b|inventory|payroll|reviews?|website|automat|\bbot\b|\bai\b|chatbot|spreadsheet|reminder|customer|follow.?up", re.I)
FREE_SKIP = re.compile(r"expired|\bdead\b|no longer|ended|sold out|out of stock|\bus only\b|\busa only\b|us residents only|canada only|\bpaid\b", re.I)
FREE_PHYS = re.compile(r"sample|sticker|ship|mail|deliver|postage|kit|box|pack|patch|pin\b|poster|swag|magnet|keychain|t-?shirt|shirt|hat\b|socks|cards?|book|catalog|seed|coupon|trial size|physical|tote|bag|cup|mug", re.I)


def log(*a):
    print(time.strftime("%F %T"), *a, flush=True)


def http(url, data=None, headers=None, timeout=40):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def load_seen():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def save_seen(seen):
    if len(seen) > 5000:  # keep the newest
        seen = dict(sorted(seen.items(), key=lambda kv: kv[1])[-4000:])
    STATE.write_text(json.dumps(seen))
    return seen


def strip_html(s):
    s = re.sub(r"<!--.*?-->", " ", s or "", flags=re.S)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"submitted by\s+/u/\S+.*$", "", s, flags=re.S)
    return re.sub(r"\s+", " ", s).strip()


def fetch_rss():
    url = "https://www.reddit.com/r/%s/new/.rss?limit=100" % "+".join(SUBS)
    try:
        code, body = http(url, headers={"Accept": "application/atom+xml"})
    except urllib.error.HTTPError as e:
        body = e.read()
        if b"<feed" not in body[:500]:  # Reddit sometimes answers 404 with a valid feed
            raise
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(body)
    posts = []
    for e in root.findall("a:entry", ns):
        pid = (e.findtext("a:id", "", ns) or "").replace("t3_", "")
        link = e.find("a:link", ns)
        cat = e.find("a:category", ns)
        posts.append({
            "id": pid,
            "title": e.findtext("a:title", "", ns).strip(),
            "url": link.get("href") if link is not None else "",
            "sub": cat.get("term") if cat is not None else "",
            "text": strip_html(e.findtext("a:content", "", ns)),
            "created": e.findtext("a:published", "", ns) or e.findtext("a:updated", "", ns),
        })
    return posts


def fetch_apify(minutes):
    inp = {
        "urls": ["https://www.reddit.com/r/%s/" % s for s in SUBS],
        "sort": "new", "postedAfter": "%d minutes" % minutes,
        "maxPostsPerSource": int(CONF.get("apify_max_per_sub", 40)), "includeComments": False, "includeNsfw": False,
    }
    url = ("https://api.apify.com/v2/acts/automation-lab~reddit-scraper/run-sync-get-dataset-items?token=%s&timeout=120"
           % urllib.parse.quote(APIFY))
    code, body = http(url, data=json.dumps(inp).encode(), headers={"Content-Type": "application/json"}, timeout=180)
    out = []
    for it in json.loads(body):
        if it.get("type", "post") != "post":
            continue
        out.append({"id": it.get("id", ""), "title": it.get("title", ""), "url": it.get("permalink") or it.get("url", ""),
                    "sub": it.get("subreddit", ""), "text": it.get("selfText") or "", "created": it.get("createdAt", ""),
                    "flair": it.get("linkFlairText") or ""})
    return out


def kind_of(p):
    """'freebie', 'rec' (asks for recommendations), 'job' or None (skip)."""
    t = p["title"]
    blob = t + " " + p.get("flair", "") + " " + p["text"][:1500]
    if p["sub"].lower() in FREEBIE_SUBS:
        if FREE_SKIP.search(t + " " + p.get("flair", "")):
            return None
        return "freebie"
    if OFFER.search(t) or re.search(r"for\s*hire", p.get("flair", ""), re.I):
        return None
    if REC.search(blob) and (TECH.search(blob) or BIZTECH.search(blob)):
        return "rec"
    if p["sub"].lower() in REQUEST_SUBS and (TECH.search(blob) or BIZTECH.search(blob)):
        return "rec"
    return "job" if prefilter(p) else None


def prefilter(p):
    t = p["title"]
    blob = t + " " + p.get("flair", "") + " " + p["text"][:1500]
    if OFFER.search(t) or re.search(r"for\s*hire", p.get("flair", ""), re.I):
        return False
    if p["sub"].lower() in JOB_SUBS:
        return bool(HIRING.search(t) or re.search(r"hiring|task|request", p.get("flair", ""), re.I)) and bool(TECH.search(blob))
    return bool(HIRING.search(blob)) and bool(TECH.search(blob) or BIZTECH.search(blob))


def claude(prompt, max_tokens=600):
    body = json.dumps({"model": MODEL, "max_tokens": max_tokens,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    code, out = http("https://api.anthropic.com/v1/messages", data=body, timeout=60, headers={
        "x-api-key": AKEY, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    return "".join(b.get("text", "") for b in json.loads(out).get("content", []))


def judge_freebie(p):
    """Returns (fit, reason). Fit = a free physical item mailed at no cost, plausibly available in Spain/EU or worldwide."""
    if not AKEY:
        return True, ""
    prompt = f"""A person living in Spain (EU) collects freebies: free physical items mailed for free (samples, stickers, swag)
and free digital items (games, apps, ebooks, courses, software licences, credits) to use, resell or share with his audience.
Post in r/{p['sub']}:
TITLE: {p['title']}
FLAIR: {p.get('flair', '')}
TEXT: {p['text'][:1500]}

fit = true if it is genuinely FREE right now (100% off, no purchase, no credit card, no app-install spam, no survey farm,
not expired) AND either a physical item someone in Spain/EU can plausibly claim (worldwide, EU, Spain, not US/Canada only)
or a digital item claimable from anywhere, or (in referral subreddits) a sign-up/referral bonus that pays free money or
credits to someone in Spain/EU without having to buy anything (a free account or a small refundable deposit is ok).
Answer ONLY with JSON: {{"fit": true|false, "reason": "<max 12 words, Italian: what it is, digital or physical, where it ships>"}}"""
    try:
        d = json.loads(re.search(r"\{.*\}", claude(prompt, 200), re.S).group(0))
        return bool(d.get("fit")), d.get("reason", "")
    except Exception as e:
        log("claude error", e)
        return False, ""


def judge_and_draft(p, kind="job"):
    """Returns (fit: bool, reason, budget, draft)."""
    if not AKEY:
        return True, "", "", ""
    if kind == "rec":
        prompt = f"""You screen Reddit posts for a solo freelancer who builds, with Python and AI tools: bots, automations and
integrations (APIs, Google Sheets, CRM/booking/invoicing glue, Zapier/n8n style), web scrapers, simple websites and landing
pages, AI chatbots, review/lead/follow-up automations. This post ASKS FOR RECOMMENDATIONS.

Post in r/{p['sub']}:
TITLE: {p['title']}
TEXT: {p['text'][:2500]}

fit = true only if what they want could realistically be solved by a custom bot, automation, AI assistant, scraper or simple
website he could build, or an existing SaaS/tool he could set up for them (not: physical products, lawyers, accountants, hardware, staff, insurance, unrelated advice).
Answer ONLY with JSON: {{"fit": true|false, "reason": "<max 12 words, Italian>", "budget": "",
"draft": "<if fit: a reply in English, 60-110 words: first genuinely help (name 1-2 well-known existing options if relevant,
honestly), then say that if those don't fit he can build a simple custom version for their exact workflow, how (tools, steps),
realistic time, ask 1 smart question. No fake portfolio, no invented clients, no prices. Plain text, no signature. If not fit: empty>"}}"""
    else:
        prompt = f"""You screen Reddit posts for a solo freelancer. He works remotely and builds, with Python and AI tools:
Telegram/Discord/X/Threads bots, automations and integrations (APIs, Google Sheets, Zapier/n8n style), web scrapers,
simple websites and landing pages, AI chatbots, content automation (images/video pipelines). He cannot take
full-time/W-2/on-site jobs, jobs needing US work authorisation, senior enterprise roles, or anything illegal, spammy
(fake reviews, account farming, bypassing bans), adult, or academic cheating.

Post in r/{p['sub']}:
TITLE: {p['title']}
TEXT: {p['text'][:2500]}

Answer ONLY with JSON: {{"fit": true|false, "reason": "<max 12 words, Italian>", "budget": "<budget if stated, else empty>",
"draft": "<if fit: a reply in English, 60-110 words, friendly and specific to their need: restate the problem in one line,
say concretely how he would build it (tools, steps), give a realistic delivery time, ask 1 smart question, offer to start
today. No fake portfolio, no fake reviews, no invented past clients, no prices unless they gave a budget. Plain text, no
signature. If not fit: empty>"}}"""
    try:
        txt = claude(prompt)
        m = re.search(r"\{.*\}", txt, re.S)
        d = json.loads(m.group(0))
        return bool(d.get("fit")), d.get("reason", ""), d.get("budget", ""), d.get("draft", "")
    except Exception as e:
        log("claude error", e)
        return True, "(valutazione AI non riuscita)", "", ""


def tg(method, **params):
    data = urllib.parse.urlencode(params).encode()
    try:
        code, body = http(f"https://api.telegram.org/bot{TG_TOKEN}/{method}", data=data)
        return json.loads(body)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:200]
        log(f"Telegram {method} errore {e.code}: {detail}")
        raise


def esc(s):
    return html.escape(s or "", quote=False)


def links(p):
    """Full post links: old.reddit opens the post directly in any browser (no 'open the app' wall)."""
    pid = (p.get("id") or "").replace("t3_", "")
    sub = p.get("sub") or "all"
    if pid:
        return f"https://old.reddit.com/r/{sub}/comments/{pid}/", f"https://www.reddit.com/r/{sub}/comments/{pid}/"
    u = p.get("url") or ""
    if u.startswith("/"):
        u = "https://www.reddit.com" + u
    return u.replace("://www.reddit.com", "://old.reddit.com"), u


def link_lines(p):
    old, www = links(p)
    return [f'📱 <a href="{esc(www)}">Apri nell\'app Reddit</a>  ·  🌐 <a href="{esc(old)}">nel browser</a>']


def notify(p, reason, budget, draft):
    preview = p["text"][:350] + ("…" if len(p["text"]) > 350 else "")
    lines = [f"🔔 <b>r/{esc(p['sub'])}</b>" + (f"  💰 {esc(budget)}" if budget else ""),
             f"<b>{esc(p['title'])}</b>"]
    if preview:
        lines.append(esc(preview))
    if reason:
        lines.append(f"🧭 <i>{esc(reason)}</i>")
    lines += link_lines(p)
    if draft:
        lines.append("\n✍️ Bozza (tocca per copiare):\n<code>" + esc(draft) + "</code>")
    msg = "\n".join(lines)[:4000]
    tg("sendMessage", chat_id=TG_CHAT, text=msg, parse_mode="HTML", disable_web_page_preview="true")


def notify_freebie(p, reason):
    preview = p["text"][:300] + ("…" if len(p["text"]) > 300 else "")
    lines = [f"🎁 <b>r/{esc(p['sub'])}</b>  roba gratis", f"<b>{esc(p['title'])}</b>"]
    if preview:
        lines.append(esc(preview))
    if reason:
        lines.append(f"🧭 <i>{esc(reason)}</i>")
    lines += link_lines(p)
    tg("sendMessage", chat_id=TG_CHAT, text="\n".join(lines)[:4000], parse_mode="HTML", disable_web_page_preview="true")


def process(posts, seen, first_run):
    new = 0
    for p in posts:
        if not p["id"] or p["id"] in seen:
            continue
        seen[p["id"]] = int(time.time())
        if first_run:  # don't flood with old posts at the very first start
            continue
        kind = kind_of(p)
        if not kind:
            continue
        if kind == "freebie":
            fit, reason = judge_freebie(p)
            if not fit:
                log("skip freebie:", p["title"][:80], "|", reason)
                continue
            try:
                notify_freebie(p, reason)
                new += 1
                log("SENT freebie:", p["title"][:90])
            except Exception as e:
                log("telegram error", e)
            continue
        fit, reason, budget, draft = judge_and_draft(p, kind)
        if not fit:
            log("skip (AI):", kind, p["sub"], p["title"][:80], "|", reason)
            continue
        if kind == "rec":
            reason = "💡 chiede consigli: " + reason
        try:
            notify(p, reason, budget, draft)
            new += 1
            log("SENT:", p["sub"], p["title"][:90])
        except Exception as e:
            log("telegram error", e)
    return new


def main():
    if not TG_TOKEN or not TG_CHAT:
        sys.exit("TG_TOKEN / TG_CHAT mancanti")
    seen = load_seen()
    first_run = True  # at every start: only mark what is already there, notify from the next round
    blocked_since = 0
    last_apify = 0
    try:
        tg("sendMessage", chat_id=TG_CHAT, text="✅ Subastis Reddit alerts attivo: %d subreddit, controllo ogni %d s (Apify ogni %d min dalle %d)." % (len(SUBS), POLL, APIFY_EVERY // 60, ACTIVE_FROM))
    except Exception:
        log("Messaggio di avvio non inviato: apri il bot su Telegram e premi Avvia (/start), poi riavvia il servizio.")
    while True:
        posts, source = None, "rss"
        try:
            posts = fetch_rss() or None  # an empty feed means Reddit is blocking us
            if posts is None:
                raise ValueError("feed vuoto")
            if blocked_since:
                log("RSS di nuovo ok")
                blocked_since = 0
        except urllib.error.HTTPError as e:
            log("RSS bloccato:", e.code)
            blocked_since = blocked_since or time.time()
        except Exception as e:
            log("RSS errore:", e)
            blocked_since = blocked_since or time.time()
        hour = __import__("datetime").datetime.now(__import__("zoneinfo").ZoneInfo("Europe/Madrid")).hour
        if posts is None and APIFY and hour >= ACTIVE_FROM and time.time() - last_apify >= APIFY_EVERY:
            try:
                mins = max(15, int((time.time() - last_apify) / 60) + 5) if last_apify else 30
                posts, source = fetch_apify(min(mins, 240)), "apify"
                last_apify = time.time()
            except Exception as e:
                log("Apify errore:", e)
        if posts is not None:
            n = process(posts, seen, first_run)
            first_run = False
            seen = save_seen(seen)
            log(f"{source}: {len(posts)} post letti, {n} notifiche")
        time.sleep(POLL)


if __name__ == "__main__":
    main()
