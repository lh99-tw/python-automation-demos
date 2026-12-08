"""Merges branch sales exports (different formats) into one Excel report.

Usage:  py merge_reports.py            (reads input/*.csv, writes output/)

What it handles automatically:
  * file encoding (UTF-8, UTF-8 with BOM, Big5/cp950)
  * different column names (日期 / 銷售日期 / Date ...)
  * different date formats (2026/11/3, 2026-11-03, 11/03/2026)
  * numbers written as "1,320" or with full-width digits
  * product name variants (拿鐵咖啡 -> 拿鐵, extra spaces, full-width brackets)
  * blank lines and footer rows such as 合計
  * duplicate rows from a double export
Rows it cannot trust (missing quantity, negative quantity, impossible date,
unknown product) are NOT guessed: they go to a 待確認 sheet with the reason,
and are left out of the totals.
"""
import csv
import datetime as dt
import glob
import json
import os
import time
import unicodedata

import xlsx_writer as xw
from xlsx_writer import Cell

HERE = os.path.dirname(os.path.abspath(__file__))
INPUT, OUTPUT = os.path.join(HERE, "input"), os.path.join(HERE, "output")
REPORT_NAME = "2026年11月_三店銷售彙整.xlsx"

BRANCH_ORDER = ["台北店", "台中店", "高雄店"]
MENU = {"美式咖啡": 70, "拿鐵": 110, "卡布奇諾": 120, "手沖單品": 180,
        "可頌": 65, "肉桂捲": 75, "咖啡豆半磅": 450}
ALIASES = {"拿鐵咖啡": "拿鐵", "可頌麵包": "可頌", "咖啡豆(半磅)": "咖啡豆半磅",
           "卡布奇諾(熱)": "卡布奇諾", "手沖單品咖啡": "手沖單品"}
HEADER_SYNONYMS = {
    "date": ["日期", "銷售日期", "date"],
    "product": ["品項", "商品名稱", "item", "product"],
    "qty": ["數量", "銷售數量", "qty", "quantity"],
    "unit_price": ["單價", "unit price", "price"],
    "amount": ["金額", "銷售金額", "amount", "total"],
}
FIELD_LABEL = {"date": "日期", "product": "品項", "qty": "數量", "unit_price": "單價", "amount": "金額"}
DATE_FORMATS = [("%Y/%m/%d", "2026/11/3"), ("%Y-%m-%d", "2026-11-03"), ("%m/%d/%Y", "11/03/2026")]
ENCODINGS = [("utf-8-sig", "UTF-8"), ("cp950", "Big5")]


def read_text(path):
    raw = open(path, "rb").read()
    for enc, label in ENCODINGS:
        try:
            text = raw.decode(enc)
            if enc == "utf-8-sig" and raw.startswith(b"\xef\xbb\xbf"):
                label = "UTF-8 (BOM)"
            return text, label
        except UnicodeDecodeError:
            continue
    raise ValueError(f"無法判斷編碼：{path}")


def norm(s):
    return unicodedata.normalize("NFKC", s or "").strip()


def parse_number(s):
    s = norm(s).replace(",", "")
    if s == "":
        return None
    return float(s)


def parse_date(s):
    s = norm(s)
    for fmt, label in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date(), label
        except ValueError:
            continue
    return None, None


def map_columns(header):
    mapping = {}
    for i, h in enumerate(header):
        key = norm(h).lower()
        for field, names in HEADER_SYNONYMS.items():
            if key in [n.lower() for n in names]:
                mapping[field] = i
    missing = [f for f in ("date", "product", "qty") if f not in mapping]
    if missing or ("unit_price" not in mapping and "amount" not in mapping):
        raise ValueError(f"找不到必要欄位：{missing or '單價或金額'}，標題列為 {header}")
    return mapping


def process_file(path):
    branch = os.path.basename(path).split("_")[0]
    text, enc_label = read_text(path)
    lines = list(csv.reader(text.splitlines()))
    header, body = lines[0], lines[1:]
    cols = map_columns(header)
    log = {"file": os.path.basename(path), "branch": branch, "encoding": enc_label,
           "columns": "、".join(f"{norm(header[i])}→{FIELD_LABEL[f]}" for f, i in cols.items()),
           "date_format": set(), "rows_read": len(body), "valid": 0, "duplicates": 0,
           "flagged": 0, "skipped": 0, "renamed": {}}
    good, flagged, seen = [], [], {}

    def flag(row_no, row, reason, action="未計入彙整，請確認後告知"):
        flagged.append({"branch": branch, "file": log["file"], "row_no": row_no,
                        "raw": ",".join(row), "reason": reason, "action": action})
        log["flagged"] += 1

    for row_no, row in enumerate(body, start=2):  # row 1 is the header
        if not any(norm(c) for c in row):
            log["skipped"] += 1
            continue
        get = lambda f: row[cols[f]] if f in cols and cols[f] < len(row) else ""
        if norm(get("date")) in ("合計", "總計", "Total"):
            log["skipped"] += 1
            continue
        day, fmt = parse_date(get("date"))
        if day is None:
            flag(row_no, row, f"日期「{norm(get('date'))}」不存在或無法辨識")
            continue
        log["date_format"].add(fmt)
        name = norm(get("product"))
        product = ALIASES.get(name, name)
        if product not in MENU:
            flag(row_no, row, f"品項「{name}」不在商品清單")
            continue
        if product != get("product"):
            key = f"「{get('product')}」→{product}"
            log["renamed"][key] = log["renamed"].get(key, 0) + 1
        qty = parse_number(get("qty"))
        if qty is None:
            flag(row_no, row, "缺少數量")
            continue
        if qty < 0:
            flag(row_no, row, "數量為負數（可能是退貨）")
            continue
        price = parse_number(get("unit_price"))
        amount = parse_number(get("amount"))
        if price is None and amount is not None and qty:
            price = amount / qty
        if amount is None and price is not None:
            amount = price * qty
        key = (day, product, qty, price)
        if key in seen:
            flag(row_no, row, f"與第 {seen[key]} 列內容完全相同（疑似重複匯出）",
                 "已排除；若確實是兩筆交易請告知")
            log["flagged"] -= 1
            log["duplicates"] += 1
            continue
        seen[key] = row_no
        good.append({"date": day, "branch": branch, "product": product, "qty": int(qty),
                     "price": int(price), "amount": int(amount), "file": log["file"], "row_no": row_no})
        log["valid"] += 1
    log["date_format"] = "、".join(sorted(log["date_format"]))
    preview = text.splitlines()[:6]
    return good, flagged, log, preview


def build_workbook(rows, flagged, logs, generated_at):
    branches = [b for b in BRANCH_ORDER if any(r["branch"] == b for r in rows)]
    products = list(MENU)

    # ---- 摘要 -------------------------------------------------------------
    s = xw.Sheet("摘要", widths=[18, 14, 14, 16, 16, 12])
    s.add(Cell("2026 年 11 月 三店銷售彙整", xw.TITLE))
    s.add(Cell(f"資料來源：{'、'.join(branches)} POS 匯出檔（示範用模擬資料）　產生時間：{generated_at}", xw.NOTE))
    s.add()
    head = s.add(*[Cell(h, xw.HEADER) for h in ["分店", "銷售筆數", "銷售數量", "營業額", "佔比"]])
    first = head + 1
    last = head + len(branches)
    total_row = last + 1
    grand = sum(r["amount"] for r in rows)
    summary_branch = []
    for b in branches:
        br = [r for r in rows if r["branch"] == b]
        amt = sum(r["amount"] for r in br)
        n = s.add(b, Cell(len(br), xw.INT), Cell(sum(r["qty"] for r in br), xw.INT), Cell(amt, xw.MONEY), None)
        s.rows[n - 1][4] = Cell(round(amt / grand, 4), xw.PCT, f"D{n}/D${total_row}")
        summary_branch.append([b, len(br), sum(r["qty"] for r in br), amt, amt / grand])
    s.add(Cell("合計", xw.TOTAL_LABEL),
          Cell(len(rows), xw.TOTAL_LABEL, f"SUM(B{first}:B{last})"),
          Cell(sum(r["qty"] for r in rows), xw.TOTAL_LABEL, f"SUM(C{first}:C{last})"),
          Cell(grand, xw.TOTAL_INT, f"SUM(D{first}:D{last})"),
          Cell(1, xw.TOTAL_LABEL))
    s.add()
    letters = [xw.col_letter(i) for i in range(1, len(branches) + 1)]
    head2 = s.add(*[Cell(h, xw.HEADER) for h in ["品項（營業額）"] + branches + ["合計"]])
    summary_product = []
    for p in products:
        vals = [sum(r["amount"] for r in rows if r["branch"] == b and r["product"] == p) for b in branches]
        n = len(s.rows) + 1
        tot_col = xw.col_letter(len(branches) + 1)
        s.add(p, *[Cell(v, xw.MONEY) for v in vals],
              Cell(sum(vals), xw.MONEY, f"SUM({letters[0]}{n}:{letters[-1]}{n})"))
        summary_product.append([p] + vals + [sum(vals)])
    p_first, p_last = head2 + 1, head2 + len(products)
    s.add(Cell("合計", xw.TOTAL_LABEL),
          *[Cell(sum(r["amount"] for r in rows if r["branch"] == b), xw.TOTAL_INT, f"SUM({c}{p_first}:{c}{p_last})")
            for b, c in zip(branches, letters)],
          Cell(grand, xw.TOTAL_INT, f"SUM({tot_col}{p_first}:{tot_col}{p_last})"))
    s.add()
    n_dup = sum(l["duplicates"] for l in logs)
    n_flag = sum(l["flagged"] for l in logs)
    s.add(Cell(f"※ 已排除重複列 {n_dup} 筆；另有 {n_flag} 筆資料有疑問，未計入上方金額，詳見「待確認」工作表。", xw.NOTE))

    # ---- 明細 -------------------------------------------------------------
    d = xw.Sheet("明細", widths=[12, 9, 13, 8, 9, 11, 20, 9], freeze_header_row=1,
                 autofilter=f"A1:H{len(rows) + 1}")
    d.add(*[Cell(h, xw.HEADER) for h in ["日期", "分店", "品項", "數量", "單價", "金額", "來源檔案", "原始列號"]])
    order = {b: i for i, b in enumerate(BRANCH_ORDER)}
    rows_sorted = sorted(rows, key=lambda r: (r["date"], order.get(r["branch"], 9), products.index(r["product"])))
    for r in rows_sorted:
        d.add(Cell(r["date"], xw.DATE), r["branch"], r["product"], Cell(r["qty"], xw.INT),
              Cell(r["price"], xw.MONEY), Cell(r["amount"], xw.MONEY), r["file"], r["row_no"])

    # ---- 待確認 -----------------------------------------------------------
    q = xw.Sheet("待確認", widths=[9, 20, 9, 34, 34, 30], freeze_header_row=1)
    q.add(*[Cell(h, xw.HEADER) for h in ["分店", "來源檔案", "原始列號", "原始內容", "原因", "處理方式"]])
    for f in flagged:
        q.add(f["branch"], f["file"], f["row_no"], f["raw"], f["reason"], f["action"])

    # ---- 處理紀錄 ---------------------------------------------------------
    g = xw.Sheet("處理紀錄", widths=[20, 12, 44, 22, 9, 9, 9, 9, 9])
    g.add(*[Cell(h, xw.HEADER) for h in ["檔案", "偵測編碼", "欄位對應", "日期格式", "讀取列數",
                                          "有效列", "重複排除", "待確認", "空白/合計"]])
    for l in logs:
        g.add(l["file"], l["encoding"], l["columns"], l["date_format"], l["rows_read"], l["valid"],
              l["duplicates"], l["flagged"], l["skipped"])
    g.add()
    g.add(Cell("品項名稱統一", xw.HEADER), Cell("列數", xw.HEADER))
    for l in logs:
        for k, v in l["renamed"].items():
            g.add(f"{l['branch']}：{k}", v)
    return [s, d, q, g], summary_branch, summary_product, rows_sorted


def main():
    t0 = time.perf_counter()
    os.makedirs(OUTPUT, exist_ok=True)
    all_rows, all_flagged, logs, previews = [], [], [], {}
    for path in sorted(glob.glob(os.path.join(INPUT, "*.csv")),
                       key=lambda p: BRANCH_ORDER.index(os.path.basename(p).split("_")[0])):
        good, flagged, log, preview = process_file(path)
        all_rows += good
        all_flagged += flagged
        logs.append(log)
        previews[log["file"]] = {"encoding": log["encoding"], "lines": preview}
        print(f"{log['file']}: {log['encoding']}, 讀取 {log['rows_read']} 列 → 有效 {log['valid']}、"
              f"重複 {log['duplicates']}、待確認 {log['flagged']}、略過 {log['skipped']}")
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    sheets, sb, sp, rows_sorted = build_workbook(all_rows, all_flagged, logs, generated_at)
    out_path = os.path.join(OUTPUT, REPORT_NAME)
    xw.save(out_path, sheets)
    elapsed = time.perf_counter() - t0
    print(f"已輸出 {out_path}（{len(all_rows)} 筆明細，耗時 {elapsed:.2f} 秒）")

    # Snapshot of exactly what went into the workbook, used to build the showcase images
    snapshot = {
        "generated_at": generated_at, "elapsed": round(elapsed, 2), "report": REPORT_NAME,
        "previews": previews, "logs": logs, "summary_branch": sb, "summary_product": sp,
        "flagged": all_flagged, "detail_sample": [
            [r["date"].isoformat(), r["branch"], r["product"], r["qty"], r["price"], r["amount"], r["file"], r["row_no"]]
            for r in rows_sorted[:14]],
        "totals": {"rows_read": sum(l["rows_read"] for l in logs), "valid": len(all_rows),
                   "duplicates": sum(l["duplicates"] for l in logs),
                   "flagged": sum(l["flagged"] for l in logs), "skipped": sum(l["skipped"] for l in logs),
                   "renamed": sum(sum(l["renamed"].values()) for l in logs),
                   "revenue": sum(r["amount"] for r in all_rows)},
    }
    with open(os.path.join(OUTPUT, "showcase.json"), "w", encoding="utf-8") as f:
        json.dump(snapshot, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
