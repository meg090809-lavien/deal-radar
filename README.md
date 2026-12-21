# 連鎖店優惠雷達

一個獨立的網頁，整理台灣連鎖店（速食、超市量販、便利商店、咖啡、手搖飲料、餐廳、藥妝）目前進行中的優惠，可依縣市、店家類型、店家篩選。

- **網頁**：`index.html` + `app.js`，放在 GitHub Pages，打開時只讀 `deals.json`，不會呼叫任何 AI，也不花錢。
- **自動更新**：GitHub Actions 每天台灣時間早上 6:17 執行 `scripts/update_deals.py`，用 Claude API 的網路搜尋整理優惠，結果寫回 `deals.json`。
- **店家清單**：`stores.json`，要增減店家改這個檔就好，網頁和更新程式都會讀它。

## 第一次設定（約 10 分鐘）

1. **申請 Claude API 金鑰**
   到 <https://platform.claude.com>（Claude Console，跟 claude.ai 是不同帳號）註冊、儲值，在 API Keys 頁面建立一把金鑰。
   建議在 Console 的 Limits 設定每月花費上限，避免意外超支。
2. **把金鑰放進 GitHub**
   儲存庫 → Settings → Secrets and variables → Actions → New repository secret
   名稱填 `ANTHROPIC_API_KEY`，值貼上金鑰。
3. **開啟 GitHub Pages**
   儲存庫 → Settings → Pages → Source 選 *Deploy from a branch*，Branch 選 `main`、資料夾 `/ (root)`，按 Save。
   一兩分鐘後網址會出現在同一頁，格式是 `https://<你的帳號>.github.io/<儲存庫名稱>/`。
4. **先手動跑一次更新**
   儲存庫 → Actions → 「更新優惠資料」 → Run workflow。大約 10–30 分鐘跑完，之後每天會自動執行。

## 費用

API 按用量付費，跟 Claude 訂閱（claude.ai）的額度分開計算。每次全部更新是 14 組搜尋，用預設模型 Claude Opus 5.5 時，粗估每次約 2–6 美元，實際以 Console 的用量報表為準。

想省錢可以：

- **換便宜的模型**：Settings → Secrets and variables → Actions → Variables → New repository variable，名稱 `DEALS_MODEL`，值填 `claude-sonnet-5-5`（約一半價格）或 `claude-haiku-5-5`（便宜很多，但整理品質會差一些）。
- **降低更新頻率**：把 `.github/workflows/update-deals.yml` 裡的 `cron: "17 22 * * *"` 改成 `"17 22 */2 * *"`（每兩天）或 `"17 22 * * 1,4"`（每週一、四）。

## 注意

優惠是 AI 從網路新聞與官方公告整理的，可能有遺漏或錯誤，使用前請點卡片上的「來源」確認。
