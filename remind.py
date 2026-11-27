"""Evening reminder: tag students who have not posted in the Submit topic today.

How it works
- The bot is an admin, so Telegram gives it every group message (kept for 24 hours).
- Each evening this script reads those messages, remembers every student it has
  ever seen (saved in state.json), and checks who posted in the Submit topic
  since 9:00 AM Myanmar time today.
- Group admins (the teacher) and bots are never tagged.

Environment variables (GitHub Secrets):
  BOT_TOKEN, CHAT_ID, SUBMIT_TOPIC_ID
  REMIND_TOPIC_ID (optional) - where to post the reminder; defaults to SUBMIT_TOPIC_ID
"""
import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
MMT = timezone(timedelta(hours=6, minutes=30))

token = os.environ["BOT_TOKEN"].strip()
chat_id = int(os.environ["CHAT_ID"].strip())
submit_topic = int(os.environ["SUBMIT_TOPIC_ID"].strip())
remind_topic = int((os.environ.get("REMIND_TOPIC_ID") or "").strip() or submit_topic)
api = f"https://api.telegram.org/bot{token}"


def call(method, **params):
    r = requests.post(f"{api}/{method}", data=params, timeout=60)
    j = r.json()
    if not j.get("ok"):
        print(method, "failed:", j)
    return j


state = {"offset": 0, "members": {}, "submitted": {}}
if os.path.exists(STATE):
    state.update(json.load(open(STATE)))

now = datetime.now(MMT)
today = now.strftime("%Y-%m-%d")
since = now.replace(hour=9, minute=0, second=0, microsecond=0).timestamp()

# 1. read new group messages
upd = call("getUpdates", offset=state["offset"], timeout=0,
           allowed_updates=json.dumps(["message"]))
for u in upd.get("result", []):
    state["offset"] = u["update_id"] + 1
    m = u.get("message")
    if not m or m.get("chat", {}).get("id") != chat_id:
        continue
    user = m.get("from") or {}
    if not user or user.get("is_bot"):
        continue
    uid = str(user["id"])
    name = " ".join(filter(None, [user.get("first_name"), user.get("last_name")]))
    state["members"][uid] = {"name": name or "Student", "username": user.get("username")}
    if submit_topic == 1:  # the General topic (shown with "#"): its messages carry no topic id
        in_submit = not m.get("is_topic_message")
    else:
        in_submit = bool(m.get("is_topic_message")) and m.get("message_thread_id") == submit_topic
    if in_submit and m["date"] >= since:
        day = datetime.fromtimestamp(m["date"], MMT).strftime("%Y-%m-%d")
        state["submitted"].setdefault(day, [])
        if uid not in state["submitted"][day]:
            state["submitted"][day].append(uid)

# keep only the last 7 days of submission records
state["submitted"] = {d: v for d, v in state["submitted"].items()
                      if d >= (now - timedelta(days=7)).strftime("%Y-%m-%d")}

# 2. who still has to submit?
admins = {str(a["user"]["id"]) for a in call("getChatAdministrators", chat_id=chat_id).get("result", [])}
done = set(state["submitted"].get(today, []))
missing = []
for uid, info in state["members"].items():
    if uid in admins or uid in done:
        continue
    st = call("getChatMember", chat_id=chat_id, user_id=uid).get("result", {}).get("status")
    if st in ("left", "kicked", None):
        continue
    missing.append((uid, info))

# 3. send the reminder: private message first, tag in the group only if that fails
dm_text = ("⏰ Reminder\n\nYou haven't submitted today's problems yet. "
           "Please send your answers in the Submit topic of the study group today. 💪")
dm_ok, need_tag = [], []
for uid, info in missing:
    r = call("sendMessage", chat_id=uid, text=dm_text)
    (dm_ok if r.get("ok") else need_tag).append((uid, info))
print("Private reminder sent to:", [i["name"] for _, i in dm_ok])

if need_tag:  # these students have not pressed Start on the bot yet
    tags = []
    for uid, info in need_tag:
        if info.get("username"):
            tags.append("@" + info["username"])
        else:
            tags.append(f'<a href="tg://user?id={uid}">{html.escape(info["name"])}</a>')
    text = ("⏰ Reminder\n" + " ".join(tags) +
            "\n\nYou haven't submitted today's problems yet. "
            "Please send your answers in the Submit topic today. 💪")
    params = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if remind_topic != 1:  # General topic: send without a topic id
        params["message_thread_id"] = remind_topic
    call("sendMessage", **params)
    print("Tagged in group:", [i["name"] for _, i in need_tag])

if not missing:
    print("Everyone has submitted (or no students seen yet).")

json.dump(state, open(STATE, "w"), ensure_ascii=False, indent=1)
