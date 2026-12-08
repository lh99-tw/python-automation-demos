"""LINE booking + FAQ bot for a small salon (demo). Python standard library only.

Run for real:
    set LINE_CHANNEL_SECRET=...            (from LINE Developers console)
    set LINE_CHANNEL_ACCESS_TOKEN=...
    set OWNER_USER_ID=U...                 (the shop owner's LINE user id)
    py bot.py 8000                         -> webhook URL https://<your-domain>/callback

Without LINE_CHANNEL_ACCESS_TOKEN it runs in demo mode: every reply / push
is recorded in OUTBOX instead of being sent, so the whole flow can be
tested locally (see simulate.py).

Features
  * Signature check (X-Line-Signature, HMAC-SHA256) - forged requests rejected
  * FAQ: 營業時間 / 價目表 / 地址交通, plus a quick-reply menu
  * Booking in 3 taps: service -> date -> time, then confirm
  * Slot calculation from opening hours, service length and existing bookings
  * Double-booking protection: the slot is checked again at the moment of confirming
  * 我的預約: list and cancel your own bookings
  * Owner gets a LINE push for every new / cancelled booking and for questions
    the bot cannot answer
  * Reminder the day before: run `py bot.py remind` once a day (Task Scheduler / cron)
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode

CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "demo-channel-secret")
ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")  # None -> demo mode
OWNER_USER_ID = os.environ.get("OWNER_USER_ID", "U_owner")
DB_PATH = os.environ.get("BOT_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "bookings.db"))

SHOP_NAME = "示範髮廊"
OPEN, CLOSE = dt.time(11, 0), dt.time(20, 0)
CLOSED_WEEKDAY = 0  # Monday
SLOT_STEP = 30  # minutes
SERVICES = {  # key: (name, minutes, price)
    "cut": ("剪髮", 60, 600),
    "color": ("染髮", 120, 1800),
    "perm": ("燙髮", 150, 2200),
    "care": ("護髮", 60, 900),
}
WEEKDAY = "一二三四五六日"
MENU = ["預約", "我的預約", "價目表", "營業時間", "地址交通"]

OUTBOX = []  # demo mode: everything the bot would have sent
DEMO_PROFILES = {}  # demo mode: userId -> display name
_db_lock = threading.Lock()


# ---------------------------------------------------------------- storage
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT, user_id TEXT, name TEXT, service TEXT,
        date TEXT, start TEXT, end TEXT,
        status TEXT DEFAULT 'confirmed',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
    return conn


def today():
    return dt.date.fromisoformat(os.environ["BOT_TODAY"]) if os.environ.get("BOT_TODAY") else dt.date.today()


def label_date(d):
    return f"{d.month}/{d.day} ({WEEKDAY[d.weekday()]})"


def to_min(t):
    h, m = map(int, t.split(":"))
    return h * 60 + m


def to_hhmm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def open_days(n=6):
    d, out = today() + dt.timedelta(days=1), []
    while len(out) < n:
        if d.weekday() != CLOSED_WEEKDAY:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def free_slots(service, date, conn):
    length = SERVICES[service][1]
    taken = [(to_min(s), to_min(e)) for s, e in conn.execute(
        "SELECT start, end FROM bookings WHERE date=? AND status='confirmed'", (date,))]
    slots = []
    start = OPEN.hour * 60 + OPEN.minute
    close = CLOSE.hour * 60 + CLOSE.minute
    while start + length <= close:
        end = start + length
        if all(not (start < b_end and b_start < end) for b_start, b_end in taken):
            slots.append(to_hhmm(start))
        start += SLOT_STEP
    return slots


# ---------------------------------------------------------------- LINE API
def send(kind, payload):
    if not ACCESS_TOKEN:
        OUTBOX.append({"kind": kind, **payload})
        return
    req = urllib.request.Request(
        f"https://api.line.me/v2/bot/message/{kind}", data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {ACCESS_TOKEN}"})
    urllib.request.urlopen(req, timeout=10).read()


def display_name(user_id):
    if not ACCESS_TOKEN:
        return DEMO_PROFILES.get(user_id, "客人")
    req = urllib.request.Request(f"https://api.line.me/v2/bot/profile/{user_id}",
                                 headers={"Authorization": f"Bearer {ACCESS_TOKEN}"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=10).read())["displayName"]
    except Exception:
        return "客人"


def text(msg, quick=None):
    """quick: list of (label, text) for message actions or (label, data, display) for postbacks."""
    m = {"type": "text", "text": msg}
    if quick:
        items = []
        for q in quick[:13]:  # LINE allows 13 quick-reply buttons
            if len(q) == 2:
                action = {"type": "message", "label": q[0][:20], "text": q[1]}
            else:
                action = {"type": "postback", "label": q[0][:20], "data": q[1], "displayText": q[2]}
            items.append({"type": "action", "action": action})
        m["quickReply"] = {"items": items}
    return m


def menu_quick():
    return [(m, m) for m in MENU]


def reply(token, *messages):
    send("reply", {"replyToken": token, "messages": list(messages)[:5]})


def notify_owner(msg):
    send("push", {"to": OWNER_USER_ID, "messages": [text(msg)]})


# ---------------------------------------------------------------- conversation
def price_list():
    lines = [f"・{n}（約 {m} 分鐘）NT${p:,}" for n, m, p in SERVICES.values()]
    return "💇 價目表\n" + "\n".join(lines) + "\n\n長髮或特殊需求現場評估，想預約請點「預約」。"


def hours_text():
    return (f"🕚 營業時間\n週二～週日 {OPEN:%H:%M}–{CLOSE:%H:%M}\n每週一公休\n\n"
            "可直接在這裡點「預約」選時段，24 小時都能預約。")


def address_text():
    return ("📍 地址：台北市示範路 100 號 1 樓（示範資料）\n"
            "🚇 捷運示範站 2 號出口步行 3 分鐘\n🅿️ 附近有公有停車場")


def ask_service(token):
    quick = [(f"{n} ${p:,}", urlencode({"a": "svc", "s": k}), n) for k, (n, m, p) in SERVICES.items()]
    reply(token, text("請選擇服務項目 👇", quick))


def ask_date(token, service):
    quick = [(label_date(d), urlencode({"a": "date", "s": service, "d": d.isoformat()}), label_date(d))
             for d in open_days()]
    name, minutes, _ = SERVICES[service]
    reply(token, text(f"{name}約需 {minutes} 分鐘。請選擇日期（週一公休）👇", quick))


PERIODS = [("am", "早上", 0, 12 * 60), ("pm", "下午", 12 * 60, 17 * 60), ("eve", "晚上", 17 * 60, 24 * 60)]


def period_of(hhmm):
    return next(k for k, _, lo, hi in PERIODS if lo <= to_min(hhmm) < hi)


def ask_time(token, service, date, conn, prefix="", period=None):
    slots = free_slots(service, date, conn)
    d = dt.date.fromisoformat(date)
    change_date = ("換日期", urlencode({"a": "svc", "s": service}), "換日期")
    if not slots:
        reply(token, text(f"{prefix}{label_date(d)} 已經額滿了，請換一天 🙏", [change_date]))
        return
    if period is None and len(slots) > 12:
        # LINE shows at most 13 quick-reply buttons: ask for part of the day first
        quick = []
        for key, name, lo, hi in PERIODS:
            n = sum(lo <= to_min(t) < hi for t in slots)
            if n:
                quick.append((f"{name}（{n} 個時段）", urlencode({"a": "date", "s": service, "d": date, "p": key}), name))
        reply(token, text(f"{prefix}{label_date(d)} 還有 {len(slots)} 個時段，想約哪個時段？👇", quick + [change_date]))
        return
    if period:
        lo, hi = next((lo, hi) for k, _, lo, hi in PERIODS if k == period)
        slots = [t for t in slots if lo <= to_min(t) < hi] or slots
    quick = [(t, urlencode({"a": "time", "s": service, "d": date, "t": t}), t) for t in slots[:12]]
    reply(token, text(f"{prefix}{label_date(d)} 可預約的時段 👇", quick + [change_date]))


def handle_text(token, user_id, msg, conn):
    m = msg.strip()
    if "我的預約" in m or "查詢預約" in m or "取消預約" in m:
        rows = conn.execute(
            "SELECT id, code, service, date, start, end FROM bookings WHERE user_id=? AND status='confirmed' "
            "AND date>=? ORDER BY date, start", (user_id, today().isoformat())).fetchall()
        if not rows:
            reply(token, text("目前沒有預約紀錄喔，要預約請點「預約」。", menu_quick()))
            return
        lines, quick = [], []
        for bid, code, svc, date, start, end in rows:
            d = dt.date.fromisoformat(date)
            lines.append(f"・{code}　{svc}\n　{label_date(d)} {start}–{end}")
            quick.append((f"取消 {code}", urlencode({"a": "cancel", "id": bid}), f"取消 {code}"))
        reply(token, text("📋 您的預約\n" + "\n".join(lines) + "\n\n要取消請點下方按鈕。", quick))
    elif "預約" in m:
        ask_service(token)
    elif any(k in m for k in ("價目", "價格", "多少錢", "費用")):
        reply(token, text(price_list(), menu_quick()))
    elif any(k in m for k in ("營業", "幾點", "時間", "公休")):
        reply(token, text(hours_text(), menu_quick()))
    elif any(k in m for k in ("地址", "在哪", "怎麼去", "停車", "交通")):
        reply(token, text(address_text(), menu_quick()))
    elif any(k in m for k in ("你好", "哈囉", "嗨", "選單", "hi", "Hi")):
        reply(token, text(f"您好，這裡是{SHOP_NAME} 😊\n請點下方選單，或直接輸入問題。", menu_quick()))
    else:
        reply(token, text("收到您的訊息！這個問題已轉給店家，營業時間內會盡快回覆您 🙏", menu_quick()))
        notify_owner(f"💬 客人提問（機器人無法回答）\n{display_name(user_id)}：{m}")


def handle_postback(token, user_id, data, conn):
    p = {k: v[0] for k, v in parse_qs(data).items()}
    a = p.get("a")
    if a == "svc":
        ask_date(token, p["s"])
    elif a == "date":
        ask_time(token, p["s"], p["d"], conn, period=p.get("p"))
    elif a == "time":
        name, minutes, price = SERVICES[p["s"]]
        d = dt.date.fromisoformat(p["d"])
        end = to_hhmm(to_min(p["t"]) + minutes)
        quick = [("確認預約", urlencode({**p, "a": "confirm"}), "確認預約"),
                 ("重新選擇", urlencode({"a": "svc", "s": p["s"]}), "重新選擇")]
        reply(token, text(f"請確認預約內容：\n服務：{name}（NT${price:,}）\n時間：{label_date(d)} {p['t']}–{end}", quick))
    elif a == "confirm":
        service, date, start = p["s"], p["d"], p["t"]
        name, minutes, _ = SERVICES[service]
        with _db_lock:  # check again at the moment of confirming: someone may have taken the slot
            if start not in free_slots(service, date, conn):
                ask_time(token, service, date, conn,
                         prefix="抱歉，這個時段剛剛被預約走了 🙏\n", period=period_of(start))
                return
            end = to_hhmm(to_min(start) + minutes)
            d = dt.date.fromisoformat(date)
            n = conn.execute("SELECT COUNT(*) FROM bookings WHERE date=?", (date,)).fetchone()[0] + 1
            code = f"#{d.month:02d}{d.day:02d}-{n:02d}"
            guest = display_name(user_id)
            conn.execute("INSERT INTO bookings (code, user_id, name, service, date, start, end) VALUES (?,?,?,?,?,?,?)",
                         (code, user_id, guest, name, date, start, end))
            conn.commit()
        reply(token, text(f"✅ 預約完成！\n編號：{code}\n服務：{name}\n時間：{label_date(d)} {start}–{end}\n\n"
                          "前一天會再提醒您。需要更改請點「我的預約」。", menu_quick()))
        notify_owner(f"🔔 新預約 {code}\n{guest}｜{name}\n{label_date(d)} {start}–{end}")
    elif a == "cancel":
        row = conn.execute("SELECT code, name, service, date, start, end FROM bookings "
                           "WHERE id=? AND user_id=? AND status='confirmed'", (p["id"], user_id)).fetchone()
        if not row:  # not found, already cancelled, or someone else's booking
            reply(token, text("找不到這筆預約，可能已經取消了。", menu_quick()))
            return
        conn.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (p["id"],))
        conn.commit()
        code, guest, svc, date, start, end = row
        d = dt.date.fromisoformat(date)
        reply(token, text(f"已取消預約 {code}（{svc} {label_date(d)} {start}）。\n歡迎再約 😊", menu_quick()))
        notify_owner(f"❌ 預約取消 {code}\n{guest}｜{svc}\n{label_date(d)} {start}–{end}")


def send_reminders(conn):
    """Push a reminder for tomorrow's bookings. Run once a day, e.g. Task Scheduler / cron:
    py bot.py remind"""
    tomorrow = (today() + dt.timedelta(days=1)).isoformat()
    rows = conn.execute("SELECT user_id, code, service, date, start, end FROM bookings "
                        "WHERE date=? AND status='confirmed'", (tomorrow,)).fetchall()
    for user_id, code, svc, date, start, end in rows:
        d = dt.date.fromisoformat(date)
        send("push", {"to": user_id, "messages": [text(
            f"⏰ 提醒您明天的預約\n{code}｜{svc}\n{label_date(d)} {start}–{end}\n\n期待見到您！如需取消請點「我的預約」。",
            menu_quick())]})
    return len(rows)


def handle_event(ev, conn):
    token = ev.get("replyToken")
    user_id = ev.get("source", {}).get("userId")
    if ev["type"] == "follow":
        reply(token, text(f"歡迎加入{SHOP_NAME} 💇\n可以直接在這裡預約、查價目和營業時間，請點下方選單 👇",
                          menu_quick()))
    elif ev["type"] == "message" and ev["message"]["type"] == "text":
        handle_text(token, user_id, ev["message"]["text"], conn)
    elif ev["type"] == "message":
        reply(token, text("目前只看得懂文字訊息喔，請點下方選單 👇", menu_quick()))
    elif ev["type"] == "postback":
        handle_postback(token, user_id, ev["postback"]["data"], conn)


# ---------------------------------------------------------------- webhook server
def valid_signature(body, signature):
    digest = hmac.new(CHANNEL_SECRET.encode("utf-8"), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(digest).decode(), signature or "")


class Webhook(BaseHTTPRequestHandler):
    def do_GET(self):
        self._send(200, "OK")

    def do_POST(self):
        if self.path != "/callback":
            return self._send(404, "Not found")
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not valid_signature(body, self.headers.get("X-Line-Signature")):
            return self._send(400, "Invalid signature")
        conn = db()
        try:
            for ev in json.loads(body).get("events", []):
                try:
                    handle_event(ev, conn)
                except Exception as e:  # one bad event must not break the others
                    print("event error:", repr(e), file=sys.stderr)
        finally:
            conn.close()
        self._send(200, "OK")

    def _send(self, code, msg):
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(msg.encode("utf-8"))

    def log_message(self, *args):
        pass


def serve(port):
    server = ThreadingHTTPServer(("0.0.0.0", port), Webhook)
    print(f"LINE webhook listening on :{port}/callback ({'live' if ACCESS_TOKEN else 'demo mode'})")
    server.serve_forever()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "remind":
        print(f"sent {send_reminders(db())} reminder(s)")
    else:
        serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
