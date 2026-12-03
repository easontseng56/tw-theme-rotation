"""用 2026-12-02 實測回應的欄位與樣本列驗證解析邏輯（不連網）。"""
import sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import fetch

D = dt.date(2026, 12, 2)
TWSE_F = ["證券代號","證券名稱","成交股數","成交筆數","成交金額","開盤價","最高價","最低價","收盤價","漲跌(+/-)","漲跌價差","最後揭示買價","最後揭示買量","最後揭示賣價","最後揭示賣量","本益比"]
T86_F = ["證券代號","證券名稱"] + ["x"]*16 + ["三大法人買賣超股數"]
OTC_F = ["代號","名稱","收盤 ","漲跌","開盤 ","最高 ","最低","成交股數  "," 成交金額(元)"," 成交筆數 ","最後買價","最後買量<br>(張數)","最後賣價","最後賣量<br>(張數)","發行股數 ","次日漲停價 ","次日跌停價"]
INS_F = ["代號","名稱"] + ["買進股數","賣出股數","買賣超股數"]*7 + ["三大法人買賣超股數合計"]

def fake(url, data=None, retries=3):
    if "MI_INDEX" in url:
        return {"stat":"OK","tables":[{"fields":["指數"],"data":[["x"]]},{"fields":TWSE_F,"data":[
            ["2330","台積電","30,189,343","83,523","69,851,855,069","2,340.00","2,350.00","2,280.00","2,310.00","<p style= color:red>+</p>","30.00","2,305.00","109","2,310.00","351","23.51"],
            ["2303","聯電","1","1","1,000","1","1","1","50.00","<p style= color:green>-</p>","1.20","","","","",""],
            ["9999","無成交","0","0","0","--","--","--","--","<p> </p>","0.00","","","","",""],
            ["8888","不比價","1","1","1","1","1","1","10.00","<p>X</p>","0.00","","","","",""]]}]}
    if "T86" in url:
        return {"stat":"OK","fields":T86_F,"data":[["2330","台積電          "]+["0"]*16+["5,422,340"],["2303","聯電"]+["0"]*16+["-1,000"]]}
    if "afterTrading/otc" in url:
        return {"stat":"ok","date":"20261202","tables":[{"fields":OTC_F,"data":[["3105","穩懋","564.00","+27.00","563.00","590.00","552.00","50,856,000","29,372,363,000","30,397","","","","","","",""],
            ["6488","環球晶","400.00","除息","","","","","1,000,000","","","","","","","",""]]}]}
    if "insti/dailyTrade" in url:
        return {"stat":"ok","date":"20261202","tables":[{"fields":INS_F,"data":[["3105","穩懋"]+["0"]*21+["10,331,998"]]},{}]}
    raise AssertionError(url)

def test_all():
    fetch.http = fake; fetch.PAUSE = 0
    rec, st = fetch.fetch_day(D)
    q = rec["quotes"]
    assert all(v == "ok" for v in st.values()), st
    assert q["2330"] == {"n":"台積電","c":2310.0,"ch":30.0,"a":69851855069.0,"m":"上市","i":5422340.0}
    assert q["2303"]["ch"] == -1.2 and q["2303"]["i"] == -1000.0
    assert q["9999"]["c"] is None and q["9999"]["ch"] == 0.0
    assert q["8888"]["ch"] is None
    assert q["3105"]["ch"] == 27.0 and q["3105"]["a"] == 29372363000.0 and q["3105"]["i"] == 10331998.0
    assert q["6488"]["ch"] is None and q["6488"]["i"] is None  # 法人表無此檔 → 留空

def test_holiday():
    fetch.http = lambda url, data=None, retries=3: {"stat":"很抱歉，沒有符合條件的資料!"} if "twse" in url else {"stat":"ok","date":"20261129","tables":[{"data":[]}]}
    fetch.PAUSE = 0
    rec, st = fetch.fetch_day(dt.date(2026, 11, 29))
    assert rec is None and set(st.values()) == {"empty"}

if __name__ == "__main__":
    test_all(); test_holiday(); print("OK")
