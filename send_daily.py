"""Send the next few textbook questions to a Telegram group, then remember where we stopped.

Needs two environment variables (set as GitHub Secrets):
  BOT_TOKEN  - from @BotFather
  CHAT_ID    - the group's chat id (a negative number like -1001234567890)
  TOPIC_ID   - (optional) the topic's id, so messages go into that topic
"""
import json
import os
import sys
import zipfile

import requests

PER_DAY = int(os.environ.get("PER_DAY", "3"))
HERE = os.path.dirname(os.path.abspath(__file__))
ZIP = zipfile.ZipFile(os.path.join(HERE, "questions.zip"))
PROGRESS = os.path.join(HERE, "progress.json")

token = os.environ["BOT_TOKEN"].strip()
chat_id = os.environ["CHAT_ID"].strip()
topic_id = os.environ.get("TOPIC_ID", "").strip()  # forum topic (e.g. "Exercises")
api = f"https://api.telegram.org/bot{token}"

index = json.loads(ZIP.read("index.json"))
progress = json.load(open(PROGRESS))
start = progress["next"]

if start >= len(index):
    print("All questions have been sent. Nothing to do.")
    sys.exit(0)

batch = index[start:start + PER_DAY]
day = progress["day"] + 1

labels = ", ".join(f"Ex {q['exercise']} Q{q['question']}" for q in batch)
caption = f"📚 Day {day}\n{labels}\n\nSolve လုပ်ပြီး ဒီ group ထဲ ပို့ပါ 💪"

files = {}
media = []
for i, q in enumerate(batch):
    key = f"photo{i}"
    files[key] = (q["file"], ZIP.read(q["file"]), "image/png")
    item = {"type": "photo", "media": f"attach://{key}"}
    if i == 0:
        item["caption"] = caption
    media.append(item)

extra = {"message_thread_id": topic_id} if topic_id else {}

if len(media) == 1:
    r = requests.post(f"{api}/sendPhoto",
                      data={"chat_id": chat_id, "caption": caption, **extra},
                      files={"photo": files["photo0"]}, timeout=60)
else:
    r = requests.post(f"{api}/sendMediaGroup",
                      data={"chat_id": chat_id, "media": json.dumps(media), **extra},
                      files=files, timeout=60)

print(r.status_code, r.text[:300])
if not r.ok:
    sys.exit(1)

progress = {"next": start + len(batch), "day": day}
json.dump(progress, open(PROGRESS, "w"))
print(f"Sent day {day}: {labels}. Next question index: {progress['next']} / {len(index)}")
