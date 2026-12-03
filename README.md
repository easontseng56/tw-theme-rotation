# 台股題材輪動（盤後版）

每天收盤後用一個畫面回答三個問題：今天哪個題材強？哪些股票、哪段供應鏈在動？法人近 5 日偏買還是偏賣？

## 架構

```
GitHub Actions（週一到週五 15:20、17:50 台北時間）
  └ scripts/fetch.py        抓 TWSE MI_INDEX＋T86、TPEx 收盤行情＋三大法人 → site/data/daily/YYYY-MM-DD.json（全市場）
  └ scripts/build_bundle.py 依 site/themes.json 壓成 site/data/bundle.json（最近 45 日、只含成分股）
  └ 部署 site/ 到 GitHub Pages
```

瀏覽器不能直接向證交所要資料（跨網域 CORS 會被擋，2026-12-03 實測），所以資料一律由排程先抓好。

## 第一次設定（約 10 分鐘）

1. 在 GitHub 建一個新 repository（Private 也可以，但 Pages 免費方案需 Public；Private 要 Pro）。
2. 把這個資料夾全部上傳（網頁上「Add file → Upload files」拖進去即可）。
3. Settings → Pages → Source 選 **GitHub Actions**。
4. Settings → Actions → General → Workflow permissions 選 **Read and write permissions**。
5. Actions → 「盤後更新與部署」→ Run workflow，backfill 填 **25**（約 15 分鐘，回填 25 個交易日）。
6. 完成後 Pages 網址會出現在 workflow 的 deploy 步驟。

## 維護題材

只改 `site/themes.json`，push 後自動重建。每檔成分股欄位：

```json
{"code":"2313","role":"衛星板","tier":"核心"}
```

`tier` 填「核心／周邊／待核對」。題材層級有 `source`（出處）與 `updated`（維護日）。

## 本機執行（GitHub 被擋時的備案）

```
python scripts/fetch.py --backfill 25
python scripts/build_bundle.py
cd site && python -m http.server 8000   # 開 http://localhost:8000
```

## 測試

`python tests/test_parse.py`：用 2026-12-02 實測欄位驗證解析（漲跌符號、除息、無成交、不比價、休市、法人缺值）。

## 已知限制

- 證交所可能限制海外雲端 IP；若 Actions 抓取顯示 error，改用本機執行或台灣的主機。
- N 日漲幅未還原除權息。
- 成分股是原型的 75 組觀察樣本，tier 全為「待核對」。題材表中 2644、6806 查無官方行情，需確認代號。

## 美股版（網址加 `#us`）

- 題材：`site/themes-us.json`，依 6 張供應鏈地圖（DELL、Oracle、MU、ARM、AMD、LITE）AI 供應鏈 23 段，加上科技、金融、能源、醫療、消費、工業、原物料、通訊媒體、新興共 70 段、237 檔；`src=MM` 取自 AI 五層蛋糕主檔的 MacroMicro 清單，其餘為整理補上，皆待核對。
- 資料：`scripts/fetch_us.py` 每個美股交易日收盤後（台北時間 05:30）抓 Yahoo Finance 近 4 個月日線（非官方），輸出 `site/data/us_bundle.json`。
- 美股沒有每日法人買賣超，第 ③ 步改用「相對 SPY」（題材中位漲幅 − SPY）與「量價比」（近 20 日上漲日成交值 ÷ 下跌日成交值）。
