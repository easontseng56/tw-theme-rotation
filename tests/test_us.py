"""用 2026-12-03 實測的 Yahoo chart 回傳結構驗證 fetch_us.parse（不連網）。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch_us
res = {"meta": {"symbol": "MU", "longName": "Micron Technology, Inc."},
       "timestamp": [1796049000, 1796135400, 1796221800],  # 11/30、12/01、12/02 美東 09:30
       "indicators": {"quote": [{"close": [700.0, None, 719.51], "volume": [1000, 2000, 3000]}],
                      "adjclose": [{"adjclose": [699.0, None, 719.51]}]}}
rows, name = fetch_us.parse(res)
assert name == "Micron Technology, Inc."
assert list(rows) == ["2026-11-30", "2026-12-02"], rows
assert rows["2026-11-30"] == (699.0, 700000.0)
print("OK")
