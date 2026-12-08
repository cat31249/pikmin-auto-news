# 皮克敏活動情報站（自動更新版）

每天自動抓 Pikmin Bloom 官方新聞，產生 `docs/index.html`，用 GitHub Pages 免費公開。

## 設定（約 5 分鐘）
1. 在 GitHub 建一個新 repo，把這個資料夾的所有檔案上傳（包含隱藏的 `.github` 資料夾）。
2. Settings → Pages → Source 選「Deploy from a branch」，Branch 選 `main`、資料夾選 `/docs`。
3. Actions 頁籤 → `update-events` → Run workflow，先手動跑一次。之後每天台北時間 09:00 自動執行。
4. 網址會是 `https://<你的帳號>.github.io/<repo 名>/`。

## 檔案
- `update_events.py`：抓官方新聞、解析日期、下載 Google My Maps 的 KML 取得特殊地點座標。
- `events.manual.json`：手動資料（目前是我整理的 16 筆）。有 `replaces` 欄位的，會取代同 slug 的自動抓取結果；想改用自動抓的，刪掉那筆即可。
- `data/scraped.json`：自動抓到的快取，網站暫時失敗時仍會保留舊資料。
- `template.html`：頁面樣板。

## 限制（請先看過）
- 這支程式我沒辦法連上官方網站實測，只用假資料驗證過日期、KML 解析與頁面產生。第一次跑完請看 Actions 的 log 和網頁，確認有抓到東西。
- 如果 log 顯示「沒抓到任何文章連結」，代表新聞列表是 JS 動態載入，請把新文章的 slug（網址最後一段，如 `jan27-communityday`）加進 `update_events.py` 的 `EXTRA_SLUGS`。
- 日期是用英文頁面的文字比對出來的，格式特殊的公告可能抓錯或被略過（log 會寫「略過」），這類活動請加進 `events.manual.json`。
- 巨大蘑菇、商店票券這類沒有獨立公告的資訊，要靠手動資料。
