"""Local end-to-end test of bot.py (demo mode, no real LINE account needed).

Starts the webhook server, then plays two customers through real HTTP
requests signed exactly like LINE signs them. Buttons are "tapped" by
reading the quick-reply actions the bot actually returned, so the test
follows the bot's real output. Results:
  transcript.json  - every message, for the chat screenshots
  bookings.db      - the resulting bookings
"""
import base64
import hashlib
import hmac
import json
import os
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BOT_DB"] = os.path.join(HERE, "bookings.db")
os.environ["BOT_TODAY"] = "2026-12-07"  # a Monday (closed day), fixed so the run is repeatable
if os.path.exists(os.environ["BOT_DB"]):
    os.remove(os.environ["BOT_DB"])

import bot  # noqa: E402  (env must be set first)
from http.server import ThreadingHTTPServer  # noqa: E402

server = ThreadingHTTPServer(("127.0.0.1", 0), bot.Webhook)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_address[1]}/callback"

USERS = {"A": ("U_demo_a", "林小姐"), "B": ("U_demo_b", "陳先生")}
for uid, name in USERS.values():
    bot.DEMO_PROFILES[uid] = name

transcript = []  # {"chat": "A"/"B"/"owner", "from": "user"/"bot", "text", "quick"}
last_reply = {}  # chat -> last bot message (to tap its quick replies)
checks = []
seq = [0]


def check(name, ok):
    checks.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name)


def post(body_obj, signature=None):
    body = json.dumps(body_obj, ensure_ascii=False).encode("utf-8")
    sig = signature or base64.b64encode(
        hmac.new(bot.CHANNEL_SECRET.encode(), body, hashlib.sha256).digest()).decode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json",
                                                          "X-Line-Signature": sig})
    try:
        return urllib.request.urlopen(req).status
    except urllib.error.HTTPError as e:
        return e.code


def collect(chat):
    """Move what the bot sent into the transcript."""
    out = []
    while bot.OUTBOX:
        m = bot.OUTBOX.pop(0)
        uid_chat = {uid: c for c, (uid, _) in USERS.items()}
        target = chat if m["kind"] == "reply" else uid_chat.get(m["to"], "owner")
        for msg in m["messages"]:
            quick = [i["action"]["label"] for i in msg.get("quickReply", {}).get("items", [])]
            transcript.append({"chat": target, "from": "bot", "text": msg["text"], "quick": quick})
            if target == chat:
                last_reply[chat] = msg
                out.append(msg)
    return out


def event(chat, ev):
    seq[0] += 1
    uid = USERS[chat][0]
    ev.update({"replyToken": f"token-{seq[0]}", "source": {"type": "user", "userId": uid},
               "timestamp": int(time.time() * 1000), "mode": "active"})
    status = post({"destination": "U_bot", "events": [ev]})
    assert status == 200, status
    return collect(chat)


def say(chat, msg):
    transcript.append({"chat": chat, "from": "user", "text": msg, "quick": []})
    return event(chat, {"type": "message", "message": {"type": "text", "id": str(seq[0]), "text": msg}})


def tap(chat, label):
    items = last_reply[chat].get("quickReply", {}).get("items", [])
    action = next((i["action"] for i in items if i["action"]["label"] == label), None) or \
        next(i["action"] for i in items if i["action"]["label"].startswith(label))
    if action["type"] == "message":
        return say(chat, action["text"])
    transcript.append({"chat": chat, "from": "user", "text": action["displayText"], "quick": []})
    return event(chat, {"type": "postback", "postback": {"data": action["data"]}})


def labels(msgs):
    return [i["action"]["label"] for i in msgs[-1].get("quickReply", {}).get("items", [])]


# ---- customer A: follows, asks a question, books a haircut -------------------------
r = event("A", {"type": "follow"})
transcript.insert(len(transcript) - 1, {"chat": "A", "from": "system", "text": "林小姐 加入好友", "quick": []})
check("加入好友時送出歡迎訊息與選單", "歡迎" in r[0]["text"] and "預約" in labels(r))
r = say("A", "請問你們營業時間是幾點？")
check("回答營業時間", "11:00–20:00" in r[0]["text"])
r = tap("A", "預約")
check("提供 4 種服務選擇", len(labels(r)) == 4)
r = tap("A", "剪髮 $600")
dates = labels(r)
check("今天週一公休：日期從 12/8 (二) 開始且不含週一", dates[0] == "12/8 (二)" and not any("(一)" in d for d in dates))
r = tap("A", "12/8 (二)")
check("時段超過 LINE 按鈕上限時先選早上／下午／晚上（17 個時段全都選得到）",
      labels(r) == ["早上（2 個時段）", "下午（10 個時段）", "晚上（5 個時段）", "換日期"])
_c = bot.db()
cut = bot.free_slots("cut", "2026-12-08", _c)
check("剪髮 60 分鐘：11:00 起、最後 19:00（20:00 打烊）", cut[0] == "11:00" and cut[-1] == "19:00")
r = tap("A", "下午")
check("下午時段 12:00–16:30", labels(r)[:-1] == [f"{h}:{m}" for h in range(12, 17) for m in ("00", "30")])

# ---- customer B starts booking a colour at the same time ---------------------------
r = say("B", "我想預約")
r = tap("B", "染髮 $1,800")
r = tap("B", "12/8 (二)")
color = bot.free_slots("color", "2026-12-08", _c)
check("染髮 120 分鐘：最後可約 18:00", color[-1] == "18:00")
r = tap("B", "下午")
r = tap("B", "14:00")  # B is now looking at the confirm button, but has not pressed it

# ---- A confirms 14:00 first -------------------------------------------------------
tap("A", "14:00")
r = tap("A", "確認預約")
check("A 預約成功並取得編號", "預約完成" in r[0]["text"] and "#1208-01" in r[0]["text"])
check("店家收到新預約通知", any(t["chat"] == "owner" and "新預約 #1208-01" in t["text"] for t in transcript))

# ---- B presses confirm for an overlapping slot -> must be refused --------------------
r = tap("B", "確認預約")
slots_b = labels(r)
check("同時段重複預約被擋下，並提供其他時段", "剛剛被預約走了" in r[0]["text"])
check("重疊時段 13:00–15:30 不再出現，12:00 仍可約",
      all(t not in slots_b for t in ("13:00", "13:30", "14:00", "14:30")) and "12:00" in slots_b and "15:00" in slots_b)
tap("B", "16:00")
r = tap("B", "確認預約")
check("B 改約 16:00 成功", "預約完成" in r[0]["text"])

# ---- B checks and cancels ----------------------------------------------------------
r = say("B", "我的預約")
check("我的預約列出 B 的預約與取消按鈕", "#1208-02" in r[0]["text"] and labels(r) == ["取消 #1208-02"])
r = tap("B", "取消 #1208-02")
check("B 取消成功，店家收到取消通知",
      "已取消" in r[0]["text"] and any(t["chat"] == "owner" and "預約取消" in t["text"] for t in transcript))

# ---- A asks things the bot handles / cannot handle -----------------------------------
r = say("A", "價目表")
check("價目表含價格", "NT$600" in r[0]["text"] and "NT$2,200" in r[0]["text"])
r = say("A", "請問可以帶狗狗一起去嗎？")
check("無法回答的問題轉給店家",
      "轉給店家" in r[0]["text"] and any(t["chat"] == "owner" and "狗狗" in t["text"] for t in transcript))

# ---- security: someone else's booking and a forged request ---------------------------
conn = bot.db()
a_id = conn.execute("SELECT id FROM bookings WHERE code='#1208-01'").fetchone()[0]
event("B", {"type": "postback", "postback": {"data": f"a=cancel&id={a_id}"}})
status_a = conn.execute("SELECT status FROM bookings WHERE id=?", (a_id,)).fetchone()[0]
check("不能取消別人的預約", status_a == "confirmed")
transcript.pop()  # that reply is part of the security test, not the B chat shown
before = len(bot.OUTBOX)
status = post({"destination": "U_bot", "events": [{"type": "message", "replyToken": "x",
               "source": {"userId": "U_x"}, "message": {"type": "text", "id": "1", "text": "預約"}}]},
              signature="forged-signature")
check("偽造簽章的請求被拒絕（HTTP 400）且不回覆", status == 400 and len(bot.OUTBOX) == before)


# ---- daily reminder job (run once a day; "today" is 12/7, so it covers 12/8) ----------
sent = bot.send_reminders(conn)
collect("A")
check("前一天提醒：只提醒仍有效的預約（A），已取消的（B）不提醒",
      sent == 1 and any(t["chat"] == "A" and "提醒您明天的預約" in t["text"] for t in transcript)
      and not any(t["chat"] == "B" and "提醒您明天的預約" in t["text"] for t in transcript))

bookings = [list(r) for r in conn.execute(
    "SELECT code, name, service, date, start, end, status FROM bookings ORDER BY id")]
passed = sum(ok for _, ok in checks)
print(f"\n{passed}/{len(checks)} 項情境測試通過")
with open(os.path.join(HERE, "transcript.json"), "w", encoding="utf-8") as f:
    json.dump({"today": os.environ["BOT_TODAY"], "transcript": transcript, "bookings": bookings,
               "checks": checks, "passed": passed}, f, ensure_ascii=False, indent=1)
server.shutdown()
