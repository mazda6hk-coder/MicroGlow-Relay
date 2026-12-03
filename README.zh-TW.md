# MicroGlow Relay

**把第三方模型，接進 Codex 與 Claude Code。**

Windows 桌面端的本地 AI 模型閘道。Relay 監聽 `127.0.0.1:4141`，讓 Codex（OpenAI
Responses）與 Claude Code（Anthropic Messages）透過同一個本地入口使用第三方模型：
協定保真，重試與頻道切換在背後處理，不打擾正在進行的工作。

[![平台](https://img.shields.io/badge/platform-Windows%20x64-4a5a68?style=flat-square)](#平台與需求)
[![授權](https://img.shields.io/badge/license-Apache--2.0-4a5a68?style=flat-square)](LICENSE)
[![語言](https://img.shields.io/badge/interface-8%20languages-4a5a68?style=flat-square)](#介面)
[![版本](https://img.shields.io/badge/version-1.5-4a5a68?style=flat-square)](CHANGELOG.md)

[![Stars](https://img.shields.io/github/stars/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/stargazers)
[![下載量](https://img.shields.io/github/downloads/mazda6hk-coder/MicroGlow-Relay/total?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases)
[![最新版本](https://img.shields.io/github/v/release/mazda6hk-coder/MicroGlow-Relay?style=flat-square&color=6a7f93)](https://github.com/mazda6hk-coder/MicroGlow-Relay/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [Deutsch](README.de.md) · [日本語](README.ja.md) · [ไทย](README.th.md) · [Español](README.es.md) · [한국어](README.ko.md)

<img src="docs/images/social-preview-1280x640.png" alt="MicroGlow Relay — 把第三方模型，接進 Codex 與 Claude Code" width="100%">

## 為什麼是 Relay

**接入無感。** 一個開關替你寫好 Codex 與 Claude Code 的設定，寫前留備份，執行中偵測
被外部改動，退出時還原用戶端。不需要手動編輯 `~/.codex/config.toml` 或
`~/.claude/settings.json`。

**波動化解。** 回應開始前，每個頻道可重試（最多兩次；HTTP 500 最多三次）。頻道失敗後
冷卻 60 秒，只要還沒有向用戶端送出內容，Relay 會在剩餘頻道裡按權重重新選擇。已經開始
輸出的串流絕不重放。

**Trip Token。** 兩段獨立小計，像汽車上的行程 A / B。每段可選全域、Codex 或 Claude
口徑，可命名，清零後 10 秒內可撤銷；清零時自動寫入行程記錄。總里程永不清零。

## 三步上手

1. **安裝並啟動 Relay。** Windows 安裝檔會裝到 `C:\Program Files\MicroGlow Relay`，
   需要管理員權限；免安裝版可以放在任意目錄執行。
2. **加入供應商與模型。** 開啟「模型」頁，填入供應商介面位址與 API Key，再加入模型名稱。
   首次安裝沒有預設模型。
3. **開啟用戶端接入。** 在「用戶端接入」頁開啟 Codex 和/或 Claude Code，然後重新啟動
   用戶端。Relay 會寫好設定，用戶端隨即指向 `http://127.0.0.1:4141`。

請從系統匣選單結束 Relay（關閉視窗不算結束），這樣退出時才會還原用戶端設定。

## 運作原理

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/how-it-works-dark.png">
  <img alt="Codex 與 Claude Code 連接本地 Relay 閘道，由它轉換協定並轉發到雲端供應商、官方介面或本地模型" src="docs/images/how-it-works-light.png">
</picture>

**入站協定**

| 端點 | 用途 |
|---|---|
| `POST /v1/responses` | OpenAI Responses（Codex 使用） |
| `POST /v1/messages` | Anthropic Messages（Claude Code 使用） |
| `POST /v1/messages/count_tokens` | 本地估算，不請求上游 |
| `GET /v1/models` | 已設定的模型 |
| `GET /health` | 存活與版本，無需權杖 |

**上游協定：** OpenAI Chat Completions、OpenAI Responses、Anthropic Messages。
可設定 DeepSeek、智譜、Moonshot、矽基流動、Ollama、OpenAI、Anthropic 與自訂中轉。

**在要緊的地方保真：** 串流、工具呼叫（含平行）、思考／推理區塊、圖片輸入、提示快取
欄位，依上游能力透傳或轉換。`count_tokens` 是本地估算（JSON 字元數 / 4），不是
供應商的計數。

## Trip Token

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/trip-token-dark.png">
  <img alt="Trip Token A / B 兩段小計，支援全域、Codex、Claude 口徑，並有永不清零的總里程" src="docs/images/trip-token-light.png">
</picture>

- **A 與 B** 是兩段獨立小計，各自保存自己的口徑（全域 / Codex / Claude）。切換口徑
  只換視角，不重算、不丟數。
- 計時從清零後的第一筆呼叫開始，不是按下清零的瞬間。還沒有呼叫時顯示「尚未開始」。
- **清零**只清該段，10 秒內可撤銷。該段此前不為零時，清零會寫入行程記錄，包含名稱、
  口徑、起訖時間、Token、請求次數與按模型拆分。
- **總里程永不清零。** 它是自安裝以來的累計，不受 A / B 清零影響。

截圖中的數字均為示範資料。

## 隱私與安全

- **不需要帳號。** Relay 在本機執行，設定與使用資料留在本機。
- **憑證。** Relay 自身設定裡的 API Key 與本地存取權杖使用 Windows DPAPI 加密。
  為了讓 Codex 與 Claude Code 連上，本地存取權杖會以明文寫入這兩個用戶端自己的設定
  檔——它們的格式要求字面權杖。
- **請求與回覆正文不保存。** 本地使用日誌只記錄中繼資料：時間、供應商、模型、狀態、
  耗時、輸入／輸出與快取 Token 數、頻道序號，以及去識別化並截斷到 800 字元的上游錯誤摘錄。
- **推理文字會短期快取**，最長 7 天、最多 2000 筆，用於工具呼叫輪次的多輪續接。快取的
  是推理內容，不是對話其餘部分。
- **本地存取。** 閘道只綁定 `127.0.0.1`；除 `/health` 外所有端點都要求
  `Authorization: Bearer <token>`，並拒絕攜帶 `Origin` 標頭的要求。
- **匿名統計預設關閉、需明確同意。** 同意後，正常退出時每天上傳一次聚合批次。批次
  只含按供應商／模型的計數與 Token 彙總，不含提示詞、回覆、介面位址、檔案或金鑰。
  用戶端不傳送 IP 欄位，也不傳送國家代碼。網路連線必然向接收端暴露來源位址；遙測
  服務端僅用它瞬時推斷國家，不把原始 IP 作為統計欄位保存。
- **自動檢查更新預設開啟。** 啟動後不久檢查一次，此後每個本地日曆日最多一次，先請求
  GitHub 發佈介面，失敗時回退官網清單。更新請求不帶安裝識別碼、模型設定、憑證、會話
  內容或使用統計。新版本會自動下載並校驗，安裝始終需要你操作。更新檢查與統計授權
  相互獨立。
- **安裝檔未做程式碼簽章。** Windows 可能顯示 SmartScreen 提示，請核對隨版本發佈的
  SHA-256。

全文：[隱私政策](docs/PRIVACY-POLICY.md)、[使用者協議](docs/USER-AGREEMENT.md)。

## 平台與需求

- **Windows x64。** 安裝檔為 64 位元、需要管理員權限，安裝到
  `C:\Program Files\MicroGlow Relay`。程式使用 Qt 6.11，要求 Windows 10 或更高版本。
- **8 種介面語言：** 简体中文、繁體中文、English、Deutsch、日本語、ไทย、Español、
  한국어。安裝精靈本身只有英文與簡體中文。
- **8 組皮膚：** 春、夏、秋、冬 × 晝夜。預設春·晝。
- **Linux（預覽版）。** 每個 Release 同時提供 `.deb` 與獨立 ELF 建置。它們是預覽版：
  尚未完成與 Windows 同等的回歸測試，且需要解鎖系統金鑰環（Secret Service）才能保存
  API Key。本儲存庫發佈的原始碼是 Windows 應用；Linux 建置來自另一份尚未公開的原始碼樹。

## 從原始碼建置

需求：Windows，Python 3.11 或更高。

```powershell
python -m venv work\venv
work\venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-app.txt
work\venv\Scripts\python.exe runapp.py
```

煙霧測試、單元測試與打包：

```powershell
work\venv\Scripts\python.exe runapp.py --smoke-test --data-dir work\smoke-data
work\venv\Scripts\python.exe -m unittest discover -s tests -v
.\build-app.ps1
```

`build-app.ps1` 用 PyInstaller onefile 打包，檔名取自 `src/storage.py` 的
`VERSION`（唯一版本來源）。`build-installer.ps1` 需要 Inno Setup 6。

注意：`test_ui3.py` 裡有幾條過期斷言，可能讓全量建置流程中斷；這是已知問題，
與你改動的程式碼無關。

## 常見問題

**Relay 提供模型或 API Key 嗎？**
不提供。模型來自你自己的供應商帳號或本地模型。

**需要帳號或訂閱嗎？**
Relay 本身沒有帳號。它連接你設定的介面，使用這些服務仍受其各自條款約束。

**首次啟動為什麼沒有模型？**
沒有預設。請在「模型」頁至少加入一個供應商與模型。

**請求失敗要查什麼？**
介面位址、API Key、餘額與模型名稱。用於 Claude Code 的入口，Base URL 要填主機根位址，
不要帶 `/v1`。

**資料在哪裡？**
安裝版在 `%LOCALAPPDATA%\MicroGlow Relay\data`；原始碼執行使用專案內 `data`，
可用 `--data-dir` 指定。

**Windows 為什麼提示安裝檔有風險？**
尚未程式碼簽章。請核對發佈的校驗值。

**支援 Linux 嗎？**
每個 Release 提供預覽版 `.deb` 與 ELF 建置，但尚未達到 Windows 的回歸標準，
且需要解鎖 Secret Service 金鑰環。此處公開的是 Windows 原始碼，Linux 原始碼樹尚未進入本儲存庫。

## 路線圖

以下均為計畫，尚未發佈；寫在這裡是為了不讓計畫被誤當成功能：

- 跨模型會話續接。
- Linux 回歸測試，並將 Linux 原始碼樹納入本儲存庫。
- 安裝檔程式碼簽章。
- LGPL 打包方式的複核（見 `THIRD_PARTY_NOTICES.md`）。

## 授權、商標與素材

- 原始碼：**Apache License 2.0** —— [LICENSE](LICENSE)、[NOTICE](NOTICE)。
- 四季插畫、皮膚美術、圖示與宣傳圖：**CC BY-NC-ND 4.0**，與程式碼分開授權 ——
  [ARTWORK-LICENSE.md](ARTWORK-LICENSE.md)。
- 名稱與 Logo 不在授權範圍內 —— [TRADEMARKS.md](TRADEMARKS.md)。
- 第三方元件：[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

MicroGlow Relay 是獨立專案，與 OpenAI、Anthropic 無隸屬、背書或贊助關係。
「Codex」與「Claude Code」僅用於說明用戶端相容性，未使用其官方 Logo。

## 聯絡方式

- 支援：<support@microglow.com.cn>
- 隱私：<privacy@microglow.com.cn>
- 安全：<security@microglow.com.cn>（見 [SECURITY.md](SECURITY.md)）
- 官網：<https://www.microglow.com.cn/relay>

[English](README.md) · [简体中文](README.zh-CN.md) · **繁體中文** · [Deutsch](README.de.md) · [日本語](README.ja.md) · [ไทย](README.th.md) · [Español](README.es.md) · [한국어](README.ko.md)
