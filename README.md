# Sticky Calendar Note（桌面便利貼小工具）

無邊框淺黃色桌面便利貼小工具，透過 Google Calendar API（唯讀）抓取當日指定時段與全天事件，支援拖曳移動、釘選最上層（持久化於 `config.json`），以及本地端勾選完成狀態（`checked_state.json`，不回寫 Google 日曆）。

## Python 版本需求

- **建議版本**：**Python 3.9+**（程式使用 `zoneinfo` 與 `from __future__ import annotations`）
- **實測環境備註**：Ubuntu 虛擬機曾以 Python 3.9.5 `.venv` 驗證可啟動；若使用 `google-auth` / `google-api-core` 舊版套件可能出現 `FutureWarning`（提醒 Python 3.9 已過 EOL），可於啟動時加上 `-W ignore::FutureWarning`。
- **GUI 依賴**：需具備 `tkinter`（Linux 需額外安裝系統 Tk 套件）。

## 專案目錄結構

```text
sticky_calendar/
├── README.md
├── config.json          # 外觀、時區、同步間隔、釘選狀態設定
├── credentials.json     # Google Cloud OAuth 桌面應用程式憑證（需自行放入）
├── sticky_note.py       # 主程式
├── token.json           # 首次授權後自動產生
└── checked_state.json   # 本地勾選紀錄（自動產生）
```
## Google Calendar API 憑證設定

1. 前往 Google Cloud Console 建立專案並啟用 **Google Calendar API**。
2. 設定 **OAuth 同意畫面**（測試階段請將測試帳號加入 **Test users**）。
3. 建立 **OAuth 用戶端 ID**（應用程式類型選 **桌面應用程式**），下載 JSON 後重新命名為 `credentials.json` 放入專案目錄。
4. 若使用企業／組織帳號遇到 `403: access_denied`，通常為組織政策或測試名單限制；可改用個人帳號測試，或將組織日曆設為唯讀共用後於 `config.json` 填入對應 `calendar_id`。

## 安裝與啟動（venv）

### Ubuntu / Linux

```bash
cd ~/work/test/sticky_calendar

# 若尚未安裝 venv 或 tkinter
sudo apt update
sudo apt install -y python3.9-venv python3-tk

# 建立並啟用虛擬環境
python3.9 -m venv .venv
source .venv/bin/activate

# 安裝依賴套件
python -m pip install --upgrade pip
pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib

# 啟動便利貼（建議搭配抑制 FutureWarning）
python -W ignore::FutureWarning sticky_note.py

# 離開虛擬環境：
deactivate

```

### Windows (PowerShell)

```powershell
cd C:\path\to\sticky_calendar

# 建立並啟用虛擬環境（需已安裝 Python 3.9+ 且勾選 tcl/tk）
py -3.9 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 安裝依賴套件
python -m pip install --upgrade pip
pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib

# 啟動便利貼（背景執行可改用 pythonw）
pythonw -W ignore::FutureWarning sticky_note.py

```

> 若 PowerShell 阻擋啟用腳本，可改用命令提示字元（`cmd`）執行 `.\.venv\Scripts\activate.bat`，或先在 PowerShell 執行 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`。

## `config.json` 範例

```json
{
  "calendar_id": "primary",
  "timezone": "Asia/Taipei",
  "refresh_minutes": 15,
  "always_on_top": false,
  "width": 320,
  "height": 400,
  "pos_x": 1200,
  "pos_y": 120,
  "bg_color": "#FFF59D",
  "header_color": "#FBC02D",
  "text_color": "#212121",
  "done_color": "#757575",
  "font_family": "Noto Sans CJK TC"
}

```

## 常見問題與注意事項

* **X11 / VirtualBox `BadLength (RenderAddGlyphs)`**：部分 X11 渲染路徑對彩色 emoji 字型較敏感，按鈕與空狀態文字建議維持純文字或簡單符號（例如 `Pin` / `^`、`↻`、`✕`），避免使用彩色 emoji。
* **視窗超出螢幕**：若啟動後看不到便利貼，可調小 `pos_x` 與 `pos_y`（例如 `100`、`100`）。
* **字型差異**：Windows 可將 `font_family` 改為 `Microsoft JhengHei UI`；Ubuntu 可使用 `Noto Sans CJK TC` 或系統已安裝的中文字型。
* **重新授權**：更換 `credentials.json` 或權限範圍後，刪除 `token.json` 再重新執行即可觸發瀏覽器登入。
