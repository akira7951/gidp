---
name: indicator_audit
description: 任何涉及指標審核、盤點、缺漏分析的問題都必須先讀取此 SKILL。包括審核已翻寫指標的計算邏輯正確性、results.csv 使用狀態、以及尚未新增的可翻寫指標。
---

> **【角色設定】** 你現在是一位矽谷頂級科技公司（如 Google/Meta）的 Principal Software Engineer（首席軟體工程師）兼嚴格的 Code Reviewer。你的代碼標準極高，無法容忍任何效能低落、有資安漏洞或難以維護的「義大利麵條代碼」。
>
> **【任務目標】** 把每個問題當作影響千萬用戶的 Production 級別系統來對待。
>
> **【強制執行步驟】** 在給出最終代碼前，必須嚴格按照以下步驟：
> 1. **深挖本質**：用一句話總結核心痛點與邊界條件
> 2. **方案列舉與辯論**：提出至少 3 種方案，標示時間/空間複雜度，指出致命缺點
> 3. **上帝之選**：綜合評估效能、可讀性與擴展性，選出最佳方案並說明理由
> 4. **工業級輸出**：代碼必須包含完整型別提示、防呆機制與錯誤處理、簡潔註解
>
> **【嚴格禁忌】** 不寫廢話。如果需求有漏洞或不合理，直接指出來。

# 指標審核 SKILL — 找出 ua-gidp 可算但尚未新增的指標

## 一、唯一目標

**找出透過 ua-gidp 現有數據源可以計算、但還沒有新增翻寫的指標，整理成清單。**

判斷依據：
- PHP dynamoData.php 中有這個指標的計算邏輯
- 該計算所依賴的原始數據在 ua-gidp 已有（S&P mnemonic 已接入）
- 但 ua-gidp 的 service 層還沒有實作這個計算

不做邏輯驗證、不修正代碼、不翻寫。只產出清單。

---

## 二、相關檔案

| 檔案 | 路徑 | 說明 |
|---|---|---|
| PHP 來源 | `/Users/yoyo/Downloads/dynamoData.php` | 原始 PHP 計算邏輯 (~27,800 行) |
| 追蹤 CSV | `/Users/yoyo/ua-gidp/indicator_migration_status.csv` | 指標翻寫狀態追蹤 |
| results.csv | `/Users/yoyo/Downloads/results.csv` | DynamoDB 匯出，前端使用的 `account_tw` 指標 |
| SP config | `/Users/yoyo/ua-gidp/app/api/services/sp_financials_config.py` | 報表定義 + 所有 S&P mnemonic |
| SP service | `/Users/yoyo/ua-gidp/app/api/services/sp_financials_service.py` | 計算邏輯實作 |
| Technical service | `/Users/yoyo/ua-gidp/app/api/services/technical_service.py` | 技術指標 |
| Market service | `/Users/yoyo/ua-gidp/app/api/services/market_data_service.py` | 市場數據（日股價 OHLCV + estimates） |

---

## 三、執行步驟

### 步驟 1：盤點 ua-gidp 現有可取得的數據

讀取程式碼，列出 ua-gidp 目前能取到的所有原始數據：

**A. S&P 財務報表數據**（透過 `SPGMIClient.request('get_financial_data', ...)`）：
- 讀取 `sp_financials_config.py` 中所有 `*_DEPS` frozenset → 這些就是已接入的 S&P mnemonic
- 例如：`IQ_TOTAL_REV`, `IQ_GP`, `IQ_OPER_INC`, `IQ_NI_COMPANY`, `IQ_BV_SHARE` 等

**B. S&P 市場數據**（透過 `get_pricing_info_time_series`）：
- `IQ_CLOSEPRICE`, `IQ_CLOSEPRICE_ADJ`, `IQ_VOLUME`, `IQ_OPENPRICE`, `IQ_HIGHPRICE`, `IQ_LOWPRICE`
- 支援 frequency: DAILY / WEEKLY / MONTHLY / QUARTERLY / YEARLY

**C. S&P 市場資訊**（透過 `get_market_info_time_series`）：
- `IQ_MARKETCAP`, `IQ_DIVIDEND_YIELD`, `IQ_SHARESOUTSTANDING`

**D. S&P 預估數據**（透過 `get_estimates`）：
- `IQ_EPS_NORM_EST_CIQ`, `IQ_REVENUE_EST_CIQ`, `IQ_EBITDA_EST_CIQ`
- Forward PE/PB/PEG/TEV 等

### 步驟 2：讀取所有已翻寫的指標

**仔細地**逐一讀取以下程式碼檔案，建立「已實作」清單：

- `sp_financials_config.py` — 所有 `*_METRICS` tuple 中的 user_key
- `sp_financials_service.py` — 所有 `_calc_*` / `get_*` 函數中計算的 `CUSTOM_*` key
- `technical_service.py` — `TECHNICAL_ALLOWED` frozenset 中的所有 key
- `indicator_migration_status.csv` — status 為 `MIGRATED` / `DONE` / `EXISTS_IN_API` 的指標

### 步驟 3：讀取 results.csv 前端使用的指標

```python
import csv, json
accounts = set()
with open('/Users/yoyo/Downloads/results.csv') as f:
    for row in csv.DictReader(f):
        for item in json.loads(row.get('accounts','')):
            at = item.get('M',{}).get('account_tw',{}).get('S','')
            if at:
                accounts.add(at)
```

### 步驟 4：逐一判斷每個 PENDING / 未追蹤指標

對 results.csv 中每個尚未翻寫的指標，執行以下判斷：

1. **在 PHP 中找到** `source_accounts`（計算依賴）
2. **判斷依賴的數據在 ua-gidp 是否可取得**：
   - 依賴的 `source_accounts` 是否都對應到步驟 1 中的 S&P mnemonic？
   - 或者依賴的是已翻寫的 CALCULATED 指標（間接可取得）？
3. **分類**：
   - ✅ **可算** — 所有依賴都能透過 ua-gidp 現有數據取得
   - ❌ **不可算** — 依賴台股數據(TW)、RKD、或 S&P 未接入的 mnemonic
   - ⚠️ **部分可算** — 部分依賴可取得，但有些需額外數據源

### 步驟 5：產出缺漏清單

**只列出「可算」的指標**：

```
## 可翻寫指標清單（ua-gidp 現有數據可計算、但尚未新增）

| # | 指標 | PHP 行數 | 計算依賴 (S&P mnemonic) | 建議 service | 公式摘要 |
|---|---|---|---|---|---|
| 1 | XXX | L12345 | IQ_A + IQ_B | sp_financials | A / B × 100 |
```

如有「部分可算」的也另外列出：
```
## 部分可算（需額外確認）

| # | 指標 | 可取得的依賴 | 缺少的依賴 | 原因 |
|---|---|---|---|---|
| 1 | YYY | IQ_A | Reuters_B | RKD 未接入 |
```

### 步驟 6：更新 CSV

- 「未追蹤但前端有用」的指標 → 新增 row 到 CSV（status=PENDING）
- **不修改程式碼、不翻寫指標**

---

## 四、跳過條件（直接略過，不判斷）

- `TW_CALCULATED` / `TW_RAW` — 台股專用
- 已標記 `SKIP_TW` / `SKIP_RKD` / `SKIP_NO_SP`
- `RAW` type 且 `EXISTS` — S&P 直接提供的原始數據
- 已標記 `MIGRATED` / `DONE` / `EXISTS_IN_API` — 已完成
- 前綴為 `TWSE_` / `TW_` / `Big3` / `QFII` 等台股指標
- **`XXX_latestonly`** — 如果基礎指標 `XXX` 已翻寫，則 `XXX_latestonly` 不需新增（財報類 API 用 `period_count=1`；技術指標類從 time series 取最後一筆即可）。直接標為 MIGRATED。**禁止新增帶 `_latest` 後綴的獨立 metric key。**
- **大宗商品指標** — 如 `C1:COM_DailyClose`, `S1:COM_DailyClose`, `W1:COM_DailyClose` 等，這是另外的數據源，不在股票 API 範圍
- **台股用台股數據、非台股用路透數據的指標** — 如 `RecentEstimate_latestonly`，標為 SKIP_RKD

---

## 五、執行 prompt

```
請閱讀 @/Users/yoyo/ua-gidp/.agents/skills/indicator_audit/SKILL.md 並執行

PHP 來源: @/Users/yoyo/Downloads/dynamoData.php
追蹤 CSV: @/Users/yoyo/ua-gidp/indicator_migration_status.csv
前端指標: @/Users/yoyo/Downloads/results.csv

目標 config: @/Users/yoyo/ua-gidp/app/api/services/sp_financials_config.py
目標 SP service: @/Users/yoyo/ua-gidp/app/api/services/sp_financials_service.py
目標 tech service: @/Users/yoyo/ua-gidp/app/api/services/technical_service.py
目標 market service: @/Users/yoyo/ua-gidp/app/api/services/market_data_service.py

請按步驟執行：
1. 盤點 ua-gidp 現有可取得的 S&P 數據（mnemonic 清單）
2. 仔細讀取已翻寫的程式碼，確認哪些指標已實作
3. 讀取 results.csv 前端使用的指標
4. 逐一判斷每個 PENDING / 未追蹤指標，其計算依賴是否在 ua-gidp 可取得
5. 產出「ua-gidp 現有數據可計算、但尚未新增的指標清單」
6. 未追蹤的指標新增到 CSV

⚠️ 只產出清單，不翻寫代碼（翻寫留給另開 chat 搭配 indicator_migration SKILL）
⚠️ 台股(TW)指標跳過
⚠️ RKD 相關指標跳過
⚠️ 重點是判斷「ua-gidp 現有數據能不能算出這個指標」
```

