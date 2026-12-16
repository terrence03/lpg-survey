# 家用液化石油氣供氣定型化契約宣導問卷（輕量版）

原 Streamlit 版問卷網站的輕量化重寫。流程、題目、跳題規則、必填規則與寫入 Google Sheets 的欄位格式都和原版相同。

- **前端**：`public/` 內的純 HTML／CSS／JS，沒有建置步驟。題目與跳題規則全部在 `public/questions.json`。
- **後端**：`server/` 內的 Starlette（FastAPI 的底層框架），負責提供靜態檔，以及兩支 API：
  - `POST /api/checkin`：寫一筆打卡紀錄 `[timestamp, sid]`
  - `POST /api/survey`：檢查必填後寫一筆問卷紀錄（欄位順序同原版 `SURVEY_HEADERS`）
  - 寫入 Sheets 失敗時，退回寫本機 `output/*.csv`，並把該列內容記錄到 log
- 直接相依套件只有 4 個（starlette、uvicorn、google-auth、urllib3），而且全部是純 Python，沒有編譯過的 DLL。這樣伺服器上的防毒軟體或應用程式控管不會擋下載入。

## 和原版的差異

| 項目 | 原版 | 輕量版 |
|---|---|---|
| 問卷版面 | 一頁捲到底 | 分 5 步（影片 → 小測驗 → 基本資料 → 瓦斯與契約 → 資訊管道），頂部進度條，底部固定按鈕 |
| 重新整理 | 答案消失、跳回首頁 | 答案暫存在手機瀏覽器，重新整理後回到原步驟 |
| 手機返回鍵 | 離開問卷 | 回到上一步 |
| 「填問卷」的打卡紀錄 | 未寫入（程式被註解） | 會寫入一筆 |
| 網路中斷 | 顯示錯誤 | 先暫存在手機，恢復連線後自動補送 |
| YouTube 影片 | 直接載入播放器 | 先顯示縮圖，點了才載入 |
| 完成圖 | PNG 1.1 MB | WebP 約 110 KB |

驗證規則**刻意維持原版**，包括以下幾點：
- 5.1 只有選「完全不瞭解」時才必填。
- 7 題同時勾「網路社群」和「戶外廣告」時，只檢查 7.1。
- 「其他」的文字框不必填。
- 性別「其他」的說明文字，原版就沒有寫進試算表欄位，這裡也一樣。

## 本機執行

```bash
pip install -r requirements.txt
uvicorn server.main:app --reload --port 8080
# 開 http://localhost:8080
```

沒有設定試算表時，資料會寫到 `output/checkin.csv` 和 `output/survey.csv`。

### 設定 Google Sheets

1. 複製 `deploy/credentials.example.toml` 到 `config/credentials.toml`，在 `[spreadsheet]` 填好 `check_in` 和 `response` 兩個試算表 ID。從舊版移轉時，保留這一段並移除整個 `[gcp_service_account]` 區段。
2. 將 Google Cloud 下載的服務帳戶 JSON 原檔複製到 `config/gcp/`，可保留原檔名。資料夾內只放一份 JSON。整個 `config/` 已由 Git 忽略，請勿將金鑰放進 `public/` 或 `iis/`。
3. 在兩張試算表中，將編輯權限授予 JSON 的 `client_email`。

設定 `SECRETS_FILE` 時，程式會在指定 TOML 旁的 `gcp/` 尋找金鑰。JSON 優先於舊版 TOML 內的金鑰。沒有指定設定檔且預設 TOML 不存在時，仍支援 `.streamlit/secrets.toml`。沒有 TOML 時可用環境變數 `SPREADSHEET_CHECKIN`、`SPREADSHEET_RESPONSE` 和選填的 `GCP_SERVICE_ACCOUNT_JSON`。啟動後首次寫入若沒有提供金鑰，程式會使用環境預設身分，例如 Cloud Run 的服務帳戶。

### 日後更換金鑰

將新 JSON 複製到 `config/gcp/` 覆蓋舊檔。可直接沿用舊檔名，避免同時留下兩份 JSON。下一次寫入就會使用新金鑰，無須重啟 IIS。若更改 TOML 或環境變數，仍需重啟後端。更換服務帳戶時，記得先分享兩張試算表給新帳戶。

如果有多份 JSON、金鑰無效，或運作中移除了已載入的 JSON，寫入會改存本機 CSV。換完請實際打卡並送出測試問卷，確認兩張試算表皆有新增紀錄。若沒有，檢查 `output/logs/` 和 `output/*.csv`，備援資料不會自動補送。

## 部署到 Windows Server（IIS 子路徑，例如 https://lpg.org.tw/lpg-survey/）

IIS 負責網域和 HTTPS。微軟官方外掛 **HttpPlatformHandler** 會自動啟動問卷程式（uvicorn），把 `/lpg-survey/` 的請求轉給它，程式當掉時也會自動重啟。不需要另外安裝 NSSM、URL Rewrite 或 ARR。

```
瀏覽器 ─ https://lpg.org.tw/lpg-survey/ ─▶ IIS ─(HttpPlatformHandler)─▶ uvicorn（127.0.0.1，IIS 專屬低權限帳戶）
```

### 1. 安裝需要的軟體（一次性）

- [Python 3.13 for Windows](https://www.python.org/downloads/windows/)：按「Customize installation」，勾選 py launcher，並勾選「Install Python 3.13 for all users」。
- [HttpPlatformHandler v1.2](https://www.iis.net/downloads/microsoft/httpplatformhandler)：選 x64 版，下載後點兩下安裝。

### 2. 放程式並執行安裝腳本

1. 把這個 repo 放到伺服器上，例如 `D:\apps\lpg-survey`，可以用 `git clone` 或下載 ZIP 解壓縮。
2. 依上方步驟準備 `D:\apps\lpg-survey\config\credentials.toml`，將金鑰 JSON 複製到 `D:\apps\lpg-survey\config\gcp\`。
3. 以系統管理員身分開 PowerShell，執行：

```powershell
cd D:\apps\lpg-survey
Set-ExecutionPolicy -Scope Process Bypass
.\deploy\windows\setup.ps1 -Site "lpg.org.tw"
```

`-Site` 填 IIS 管理員左側看到的網站名稱。腳本會自動完成以下步驟：
- 把套件裝進 `.venv`。
- 產生 `iis\web.config`。
- 建立專屬的應用程式集區。
- 設定資料夾權限。
- 在網站下建立 `/lpg-survey`。

完成後，用手機開 https://lpg.org.tw/lpg-survey/ 測試。少打結尾的 `/` 也會自動補上。

腳本預設用以下方式和系統隔開：
- 套件裝在專案內的 `.venv`。
- 程式以 IIS 專屬低權限帳戶 `IIS AppPool\lpg-survey` 執行，只能讀取專案資料夾、寫入 `output\`。
- `config\` 授予系統管理員和 SYSTEM 完全控制權，應用程式集區帳戶只有讀取權。
- 程式只監聽 `127.0.0.1`。

### 記錄檔與資料

- 程式記錄在 `output\logs\`。
- 寫入 Sheets 失敗時，備援資料存在 `output\checkin.csv` 和 `output\survey.csv`。

### 更新程式

拉新版程式（`git pull` 或覆蓋檔案）後，重跑一次 `.\deploy\windows\setup.ps1 -Site "lpg.org.tw"` 即可。腳本可以重複執行，不會重複建立。

## 部署到 Google Cloud Run（另一個選項）

建議使用台灣機房（`asia-east1`），並直接讓 Cloud Run 以原本那個服務帳戶的身分執行。這樣就不需要上傳金鑰檔。

### 一次性準備

1. 到 [Google Cloud Console](https://console.cloud.google.com/) 選擇原本服務帳戶所在的專案，或新建一個專案。
2. 建立帳單帳戶並連結專案（需要信用卡）。這個流量在免費額度內，但建議到「帳單 → 預算與快訊」設一個例如 NT$100 的預算警示。
3. 安裝 [gcloud CLI](https://cloud.google.com/sdk/docs/install)，然後執行：

```bash
gcloud auth login
gcloud config set project <專案ID>
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com sheets.googleapis.com
```

4. 確認兩張試算表都已經分享給服務帳戶的 email，並給予「編輯者」權限。原版已經設定過的話就不用再改。

### 部署 / 更新

在專案根目錄執行：

```bash
gcloud run deploy lpg-survey \
  --source . \
  --region asia-east1 \
  --allow-unauthenticated \
  --service-account <服務帳戶email> \
  --set-env-vars SPREADSHEET_CHECKIN=<打卡試算表ID>,SPREADSHEET_RESPONSE=<問卷試算表ID> \
  --memory 256Mi --cpu 1 \
  --min-instances 0 --max-instances 3
```

完成後會顯示一個 `https://lpg-survey-xxxx.asia-east1.run.app` 網址，可以拿這個網址做 QR Code。之後每次更新，都是重新執行同一行指令。

如果出現 `iam.serviceAccounts.actAs` 權限錯誤，請給部署者帳號加上該服務帳戶的「服務帳戶使用者」角色。

### 費用與冷啟動

- 免費額度每月 200 萬次請求、18 萬 vCPU 秒，宣導活動的量遠低於這個數字。
- 對外流量在亞洲區不在免費額度內。每位民眾大約 0.3 MB（主要是圖片），1,000 人約 0.3 GB，費用以美分計。
- 閒置時會自動關機，下一位民眾開啟時要多等約 1–2 秒。首頁開啟時就會先喚醒後端，等民眾送出問卷時通常已經就緒。
- 如果活動當天想完全避免等待，可以改成 `--min-instances 1`，但這會產生少量費用，活動結束後要改回 `0`。
- Cloud Run 的磁碟是暫時的。萬一寫入 Sheets 失敗，CSV 檔會在機器重啟後消失，但每一列內容都會寫進 Cloud Logging，可以到 Cloud Run → 記錄 搜尋 `Sheets append failed` 找回。

## 修改題目

編輯 `public/questions.json` 即可：

- 文字、選項：直接改 `question`、`options`。
- 跳題：`show` 可以是 `{"q": "題目", "eq": "1"}`（等於）、`{"q": ..., "in": ["3","4"]}`（屬於其中之一）或 `{"q": ..., "has": "7"}`（複選有勾），`parent` 決定子題顯示在哪一題的卡片內。
- 分步：`steps` 陣列。

注意：必填規則寫在 `public/app.js` 的 `RULES` 和 `server/survey.py` 的 `is_complete()`，兩邊要一起改。新增欄位時，也要更新 `server/survey.py` 的 `SURVEY_HEADERS` 和試算表的標題列。

如果手上有改過的舊版 `questions.toml`，可以用 `python scripts/toml_to_json.py questions.toml` 把題目文字同步進來。
