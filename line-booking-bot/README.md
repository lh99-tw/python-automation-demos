# LINE 預約機器人（示範專案） · LINE Booking Bot (demo)

**中文** | [English](#english)

以虛構的「示範髮廊」為例的 LINE 預約機器人：接預約、回答常見問題、通知店家、前一天提醒客人。

> 示範專案，非客戶委託案。在本機用模擬的 LINE 請求完整測試，**沒有連接正式的 LINE 官方帳號**。

## 執行

```
python simulate.py    # 啟動機器人，模擬兩位客人操作，跑 20 項情境測試
```

`simulate.py` 會在本機啟動機器人，用正確簽章送出模擬的 LINE Webhook 請求，最後輸出 `20/20 項情境測試通過`。

接正式 LINE 官方帳號時，設定環境變數後啟動：

```
set LINE_CHANNEL_SECRET=...           （LINE Developers 後台取得）
set LINE_CHANNEL_ACCESS_TOKEN=...
python bot.py 8000                    # Webhook 伺服器
python bot.py remind                  # 每天排程執行一次：提醒明天有預約的客人
```

沒設定 `LINE_CHANNEL_ACCESS_TOKEN` 時是示範模式，訊息不會真的送出。

## 客人端：用按鈕完成預約

![預約流程](../docs/images/linebot-2-booking.png)

服務 → 日期 → 時段 → 確認，不用打字。時段依營業時間、服務長度、已有預約即時計算，公休日自動跳過。

## 同一時段不會重複預約

![時段衝突](../docs/images/linebot-3-conflict.png)

兩位客人同時搶同一時段，只會成立一筆，另一位會看到同時段的其他選擇。新預約、取消即時通知店家。

## 常見問題與取消

![常見問題](../docs/images/linebot-4-faq.png)

營業時間、價目表、地址自動回答；答不出來的問題轉給店家並附上客人原話；客人只能取消自己的預約。

## 架構與測試

![後台](../docs/images/linebot-5-backend.png)

- 驗證 `X-Line-Signature`（HMAC-SHA256），偽造的請求回 400
- SQLite 存預約；確認預約時在鎖內再檢查一次時段，避免同時寫入
- 20 項情境測試：時段計算、重複預約、取消、轉給店家、偽造請求、前一天提醒等

## 開發中發現並修正的問題

LINE 一次最多只能顯示 13 個快速回覆按鈕，時段多的日子晚上的時段會選不到。改成先選早上／下午／晚上，再選時段。

## 可依店家調整

服務項目、價格、營業時間、公休日改設定即可；預約資料可改存 Google 試算表或 MySQL。

---

## English

A LINE booking bot for a fictional "demo hair salon": takes bookings, answers FAQs, notifies the shop, and reminds customers the day before.

> Demo project, not client work. Fully tested locally with simulated LINE requests; **not connected to a real LINE Official Account**.

### Run

```
python simulate.py    # start the bot, simulate two customers, run 20 scenario tests
```

`simulate.py` starts the bot locally, sends simulated LINE webhook requests with valid signatures, and ends with `20/20` scenario tests passed.

To connect a real LINE Official Account, set the environment variables and start it:

```
set LINE_CHANNEL_SECRET=...           (from the LINE Developers console)
set LINE_CHANNEL_ACCESS_TOKEN=...
python bot.py 8000                    # webhook server
python bot.py remind                  # run once a day: remind customers booked for tomorrow
```

Without `LINE_CHANNEL_ACCESS_TOKEN` it runs in demo mode and no messages are actually sent.

### Features

- **Book with buttons**: service → date → time slot → confirm, no typing. Slots are calculated live from opening hours, service length and existing bookings; closed days are skipped.
- **No double-booking**: when two customers race for the same slot, only one booking succeeds and the other is offered nearby slots. The shop is notified of new bookings and cancellations instantly.
- **FAQ and cancellation**: opening hours, prices and address are answered automatically; questions the bot can't answer are forwarded to the shop with the customer's original message; customers can only cancel their own bookings.

### Architecture and tests

- Verifies `X-Line-Signature` (HMAC-SHA256); forged requests get HTTP 400
- Bookings stored in SQLite; the slot is re-checked inside a lock when confirming, so simultaneous writes can't collide
- 20 scenario tests: slot calculation, double-booking, cancellation, forwarding to the shop, forged requests, day-before reminders and more

### A problem found and fixed during development

LINE shows at most 13 quick-reply buttons, so on busy days the evening slots couldn't be selected. Fixed by choosing morning / afternoon / evening first, then the time slot.

### Customizable per shop

Services, prices, opening hours and closed days are plain settings; bookings can be stored in Google Sheets or MySQL instead.
