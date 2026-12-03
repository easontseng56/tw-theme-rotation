#!/usr/bin/env python3
"""把 daily/*.json 中屬於 themes.json 成分股的資料，壓成前端讀的 site/data/bundle.json（最近 45 個交易日）。"""
import json, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
KEEP = 30

def main():
    themes = json.loads((SITE / "themes.json").read_text(encoding="utf-8"))["themes"]
    codes = sorted({s["code"] for t in themes for s in t["stocks"]})
    files = sorted((SITE / "data" / "daily").glob("*.json"))[-KEEP:]
    days = [json.loads(p.read_text(encoding="utf-8")) for p in files]
    names, market, q = {}, {}, {c: [] for c in codes}
    for day in days:
        quotes = day["quotes"]
        for c in codes:
            r = quotes.get(c)
            if r:
                names[c] = r["n"]; market[c] = r["m"]
                q[c].append([r["c"], None if r["ch"] is None else round(r["ch"], 2), None if r["a"] is None else int(r["a"]), None if r.get("i") is None else int(r["i"])])
            else:
                q[c].append(None)
    missing = [c for c in codes if c not in names]
    shares = {}
    sp = SITE / "data" / "shares_twse.json"
    if sp.exists():
        shares.update(json.loads(sp.read_text(encoding="utf-8")).get("shares", {}))
    if days:
        for c, r in days[-1]["quotes"].items():
            if r.get("s"): shares[c] = r["s"]
    shares = {c: int(shares[c]) for c in codes if shares.get(c)}
    # 主要產業：每檔股票第一個出現的官方產業鏈（給「大類資金流」用）
    sector = {}
    for t in themes:
        if t.get("layer") == "chain":
            for st in t["stocks"]: sector.setdefault(st["code"], t["cat"])
    # 全市場個股成交總額（排除 00 開頭 ETF 與非 4 碼證券）
    totals = {d["date"]: int(sum(r["a"] for c, r in d["quotes"].items() if r.get("a") and len(c) == 4 and not c.startswith("00"))) for d in days}
    bundle = {
        "generated": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds"),
        "dates": [d["date"] for d in days],
        "status": {d["date"]: d["status"] for d in days},
        "names": names, "market": market, "q": q, "shares": shares, "sector": sector, "totals": totals,
        "unknownCodes": missing,  # 題材表裡、但官方行情查無的代號（可能下市、改號或打錯）
    }
    out = SITE / "data" / "bundle.json"
    out.write_text(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{out}：{len(days)} 個交易日，{len(codes)} 檔，查無代號 {missing}")

if __name__ == "__main__":
    main()
