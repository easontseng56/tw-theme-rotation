#!/usr/bin/env python3
"""抓取上市（TWSE）與上櫃（TPEx）每日收盤行情及三大法人買賣超，存成 site/data/daily/YYYY-MM-DD.json。

用法：
  python scripts/fetch.py                 # 抓今天（台北時間）
  python scripts/fetch.py --date 2026-12-02
  python scripts/fetch.py --backfill 25   # 往回補到有 25 個交易日
端點皆於 2026-12-03 以瀏覽器實測欄位。
"""
import argparse, json, re, sys, time, datetime as dt, urllib.request, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DAILY = ROOT / "site" / "data" / "daily"
TZ = dt.timezone(dt.timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (tw-theme-rotation; daily after-close research)"}
PAUSE = 3.5  # 證交所約每 5 秒 3 次的限制，保守間隔

def http(url, data=None, retries=3):
    body = urllib.parse.urlencode(data).encode() if data else None
    hdr = dict(UA)
    if body: hdr["Content-Type"] = "application/x-www-form-urlencoded"
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, data=body, headers=hdr)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # 網路錯誤或非 JSON（被擋時常回 HTML）
            last = e
            time.sleep(PAUSE * (i + 2))
    raise RuntimeError(f"{url} 讀取失敗：{last}")

def num(x):
    if x is None: return None
    s = re.sub(r"<[^>]+>", "", str(x)).replace(",", "").strip()
    if s in ("", "--", "---", "----", "X", "除權", "除息", "除權息"): return None
    try: return float(s)
    except ValueError: return None

def col(fields, *keys, last=False):
    """依欄名找欄位位置（欄名常帶空白或 <br>）。"""
    clean = [re.sub(r"<[^>]+>|\s", "", f) for f in fields]
    hits = [i for i, f in enumerate(clean) if any(k in f for k in keys)]
    if not hits: raise KeyError(f"找不到欄位 {keys}；現有欄位：{clean}")
    return hits[-1] if last else hits[0]

# ---------- 上市 ----------
def twse_quotes(d):
    j = http(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999&response=json")
    if j.get("stat") != "OK": return None
    t = next((t for t in j.get("tables", []) if "證券代號" in (t.get("fields") or []) and t.get("data")), None)
    if not t: return None
    f = t["fields"]
    ic, iname, iamt, iclose, isign, idiff = col(f, "證券代號"), col(f, "證券名稱"), col(f, "成交金額"), col(f, "收盤價"), col(f, "漲跌(+/-)"), col(f, "漲跌價差")
    out = {}
    for r in t["data"]:
        sign = re.sub(r"<[^>]+>", "", r[isign]).strip()
        diff = num(r[idiff])
        ch = None if diff is None or sign not in ("+", "-", "") else (-diff if sign == "-" else diff)
        if sign == "" and diff not in (None, 0): ch = None  # 無符號又非零 → 不可信
        out[r[ic].strip()] = {"n": r[iname].strip(), "c": num(r[iclose]), "ch": ch, "a": num(r[iamt]), "m": "上市"}
    return out

def twse_inst(d):
    j = http(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json")
    if j.get("stat") != "OK" or not j.get("data"): return None
    f = j["fields"]; ic, inet = col(f, "證券代號"), col(f, "三大法人買賣超股數")
    return {r[ic].strip(): num(r[inet]) for r in j["data"]}

# ---------- 上櫃 ----------
def roc_slash(d): return f"{d:%Y}/{d:%m}/{d:%d}"

def tpex_quotes(d):
    j = http("https://www.tpex.org.tw/www/zh-tw/afterTrading/otc", {"date": roc_slash(d), "type": "EW", "response": "json"})
    if str(j.get("date")) != f"{d:%Y%m%d}": return None
    t = next((t for t in j.get("tables", []) if t.get("data")), None)
    if not t: return None
    f = t["fields"]
    ic, iname, iclose, ich, iamt = col(f, "代號"), col(f, "名稱"), col(f, "收盤"), col(f, "漲跌"), col(f, "成交金額")
    try: ish = col(f, "發行股數")
    except KeyError: ish = None
    return {r[ic].strip(): {"n": r[iname].strip(), "c": num(r[iclose]), "ch": num(r[ich]), "a": num(r[iamt]), "m": "上櫃",
            **({"s": num(r[ish])} if ish is not None else {})} for r in t["data"]}

def tpex_inst(d):
    j = http("https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade", {"type": "Daily", "sect": "EW", "date": roc_slash(d), "response": "json"})
    if str(j.get("date")) != f"{d:%Y%m%d}": return None
    t = next((t for t in j.get("tables", []) if t.get("data")), None)
    if not t: return None
    f = t["fields"]; ic, inet = col(f, "代號"), col(f, "三大法人買賣超股數合計", last=True)
    return {r[ic].strip(): num(r[inet]) for r in t["data"]}

SHARES = ROOT / "site" / "data" / "shares_twse.json"

def update_twse_shares(max_age_days=7):
    """上市公司已發行普通股數（證交所 OpenAPI t187ap03_L），供市值加權使用；失敗不影響其他資料。"""
    try:
        if SHARES.exists() and (time.time() - SHARES.stat().st_mtime) < max_age_days * 86400:
            old = json.loads(SHARES.read_text(encoding="utf-8"))
            if old.get("shares"): return
        rows = http("https://openapi.twse.com.tw/v1/opendata/t187ap03_L")
        key = next(k for k in rows[0] if "已發行普通股數" in k)
        shares = {str(r["公司代號"]).strip(): num(r[key]) for r in rows if num(r.get(key))}
        SHARES.write_text(json.dumps({"updated": dt.datetime.now(TZ).isoformat(timespec="seconds"), "field": key, "shares": shares}, ensure_ascii=False), encoding="utf-8")
        print(f"上市發行股數 {len(shares)} 檔（欄位：{key}）")
    except Exception as e:
        print("上市發行股數更新失敗：", str(e)[:200])

def fetch_day(d):
    parts, status = {}, {}
    for key, fn in (("twse_q", twse_quotes), ("twse_i", twse_inst), ("tpex_q", tpex_quotes), ("tpex_i", tpex_inst)):
        try:
            parts[key] = fn(d); status[key] = "ok" if parts[key] else "empty"
        except Exception as e:
            parts[key] = None; status[key] = "error: " + str(e)[:160]
        time.sleep(PAUSE)
    if not parts["twse_q"] and not parts["tpex_q"]:
        return None, status  # 休市或兩邊都失敗
    quotes = {}
    for q, i in (("twse_q", "twse_i"), ("tpex_q", "tpex_i")):
        inst = parts[i] or {}
        for code, row in (parts[q] or {}).items():
            row["i"] = inst.get(code) if parts[i] else None  # 法人來源失敗 → 留空，不補 0
            quotes[code] = row
    return {"date": f"{d:%Y-%m-%d}", "fetched": dt.datetime.now(TZ).isoformat(timespec="seconds"), "status": status, "quotes": quotes}, status

def save(rec):
    DAILY.mkdir(parents=True, exist_ok=True)
    p = DAILY / f"{rec['date']}.json"
    p.write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return p

def complete(p):
    try: s = json.loads(p.read_text(encoding="utf-8"))["status"]
    except Exception: return False
    return all(v == "ok" for v in s.values())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date"); ap.add_argument("--backfill", type=int, default=0); ap.add_argument("--shares-only", action="store_true")
    a = ap.parse_args()
    update_twse_shares()
    if a.shares_only: return
    today = dt.datetime.now(TZ).date()
    if a.backfill:
        d, have, tries = today, 0, 0
        while have < a.backfill and tries < a.backfill * 2 + 20:
            tries += 1
            p = DAILY / f"{d:%Y-%m-%d}.json"
            if d.weekday() < 5:
                if p.exists() and complete(p):
                    have += 1
                else:
                    rec, st = fetch_day(d)
                    print(d, st, flush=True)
                    if rec: save(rec); have += 1
            d -= dt.timedelta(days=1)
        print(f"共有 {have} 個交易日")
        return
    d = dt.date.fromisoformat(a.date) if a.date else today
    rec, st = fetch_day(d)
    print(d, st)
    if rec: print("已存", save(rec))
    else: print("無行情（休市或來源失敗）")

if __name__ == "__main__":
    main()
