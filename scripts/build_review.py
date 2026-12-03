#!/usr/bin/env python3
"""產生 site/data/review.json：給每日報告讀的「今日族群摘要」，算法與網站相同（近 5 日）。

內容：① 大類資金流流入／流出前 3、② 市場題材三訊號（套用「① 和 ② 矛盾時跟大方向」規則）、
◆ 價強法人賣、近 5 日中位漲幅前 5、③ 缺口偵測（近 5 日出現天數）、美股三訊號與前 5。
"""
import json, statistics as st, datetime as dt
from collections import Counter
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
N = 5  # SOP 用近 5 日
RULE = dict(breadth=0.6, heat=1.5, flow_out=-1.0)

def med(v):
    v = [x for x in v if x is not None]
    return st.median(v) if v else None

def load_tw():
    b = json.loads((SITE / "data" / "bundle.json").read_text(encoding="utf-8"))
    dates = b["dates"]
    day = lambda k, c: (lambda r: None if not r or not r[0] else {"c": r[0], "ch": r[1], "a": r[2], "i": r[3]})(b["q"].get(c, [None] * len(dates))[k])
    return b, dates, day

def stock_metrics(b, dates, day, code, flow_idx, n=N, k_end=None):
    K = len(dates) - 1 if k_end is None else k_end
    a, p = day(K, code), (day(K - n, code) if K - n >= 0 else None)
    pct = (a["c"] / p["c"] - 1) * 100 if a and p else None
    prev = [day(K - j, code) for j in range(1, 21)] if K >= 20 else []
    avg = sum(x["a"] for x in prev) / 20 if len(prev) == 20 and all(x and x["a"] for x in prev) else None
    f = [day(k, code) for k in flow_idx]
    ok = len(f) == 5 and all(x and x["i"] is not None and x["a"] is not None for x in f)
    return {"code": code, "name": b["names"].get(code, code), "pct": pct, "amt": a["a"] if a else None, "avg": avg,
            "net": sum(x["c"] * x["i"] for x in f) if ok else None, "famt": sum(x["a"] for x in f) if ok else None}

def theme_row(t, ms):
    s = [ms[x["code"]] for x in t["stocks"] if x["code"] in ms]
    v = [x for x in s if x["pct"] is not None]
    comp = [x for x in s if x["avg"] and x["amt"] is not None]
    fl = [x for x in s if x["net"] is not None]
    net = sum(x["net"] for x in fl) if fl else None
    fa = sum(x["famt"] for x in fl) if fl else None
    v.sort(key=lambda x: -x["pct"])
    return {"name": t["name"], "cat": t["cat"], "n": len(t["stocks"]), "valid": len(v), "few": len(v) < 3,
            "median": med([x["pct"] for x in v]), "up": sum(x["pct"] > 0 for x in v),
            "breadth": (sum(x["pct"] > 0 for x in v) / len(v)) if v else None,
            "heat": (sum(x["amt"] for x in comp) / sum(x["avg"] for x in comp)) if comp else None,
            "net_e8": None if net is None else round(net / 1e8, 2), "share_pct": None if not fa else round(net / fa * 100, 1),
            "leaders": [x["name"] for x in v[:3]], "codes": [x["code"] for x in s]}

def r2(x, n=2): return None if x is None else round(x, n)

def tw_review():
    b, dates, day = load_tw()
    T = json.loads((SITE / "themes.json").read_text(encoding="utf-8"))["themes"]
    con = [t for t in T if t.get("layer", "concept") == "concept"]
    status = b["status"]
    flow_idx = [k for k, d in enumerate(dates) if status.get(d, {}).get("twse_i") == "ok" and status.get(d, {}).get("tpex_i") == "ok"][-5:]
    codes = set(b["sector"]) | {s["code"] for t in con for s in t["stocks"]}
    ms = {c: stock_metrics(b, dates, day, c, flow_idx) for c in codes if c in b["q"]}
    # ① 大類資金流
    SEC, TOT = b["sector"], b["totals"]
    bysec = {}
    for c, s in SEC.items(): bysec.setdefault(s, []).append(c)
    def share(s, k):
        t = TOT.get(dates[k]);
        return None if not t else sum((day(k, c) or {}).get("a") or 0 for c in bysec[s]) / t * 100
    K = len(dates) - 1
    flows = []
    for s, cs in bysec.items():
        now = share(s, K); base = [share(s, K - j) for j in range(1, 6) if K - j >= 0]
        base = [x for x in base if x is not None]
        if now is None or not base: continue
        v = [ms[c]["pct"] for c in cs if c in ms and ms[c]["pct"] is not None]
        fl = [ms[c]["net"] for c in cs if c in ms and ms[c]["net"] is not None]
        flows.append({"sector": s, "share_pct": r2(now, 1), "delta_pt": r2(now - sum(base) / len(base)), "median_5d": r2(med(v)),
                      "net_5d_e8": r2(sum(fl) / 1e8) if fl else None})
    flows.sort(key=lambda x: -x["delta_pt"])
    dsec = {f["sector"]: f["delta_pt"] for f in flows}
    # ② 市場題材
    rows = [theme_row(t, ms) for t in con]
    pool = [r for r in rows if r["median"] is not None and not r["few"]]
    top_n = max(8, round(len(pool) * 0.15))
    top = {r["name"] for r in sorted(pool, key=lambda r: -r["median"])[:top_n]}
    heat_ok = any(r["heat"] is not None for r in rows)
    def main_sector(r):
        cnt = Counter()
        for c in r["codes"]:
            if c in SEC and ms.get(c, {}).get("amt"): cnt[SEC[c]] += ms[c]["amt"]
        return cnt.most_common(1)[0][0] if cnt else None
    def brief(r, extra=None):
        d = {"theme": r["name"], "cat": r["cat"], "median_5d": r2(r["median"]), "up_valid": f'{r["up"]}/{r["valid"]}', "heat": r2(r["heat"]),
             "net_5d_e8": r["net_e8"], "share_pct": r["share_pct"], "leaders": r["leaders"]}
        if extra: d.update(extra)
        return d
    signals = []
    for r in sorted(pool, key=lambda r: -r["median"]):
        if r["name"] in top and r["median"] > 0 and r["breadth"] >= RULE["breadth"] and (not heat_ok or (r["heat"] or 0) >= RULE["heat"]) and (r["net_e8"] or 0) > 0:
            sec = main_sector(r); dl = dsec.get(sec)
            signals.append(brief(r, {"sector": sec, "sector_delta_pt": dl, "status": "觀察（大產業資金流出，跟大方向）" if dl is not None and dl < RULE["flow_out"] else "候選"}))
    diverge = [brief(r) for r in sorted(pool, key=lambda r: -r["median"]) if r["median"] > 0 and r["net_e8"] is not None and r["net_e8"] < 0][:5]
    top5 = [brief(r) for r in sorted(pool, key=lambda r: -r["median"])[:5]]
    # ③ 缺口：近 5 日每天的「未收錄放量上漲前 20」，統計出現天數
    con_codes = {s["code"] for t in con for s in t["stocks"]}
    appear = Counter(); last = {}
    for back in range(5):
        k = K - back
        if k < 1: break
        cand = []
        for c in SEC:
            if c in con_codes: continue
            a, p = day(k, c), day(k - 1, c)
            if a and p and a["a"] and a["c"] > p["c"]: cand.append((a["a"], c))
        for _, c in sorted(cand, reverse=True)[:20]:
            appear[c] += 1
            if back == 0: last[c] = True
    gaps = [{"code": c, "name": b["names"].get(c, c), "sector": SEC.get(c), "days_in_5": n, "today": c in last,
             "pct_5d": r2(ms[c]["pct"]) if c in ms else None} for c, n in appear.most_common() if n >= 2][:10]
    return {"date": dates[-1], "inst_through": dates[flow_idx[-1]] if flow_idx else None,
            "sources_today": status.get(dates[-1], {}), "themes": len(con),
            "flow_in_top3": flows[:3], "flow_out_top3": flows[-3:][::-1],
            "signals_5d": signals, "signal_rule": f"中位漲幅前 {top_n} 名且>0、上漲比例≥60%、成交放大≥1.5×、近5日法人淨買；所屬大產業占比變化<-1pt 時只列觀察",
            "diverge_price_up_inst_sell": diverge, "top5_median_5d": top5, "gaps_repeating": gaps}

def us_review():
    p = SITE / "data" / "us_bundle.json"
    if not p.exists(): return None
    b = json.loads(p.read_text(encoding="utf-8"))
    T = json.loads((SITE / "themes-us.json").read_text(encoding="utf-8"))["themes"]
    dates = b["dates"]; K = len(dates) - 1
    def row(c, k): r = b["q"].get(c, [None] * len(dates))[k]; return r if r and r[0] else None
    def pct(c):
        a, p0 = row(c, K), row(c, K - N)
        return (a[0] / p0[0] - 1) * 100 if a and p0 else None
    spy = pct("SPY")
    out = []
    for t in T:
        cs = [s["code"] for s in t["stocks"]]
        v = [(c, pct(c)) for c in cs]; v = [(c, x) for c, x in v if x is not None]
        if len(v) < 3: continue
        m = med([x for _, x in v]); up = sum(x > 0 for _, x in v)
        comp = []; upv = dnv = 0; fv = 0
        for c in cs:
            L = [row(c, K - j) for j in range(0, 21)]
            if all(L) and all(x[2] for x in L): comp.append((L[0][2], sum(x[2] for x in L[1:]) / 20))
            L20 = [row(c, K - j) for j in range(0, 20)]
            if all(L20) and all(x[1] is not None and x[2] for x in L20):
                fv += 1; upv += sum(x[2] for x in L20 if x[1] > 0); dnv += sum(x[2] for x in L20 if x[1] < 0)
        heat = sum(a for a, _ in comp) / sum(b_ for _, b_ in comp) if comp else None
        ratio = upv / dnv if fv and dnv else None
        names = {s["code"]: s.get("name", s["code"]) for s in t["stocks"]}
        out.append({"theme": t["name"], "cat": t["cat"], "median_5d": r2(m), "up_valid": f"{up}/{len(v)}", "heat": r2(heat),
                    "vs_spy_pt": r2(m - spy) if spy is not None else None, "updown_ratio_20d": r2(ratio),
                    "leaders": [names[c] for c, _ in sorted(v, key=lambda x: -x[1])[:3]], "_b": up / len(v)})
    pool = sorted(out, key=lambda r: -r["median_5d"]); top_n = max(8, round(len(pool) * 0.15)); top = {r["theme"] for r in pool[:top_n]}
    sig = [r for r in pool if r["theme"] in top and r["median_5d"] > 0 and r["_b"] >= 0.6 and (r["heat"] or 0) >= 1.5 and (r["vs_spy_pt"] or 0) > 0 and (r["updown_ratio_20d"] or 0) > 1]
    clean = lambda L: [{k: v for k, v in r.items() if k != "_b"} for r in L]
    return {"date": dates[-1], "spy_5d": r2(spy), "signals_5d": clean(sig), "top5_median_5d": clean(pool[:5])}

def main():
    rv = {"generated": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="seconds"),
          "site": "https://easontseng56.github.io/tw-theme-rotation/", "note": "族群研究整理，不是投資建議；決定欄由 Eason 自己判斷。",
          "tw": tw_review(), "us": us_review()}
    (SITE / "data" / "review.json").write_text(json.dumps(rv, ensure_ascii=False, indent=1), encoding="utf-8")
    tw = rv["tw"]
    print("review.json", tw["date"], "三訊號", [(s["theme"], s["status"]) for s in tw["signals_5d"]], "缺口", [g["name"] for g in tw["gaps_repeating"]])

if __name__ == "__main__":
    main()
