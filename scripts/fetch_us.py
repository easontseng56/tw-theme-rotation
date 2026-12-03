#!/usr/bin/env python3
"""抓美股日線（Yahoo Finance chart API，非官方資料），輸出 site/data/us_bundle.json。

每檔取最近 4 個月日線：c=還原收盤（含除權息調整，算報酬用）、ch=與前一日還原收盤差、
a=收盤價×成交量（美元成交值）。Yahoo 偶爾會限速或缺資料，缺的留空、不補 0。
2026-12-03 以瀏覽器實測 v8/finance/chart 回傳格式。
"""
import json, time, datetime as dt, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
UA = {"User-Agent": "Mozilla/5.0 (tw-theme-rotation; daily after-close research)"}
ET = dt.timezone(dt.timedelta(hours=-5))  # 只用來把時間戳轉成美東日期；交易日以 Yahoo 回傳為準

def chart(sym, tries=3):
    last = None
    for host in ("query1", "query2"):
        for i in range(tries):
            try:
                url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?range=4mo&interval=1d&includeAdjustedClose=true"
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                    j = json.loads(r.read().decode())
                res = j["chart"]["result"][0]
                return res
            except Exception as e:
                last = e; time.sleep(2 * (i + 1))
    raise RuntimeError(f"{sym}: {last}")

def parse(res):
    ts = res.get("timestamp") or []
    q = res["indicators"]["quote"][0]
    adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"]
    rows = {}
    for t, c, a, v in zip(ts, q["close"], adj, q["volume"]):
        if c is None or a is None: continue
        d = dt.datetime.fromtimestamp(t, ET).date().isoformat()
        rows[d] = (a, c * v if v is not None else None)
    return rows, res["meta"].get("longName") or res["meta"].get("shortName") or ""

def main():
    T = json.loads((SITE / "themes-us.json").read_text(encoding="utf-8"))
    codes = sorted({s["code"] for t in T["themes"] for s in t["stocks"]} | set(T["benchmarks"]))
    data, names, errors = {}, {}, {}
    for c in codes:
        try:
            data[c], names[c] = parse(chart(c))
        except Exception as e:
            errors[c] = str(e)[:120]
        time.sleep(0.6)
    # 交易日：以基準 SPY 的日期為準
    dates = sorted(data.get("SPY", {}) or {d for v in data.values() for d in v})[-80:]
    q = {}
    for c in codes:
        rows, arr, prev = data.get(c, {}), [], None
        for d in dates:
            r = rows.get(d)
            if r:
                arr.append([round(r[0], 4), None if prev is None else round(r[0] - prev, 4), round(r[1]) if r[1] else None, None])
                prev = r[0]
            else:
                arr.append(None)
        q[c] = arr
    bundle = {"generated": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds"),
              "source": "Yahoo Finance（非官方）", "dates": dates,
              "status": {d: {"yahoo": "ok"} for d in dates}, "names": names, "market": {}, "q": q,
              "unknownCodes": sorted(errors), "errors": errors}
    (SITE / "data").mkdir(parents=True, exist_ok=True)
    (SITE / "data" / "us_bundle.json").write_text(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"美股：{len(dates)} 日（最後 {dates[-1] if dates else '—'}），{len(codes) - len(errors)}/{len(codes)} 檔成功，失敗 {errors}")
    if len(errors) > len(codes) / 2:
        raise SystemExit("過半失敗，可能被 Yahoo 限速")

if __name__ == "__main__":
    main()
