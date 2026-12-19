# 日用品定期補貨 AI 助手

一個用 GitHub 工作流程（GitHub Actions + Issues）運作的定期補貨程式：
它會預測日用品還能用幾天，在快用完時產生訂購建議，並開一個 GitHub
Issue 讓你確認。**它不會自動付款或下單**，確認後才接商店 API 訂購。

## 運作邏輯（GitHub 邏輯）

```text
config/items.json（庫存與用量設定，像程式碼一樣版控）
        │
        ▼
GitHub Actions 每週一 09:00（台北時間）自動執行
        │
        ▼
AI 預測：指數平滑近期用量 + 基準用量 → 預估可用天數
        │
        ├── 不需要補貨 → 只保存檢查結果（Artifact）
        └── 需要補貨 → 開 GitHub Issue 列出建議品項、數量與預估金額
                            │
                            ▼
                      你確認後，才接商店 API 下單
```

- **設定即程式碼**：品項、庫存、用量、預算都在 `config/items.json`，
  修改時可以開 Pull Request 留下紀錄。
- **排程**：`.github/workflows/weekly-reorder-check.yml` 用 cron 定期執行，
  也能在 Actions 頁面手動觸發（`workflow_dispatch`）。
- **人工確認**：補貨建議以 Issue 呈現，核准流程清楚、可追蹤。
- **密鑰安全**：商店 API 金鑰放 GitHub Secrets，絕不寫進 repo。

## AI 預測怎麼算

1. 用指數平滑（exponential smoothing）加權近期每日用量，越近權重越高。
2. 與你設定的基準用量混合（70% 實際紀錄 + 30% 基準），避免單日異常誤判。
3. `預估可用天數 = 目前庫存 ÷ 預測每日用量`。
4. 當可用天數 ≤ 配送天數 + 安全緩衝天數，或庫存低於補貨點，就建議補貨。
5. 補貨量補到目標庫存，並向上取整到整包；超過預算上限的低優先品項會延後。

## 快速開始

需求：Python 3.10 以上（只用標準函式庫，不需安裝套件）。

```bash
# 先進入程式資料夾
cd 日用品日常採購

# 檢查庫存、產生補貨建議
python -m src.main check

# 同時輸出 JSON / Markdown 檔案
python -m src.main check --output-json order_plan.json --output-md order_plan.md

# 記錄消耗（例如用掉 2 卷衛生紙）
python -m src.main consume --item 衛生紙 --amount 2

# 記錄到貨（例如補進 24 卷衛生紙）
python -m src.main restock --item 衛生紙 --amount 24

# 執行測試
python -m unittest discover -s tests -v
```

## 設定品項

編輯 `config/items.json`，每個品項包含：

| 欄位 | 說明 |
|---|---|
| `name` | 品項名稱 |
| `stock` | 目前庫存（單位自訂，例如卷、瓶、個） |
| `daily_usage` | 基準每日用量 |
| `usage_history` | 近期每日用量紀錄，舊到新（可留空） |
| `reorder_point` | 庫存低於此值就補貨 |
| `target_stock` | 補貨後希望達到的庫存 |
| `pack_size` | 一包有幾單位 |
| `pack_price` | 一包價格 |
| `preferred_store` | 偏好商店（預留給商店 API） |

全域設定：`lead_time_days`（配送天數）、`safety_days`（安全緩衝天數）、
`budget_cap`（單次預算上限）、`currency`（幣別）。

## 在 GitHub 上運作

這個程式放在 repo 的 `日用品日常採購/` 資料夾裡，排程檔則放在 repo
根目錄的 `.github/workflows/weekly-reorder-check.yml`（GitHub Actions
只會讀取根目錄的 workflow）。排程只會在預設分支（main）上執行；
第一次可以先到 Actions 頁面用「Run workflow」手動跑一次驗證。

## 接上真正的商店訂購

目前 `src/providers.py` 是 dry-run：只產生訂單草稿，不會下單。
要真的訂購，需要該商店提供官方 API（或你授權的訂購管道），
然後實作 `StoreProvider.place_order`，並把金鑰放在 GitHub Secrets。
建議保留「Issue 確認 → 才下單」的流程，避免價格變動或誤訂。

## 專案結構

```text
.
├── .github/workflows/weekly-reorder-check.yml  # 定期排程 + 開 Issue（repo 根目錄）
└── 日用品日常採購/
    ├── config/items.json                       # 品項與庫存設定
    ├── src/
    │   ├── main.py                             # CLI 入口
    │   ├── planner.py                          # 用量預測與補貨邏輯
    │   └── providers.py                        # 商店 API 接口（預設 dry-run）
    └── tests/test_planner.py                   # 單元測試
```
