#!/usr/bin/env python3
"""
MIDTN Telegram bot.

Two jobs, deliberately separate:

  OWNER  — control the content pipeline from your phone. Review and approve
           drafts, check status, get alerted when something needs you. This is
           the reason the bot exists: the review gate is the weakest link in
           the automation, and it fails because you are not at a computer on a
           Wednesday.

  PUBLIC — two tools worth sharing. A Nashville short-term-rental zoning gate
           check, and a basis-multiple calculator. Both answer a question
           people actually ask, in seconds, with real county data.

Run alongside orchestrator.py on the same machine. Long-polling, so no public
IP, no webhook, no inbound ports.

Setup:
    pip install requests
    setx TELEGRAM_BOT_TOKEN "..."      # from BotFather — REVOKE and reissue
    setx TELEGRAM_OWNER_ID "..."       # your numeric id; send /start to find it
    python telegram_bot.py
"""

from __future__ import annotations

import html
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
OWNER = os.environ.get("TELEGRAM_OWNER_ID", "").strip()
API = f"https://api.telegram.org/bot{TOKEN}"

DISCLAIMER = (
    "\n\n<i>Cameron Sloan · TN Lic. #355570 · EXIT Realty Bob Lamb &amp; Associates, "
    "Independent Member Broker. Public-record information, not advice. "
    "Verify before relying on it.</i>"
)


# ── telegram plumbing ────────────────────────────────────────────

def api(method: str, **params):
    url = f"{API}/{method}"
    data = urllib.parse.urlencode(
        {k: (json.dumps(v) if isinstance(v, (dict, list)) else v)
         for k, v in params.items() if v is not None}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=70) as r:
            return json.load(r)
    except Exception as exc:
        print(f"  api {method} failed: {exc}")
        return {"ok": False}


def send(chat_id, text, keyboard=None):
    # Telegram hard-caps messages at 4096 characters and rejects the whole
    # message if you exceed it, so split rather than lose the reply.
    for i in range(0, len(text), 3900):
        api("sendMessage", chat_id=chat_id, text=text[i:i + 3900],
            parse_mode="HTML", disable_web_page_preview="true",
            reply_markup=keyboard if i == 0 else None)


def is_owner(uid) -> bool:
    return OWNER and str(uid) == str(OWNER)


# ── owner: pipeline control ──────────────────────────────────────

def run_orchestrator(*args) -> str:
    try:
        r = subprocess.run([sys.executable, str(ROOT / "orchestrator.py"), *args],
                           capture_output=True, text=True, timeout=300)
        return (r.stdout or r.stderr or "no output").strip()
    except subprocess.TimeoutExpired:
        return "timed out after 5 minutes"
    except Exception as exc:
        return f"failed: {exc}"


def load_state() -> dict:
    p = ROOT / "state.json"
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def cmd_review(chat_id):
    st = load_state()
    pend = {d: c for d, c in st.get("columns", {}).items()
            if c.get("status") == "needs_review"}
    if not pend:
        send(chat_id, "Nothing awaiting review.")
        return

    names = {"mf": "Multifamily", "str": "Short-Term Rental", "dev": "Development &amp; Code"}
    for desk, c in pend.items():
        path = Path(c.get("path", ""))
        body = path.read_text(encoding="utf-8")[:3000] if path.exists() else "(file missing)"
        # Strip markdown that Telegram's HTML parser would choke on.
        body = html.escape(body).replace("##", "").replace("**", "")
        send(chat_id,
             f"<b>{names.get(desk, desk)}</b> · {c.get('words', '?')} words\n\n{body}",
             keyboard={"inline_keyboard": [[
                 {"text": "✅ Approve", "callback_data": f"approve:{desk}"},
                 {"text": "⏸ Hold", "callback_data": f"hold:{desk}"}]]})


def cmd_status(chat_id):
    out = run_orchestrator("--status")
    send(chat_id, f"<pre>{html.escape(out[:3500])}</pre>")


# ── public tool: the NOOSTR gate ─────────────────────────────────

def zoning_lookup(address: str) -> str:
    """Answer the question people actually ask: can I short-term rent this."""
    try:
        import datasources as ds
    except ImportError:
        return "Lookup is offline right now."

    addr = address.strip().upper().replace("'", "''")
    if len(addr) < 4:
        return "Give me a bit more of the address."

    try:
        rows = ds.rows("davidson_parcels",
                       where=f"UPPER(PropAddr) LIKE '%{addr}%'",
                       fields="PropAddr,Zoning,LUDesc,TotlAppr,SalePrice,OwnDate,PropCity",
                       limit=5)
    except Exception as exc:
        return f"Lookup failed: {exc}"

    if not rows:
        return (f"No Davidson County parcel matched “{html.escape(address)}”.\n\n"
                "Try just the street number and name — “412 Woodland” rather than "
                "the full postal address. This searches Davidson County only.")

    out = []
    for a in rows[:3]:
        z = (a.get("Zoning") or "").strip()
        ok = ds.noostr_eligible(z)
        paid = a.get("SalePrice") or 0
        appr = a.get("TotlAppr") or 0
        bm = ds.basis_multiple(appr, paid)

        out.append(
            f"<b>{html.escape(a.get('PropAddr') or '—')}</b>\n"
            f"Zoning: <b>{html.escape(z or '—')}</b>\n"
            f"{'✅ In a district where a NEW non-owner-occupied STR permit can be issued.' if ok else '❌ NOT in a NOOSTR-eligible district. No permit is available here at any price.'}\n"
            f"Assessed: ${appr:,.0f}" + (f" · last sale ${paid:,.0f}" if paid else "") +
            (f" · {bm}× assessed-to-paid" if bm else "")
        )

    tail = ("\n\n<b>Remember:</b> a Nashville STR permit is not transferable. "
            "Any ownership change cancels it, including moving the property into your own LLC. "
            "What matters is whether a NEW permit can issue at this address.")
    return "\n\n".join(out) + tail + DISCLAIMER


def basis_calc(args: str) -> str:
    parts = [p for p in args.replace(",", " ").replace("$", " ").split() if p]
    try:
        ask, paid = float(parts[0]), float(parts[1])
    except (ValueError, IndexError):
        return ("Send: <code>/basis 450000 180000</code>\n"
                "(asking price, then what the seller paid — from the deed record)")
    if paid < 1000:
        return "That looks like a nominal transfer, not a sale. The ratio would be meaningless."

    m = ask / paid
    if m < 1.3:
        read = "<b>Little room.</b> Bought recently or near peak. A seller here may want to sell and still be unable to discount — they may not clear the note."
    elif m < 2.5:
        read = "<b>Some room.</b> Normal hold with real appreciation. Motivation is worth testing."
    else:
        read = "<b>Real room.</b> Long hold, large embedded gain. This seller can take a haircut and still book a win."

    return (f"Ask ${ask:,.0f} ÷ paid ${paid:,.0f}\n\n"
            f"Basis multiple: <b>{m:.2f}×</b>\n\n{read}\n\n"
            f"<i>Deed records are public and free. This is the number that tells you "
            f"whether “motivated” means anything.</i>" + DISCLAIMER)


# ── routing ──────────────────────────────────────────────────────

HELP_PUBLIC = (
    "<b>Middle Tennessee Deal Desk</b>\n\n"
    "<b>/zoning</b> <i>address</i> — can this Nashville property be short-term rented? "
    "Checks the parcel against the 29 districts where a non-owner-occupied permit can issue. "
    "Only 8.3% of Davidson County qualifies.\n\n"
    "<b>/basis</b> <i>ask paid</i> — basis multiple, and what it says about seller flexibility.\n\n"
    "<b>/buybox</b> — send me your criteria and I'll flag matches.\n\n"
    "Weekly analysis: the site link in my profile."
)

HELP_OWNER = HELP_PUBLIC + (
    "\n\n<b>Owner commands</b>\n"
    "/review — read and approve drafts\n"
    "/status — pipeline state\n"
    "/publish — publish approved columns\n"
    "/ingest — pull county records now"
)


def handle(msg):
    chat = msg["chat"]["id"]
    uid = msg.get("from", {}).get("id")
    text = (msg.get("text") or "").strip()
    if not text:
        return
    cmd, _, args = text.partition(" ")
    cmd = cmd.lower().split("@")[0]
    owner = is_owner(uid)

    if cmd in ("/start", "/help"):
        send(chat, HELP_OWNER if owner else HELP_PUBLIC)
        if not OWNER:
            send(chat, f"Your Telegram id is <code>{uid}</code> — "
                       f"set TELEGRAM_OWNER_ID to this to unlock owner commands.")

    elif cmd == "/zoning":
        if not args:
            send(chat, "Send an address: <code>/zoning 412 Woodland St</code>")
        else:
            send(chat, "Checking the parcel record…")
            send(chat, zoning_lookup(args))

    elif cmd == "/basis":
        send(chat, basis_calc(args))

    elif cmd == "/buybox":
        send(chat, "Send price band, asset types, counties and target return in one "
                   "message and I'll pick it up personally. Example:\n\n"
                   "<i>$200-600k, duplex or small multifamily, Rutherford + Davidson, "
                   "7%+ going-in, cash + conventional</i>")

    elif owner and cmd == "/review":
        cmd_review(chat)
    elif owner and cmd == "/status":
        cmd_status(chat)
    elif owner and cmd == "/publish":
        send(chat, "Publishing…")
        send(chat, f"<pre>{html.escape(run_orchestrator('--task', 'publish')[:3000])}</pre>")
    elif owner and cmd == "/ingest":
        send(chat, "Ingesting…")
        send(chat, f"<pre>{html.escape(run_orchestrator('--task', 'ingest')[:3000])}</pre>")

    elif cmd.startswith("/"):
        send(chat, "Not a command I know. /help for the list.")

    else:
        # Free text from a stranger is almost always a buy box or a question.
        # Forward it rather than trying to parse it.
        if OWNER and not owner:
            u = msg.get("from", {})
            handle_name = f"@{u.get('username')}" if u.get("username") else u.get("first_name", "someone")
            api("sendMessage", chat_id=OWNER, parse_mode="HTML",
                text=f"<b>Message from {html.escape(str(handle_name))}</b>\n\n{html.escape(text[:1500])}")
            send(chat, "Got it — that's with Cameron directly. He'll come back to you.")


def handle_callback(cb):
    uid = cb.get("from", {}).get("id")
    chat = cb["message"]["chat"]["id"]
    action, _, desk = (cb.get("data") or "").partition(":")

    if not is_owner(uid):
        api("answerCallbackQuery", callback_query_id=cb["id"], text="Not permitted")
        return

    if action == "approve":
        out = run_orchestrator("--approve", desk)
        api("answerCallbackQuery", callback_query_id=cb["id"], text="Approved")
        send(chat, f"<pre>{html.escape(out[:1500])}</pre>\n\nRuns on Friday, or /publish now.")
    else:
        api("answerCallbackQuery", callback_query_id=cb["id"], text="Held")
        send(chat, f"Holding {desk}. It will not publish until approved.")


def main() -> int:
    if not TOKEN:
        print("TELEGRAM_BOT_TOKEN is not set."); return 1

    me = api("getMe")
    if not me.get("ok"):
        print("Token rejected. Revoke and reissue in BotFather."); return 1
    print(f"  running as @{me['result']['username']}")
    print(f"  owner id: {OWNER or 'NOT SET — send /start to the bot to find yours'}")

    offset = None
    while True:
        r = api("getUpdates", offset=offset, timeout=60)
        if not r.get("ok"):
            time.sleep(5)
            continue
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            try:
                if "message" in u:
                    handle(u["message"])
                elif "callback_query" in u:
                    handle_callback(u["callback_query"])
            except Exception as exc:
                # One bad update must never kill the loop.
                print(f"  update {u['update_id']} failed: {exc}")


if __name__ == "__main__":
    sys.exit(main())
