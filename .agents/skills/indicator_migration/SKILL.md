---
name: indicator_migration
description: 任何涉及 ua-gidp 的問題（包括但不限於查詢、解釋、翻寫、修正、檢測、除錯、驗證指標）都必須先讀取此 SKILL。涵蓋 sp_financials_service.py、sp_financials_config.py、technical_service.py、market_data_service.py、dynamoData.php 等相關檔案的所有操作。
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

# 指標翻寫 SKILL — PHP dynamoData.php → ua-gidp

## 一、專案背景

### 1.1 目標
將 PHP 舊系統 (`/Users/yoyo/Downloads/dynamoData.php` ~27,800 行) 中的**計算指標**翻寫到 ua-gidp Python 專案，保持原始邏輯一致。

### 1.2 資料來源
ua-gidp 已接上三個數據源：
- **S&P (標普)** — 透過 `SPGMIClient` 取得財務 / 市場數據
- **RKD (路透)** — 透過 RKD adapter
- **VA** — 透過 VA adapter

### 1.3 運行環境
- **Docker 容器**: `ua-gidp` (container name)
- **Docker Compose**: `docker-compose.yml`
- **Python 版本**: 3.11
- **框架**: FastAPI + uvicorn (port 9080, --reload)
- **rebuild**: `docker compose up -d --build`
- **logs**: `docker compose logs -f app`
- **exec**: `docker exec -it ua-gidp bash`
- **API Docs**: `http://localhost:9080/docs`
- **API 驗證**: Docs 頁面需要 Authenticate，使用 `.env` 中的 `SECRET_KEY` 作為 Bearer Token

> ⚠️ **所有指令都必須透過 Docker 執行，不可直接在 host 跑 Python。**
> ⚠️ **測試 API 時**：在 Swagger docs 右上角 Authorize 按鈕輸入 `.env` 的 `SECRET_KEY` 值。

---

## 二、PHP 參考函式結構

### 2.1 核心函式位置
| 函式 | 行號範圍 | 用途 |
|---|---|---|
| `account_source_data()` | 15669–16100+ | **取得原始數據**：根據 table 參數決定從哪個數據源取資料 |
| `account_filter()` | 17098–17152 | 解析指標名稱中的 filter 關鍵字（avg, quarterly, YoY, latestonly, AsOf 等） |
| `account_original()` | 17175–18900+ | 定義每個計算指標所需的**來源指標**（source_accounts） |
| `account_data()` | 19114–27800+ | 核心計算邏輯，根據 origin_account 做 switch/case 運算 |

### 2.2 account_source_data — 數據源路由
PHP 中 `account_source_data($origin_table, $accounts, $stock_code, $ric_code)` 根據 `$origin_table` 從不同來源取數據：

| PHP table 參數 | 數據來源 | ua-gidp 對應 |
|---|---|---|
| `'SPGlobal'` | S&P 標普 (財務/價格) | `SPGMIClient` → sp_financials_service / market_data_service |
| `'refinitiv'` | RKD 路透 (預估值 T_value) | `RefinitivAdapter` / `RKDExecutor` → test_service (已有) |
| `'ua_cronjob'` | DynamoDB 快取 | 通常是預計算結果快取 |
| `'usa_stock'` | 美股數據 | S&P 取得 |

#### 非台股的取數據邏輯 (line 15684+)
```php
if($this->country != 'TW'){
    // 1. 先判斷是否是 sp_accounts → 從 SPGlobal 取
    // 2. 有些指標需要兩個 SP 指標加減計算（如 OperatingExpense = GrossProfit - OperatingIncome）
    // 3. 取回後大多數值 × 10^6 轉換（除了 EPS、價格等 no_change_accounts）
    // 4. 若不是 sp_accounts → fallback 到 DynamoDB (ua_cronjob)
}
```

#### T_value（預估值）特殊處理 (line 15930+)
```php
// 非台股的 T_value 用 RKD 路透取：
if($this->country != 'TW' && str_contains($account, 'T_value')){
    switch ($origin_text) {
        case 'T_value_revenue': $use_account = 'Revenue'; break;
        case 'T_value_gm':      $use_account = 'GrossMargin'; break;
        case 'T_value_ebit':    $use_account = 'EBIT'; break;
        default:                $use_account = 'EPS'; break;
    }
    $result[$account] = $this->RKD_data($use_account, $stock_code, $data_type, ...);
}
// TW 的 T_value 用台股數據 → SKIP_TW
```

### 2.3 PHP 查找指標的方法
```bash
# 在 account_original 中查找某個指標的 source_accounts
grep -n "case '指標名稱'" /Users/yoyo/Downloads/dynamoData.php

# 在 account_data 中查找計算邏輯
grep -n "case '指標名稱'" /Users/yoyo/Downloads/dynamoData.php | grep -A 2 "19114"
```

### 2.4 filter 機制 (account_filter)
PHP 會從指標名稱中拆解出 filter 關鍵字，常見的有：
| Filter | 說明 | 範例 |
|---|---|---|
| `avg` | 取均值 | `Price_60Days_avg` |
| `quarterly` | 只取季度數據 | `Revenue_Quarterly` |
| `YoY` | 年增率 | `Revenue_YoY` |
| `byMonth` | 按月轉換 | `DailyClose_byMonth` |
| `byQuarter` | 按季轉換 | — |
| `byPeriod` | 按期間 | — |
| `YearPeriod` | 年期間 | `DailyClose_YearPeriod` |
| `Annual` | 年度 | — |
| `latestonly` | 只取最新值 | `GrossMargin_latestonly` |
| `AsOf` | 佔比（A / B） | `RetainedEarnings_AsOf_BookValue` |
| `std` | 標準差 | `DailyPERTrailing4Q_1Xstd` |
| `ppt` | 百分點（通常搭配 YoY） | `ROA_YoY_ppt` |

當指標名稱包含這些 filter 時，PHP 會：
1. 先用 account_filter 拆出 `origin_account` 和 `filter[]`
2. 用 origin_account 進 account_original 取 source_accounts
3. 計算完 origin_account 後，再套用 filter（如取 YoY、latestonly）

---

## 三、ua-gidp 代碼架構

### 3.1 關鍵檔案與多數據源架構
```
app/adapters/
├── spgmi_client.py           ← S&P Global Market Intelligence SDK 封裝
├── refinitiv_adapter.py      ← RKD (Refinitiv) 連線、Token 管理
├── va_client.py              ← Visible Alpha API 連線
└── dynamo_client.py          ← DynamoDB 連線

app/utils/
└── rkd.py                    ← RKD 執行器（RKDExecutor）

app/api/services/
├── sp_financials_config.py   ← 指標定義、S&P mnemonic 對應、報表分類
├── sp_financials_service.py  ← S&P 財務計算邏輯（_calc_xxx）、API fetch、pipeline
├── market_data_service.py    ← S&P 市場數據 service（價格、估計）
├── va_data_metrics_service.py ← VA 指標數據 service
├── test_service.py           ← 包含 RKD 測試用函式的 reference（RKD 使用範例在此）
└── chart_service.py          ← 圖表 service

app/api/routers/
├── sp_financials.py          ← S&P 財務報表 (prefix: /api/sp)
├── market_data.py            ← 市場數據 (prefix: /api)
├── va_data.py                ← VA 數據 (prefix: /api/va)
└── chart.py                  ← 圖表 (prefix: /charts)
```

### 3.2 路由前綴分離（重要！）

| Router | Prefix | 數據源 | 用途 |
|---|---|---|---|
| `sp_financials.py` | `/api/sp` | S&P (SPGMIClient) | 財報、比率、成長、估值、股息 |
| `market_data.py` | `/api` | S&P (SPGMIClient) | 歷史價格、分析師預估 |
| `va_data.py` | `/api/va` | VA (VAClient) | VA 指標列表、修正數據 |
| `test.py` | `/test` | RKD (RefinitivAdapter) | RKD 測試（含 search_organization、get_financial_json） |

> ⚠️ **新增指標時，務必放到正確的 router/service 中！**
> - S&P 來源的指標 → `sp_financials` 或 `market_data`
> - RKD 來源的指標（如 T_value 預估）→ 需要新建或擴展對應 service
> - VA 來源的指標 → `va_data`
> - **不要混放不同數據源的指標在同一個 service 中**

### 3.3 三大數據源在 ua-gidp 中的現狀

#### S&P (標普) — 已完整建立
- **Adapter**: `app/adapters/spgmi_client.py` → `SPGMIClient`
- **API 方法**: `get_financials_historical`, `get_pricing_info_time_series`, `get_market_info_time_series`, `get_estimates`
- **已建立 Service**: `sp_financials_service.py`, `market_data_service.py`
- **涵蓋**: 損益表、資產負債表、現金流量、比率、估值、市場數據

#### RKD (路透) — 原始數據已接入
- **Adapter**: `app/adapters/refinitiv_adapter.py` → `RefinitivAdapter`
- **執行器**: `app/utils/rkd.py` → `RKDExecutor`
- **使用方式**: `await loop.run_in_executor(None, RKDExecutor.execute, URL, payload)`
- **已有範例**:
  - `test_service.py` → `search_organization()` (搜尋公司)
  - `test_service.py` → `get_company_profile_and_ceo()` (公司概況)
  - `test_service.py` → `get_financial_json()` (結構化財報)
- **預估值 T_value**: PHP 中非台股的 EPS/Revenue/GM/EBIT 預估值就是透過 RKD 取得

#### VA (Visible Alpha) — 原始數據已接入
- **Adapter**: `app/adapters/va_client.py` → `VAClient`
- **已建立 Service**: `va_data_metrics_service.py`
- **功能**: 指標列表 (`/metrics`) + 歷史修正數據 (`/revisions`) + 批次查詢 (`/revisions/batch`)
- **使用 CID 對照**: `CompanyXref` model 做 S&P CID ↔ VA CID 映射

### 3.4 Config 結構 (`sp_financials_config.py`)
每個報表類別有一組 metrics tuple：
```python
METRICS_NAME: Tuple[Tuple[str,str,bool],...] = (
    ('user_key', 'SP_OR_CUSTOM_KEY', is_raw),
    #  ↑ API回傳名     ↑ S&P mnemonic 或 CUSTOM_ 前綴    ↑ True=直接從S&P取 False=需要Calculator計算
)
DEPS = frozenset({...})  # 計算衍生指標所需的 S&P mnemonic 集合
```

使用 `ReportConfig` 封裝，註冊到 `REPORT_REGISTRY`：
```python
REPORT_REGISTRY: Dict[str,ReportConfig] = {
    'report_name': ReportConfig(METRICS_DEF, DEPS),
}
```

### 3.5 Calculator 結構 (`sp_financials_service.py`)
```python
def _calc_report_name(data: List[Dict], **kwargs):
    """對 data 做 in-place 計算，加入 CUSTOM_XXX 欄位"""
    for r in data:
        # 取原始值
        val_a = _to_f(r.get('IQ_XXX'))
        # 計算
        r['CUSTOM_NEW_KEY'] = str(result)

# 註冊到 _CALCULATORS
_CALCULATORS: Dict[str,Any] = {
    'report_name': _calc_report_name,
}
```

### 3.6 Router 結構 (`sp_financials.py`)
```python
@router.get('/financials/{stock_code}/endpoint-name', summary='中文名稱', response_model=AppResponse)
async def get_xxx(stock_code, metrics, currency, ...):
    """API 文件 (markdown table)"""
    return await sp_financials_service.get_xxx(...)
```

### 3.7 共用工具函式
| 函式 | 用途 |
|---|---|
| `_to_f(v)` | 安全轉 float（None/無效 → 0.0） |
| `_safe_div(n, d, default=0.0)` | 安全除法（分母為 0 → default） |
| `_parse_date(d)` | 日期字串 → datetime |
| `_clean(v)` | 清除 S&P 的無效 token |
| `_match_price(pd_str, pm)` | 從 price_map 找到對應日期的收盤價 |

---

## 四、翻寫 SOP（每批指標）

### Step 1: 選取待翻寫指標
1. 從 `indicator_migration_status.csv` 中選取 `status=PENDING` 的指標
2. 優先選同批次/同類型指標一起翻寫
3. 確認指標的依賴關係（有些計算指標依賴其他計算指標）

### Step 2: 讀取 PHP 來源
1. **找 source_accounts**：在 PHP `account_original()` (line 17175+) 搜尋指標名稱
   ```bash
   grep -n "case '指標名稱'" /Users/yoyo/Downloads/dynamoData.php
   ```
2. **找計算邏輯**：在 PHP `account_data()` (line 19114+) 搜尋指標名稱
3. **確認 filter**：檢查是否有 filter 後綴（YoY, latestonly, quarterly 等）

### Step 3: 確認 ua-gidp 的數據來源
1. 判斷 source_accounts 中的原始指標在 ua-gidp 從哪邊取得：
   - S&P 財務數據 → `sp_financials_config.py` 中定義 → 走 `sp_financials_service`
   - S&P 市場/價格數據 → `market_data_service.py` → 走 `market_data` router
   - RKD 預估值 (T_value) → `RefinitivAdapter` / `RKDExecutor` → 走獨立 service
   - VA 數據 → `va_data_metrics_service.py` → 走 `va_data` router
2. 確認是否需要新增 S&P mnemonic 到 DEPS
3. **確認不會混用不同數據源的 router**

### Step 4: 實作 Python 版本
1. **Config**: 在 `sp_financials_config.py` 中新增 metric 定義到對應報表
2. **Service**: 在對應的 service 中**新增**計算函式（新增 function，不要動到現有程式碼）
3. **Router**: 在對應的 router 中**新增** endpoint 或 metric（只能新增，不能改既有的）

### Step 5: 更新追蹤 CSV
翻寫完成後更新 `indicator_migration_status.csv`：
- `status` 改為 `MIGRATED`
- 填入 `ua_gidp_key`（ua-gidp 中的 user_key 名稱）
- 補充 `notes`（如有）

### Step 6: 驗證
```bash
# 重建 Docker 容器
docker compose up -d --build

# 查看 logs 確認無報錯
docker compose logs -f app

# API 測試（在容器內或透過 port 9080）
curl "http://localhost:9080/api/sp/financials/AAPL/report-type?metrics=new_metric&currency=USD&period_type=FQ&period_count=10"
```

---

## 五、特殊處理備忘

### 5.1 月營收（非台股）
> ⚠️ **重要提醒：非台股的月營收直接用 Revenue 做處理，不用 LatestRevenueMonthlyCurrent！**

PHP 中台股用 `LatestRevenueMonthlyCurrent`（月度實際營收），但美股等非台股沒有月度營收數據，改用季度 `Revenue` 均分到3個月來模擬。

ua-gidp 現有的 `_calc_growth` 已經在做這件事（第 246-248 行）：
```python
v = _to_f(r.get('IQ_TOTAL_REV'))/3.0  # 季營收 / 3 = 月營收
for m in {'1':['01','02','03'],...}.get(qs,[]):
    mm[f'{ys}{m}'] = v
```

翻寫月營收相關指標時需遵循此模式。

### 5.2 台股專用指標 (SKIP_TW)
以下類型指標暫時跳過，標記為 `SKIP_TW`：
- 法人買賣超 (QFIITradingNetshares, Big3TradingNetshares 等)
- 集保分布 (HoldingStatistics)
- 當沖 (DayTrading)
- 台灣加權指數 (TWSE, TPEX)
- 台股特有財報項目 (StockIndustries 分類)

### 5.3 非台股 PE/PB 計算
PHP 中美股的 PE、PB 是自行計算的：
```php
case 'DailyPERTrailing4Q':
    $source_accounts = ['AdjustedPrice_stock_Daily', 'NormalizedBasicEPS_TTM'];
case 'DailyPBRCurrentQ':
    $source_accounts = ['AdjustedPrice_stock_Daily', 'BookValue_PerShare'];
```
ua-gidp 已有估值計算在 `get_valuation()`，但命名不同（`pe_ratio`, `pb_ratio`）。

### 5.4 TTM (Trailing 12 Months) 計算
PHP 中常見的 TTM 模式：
```php
// 取最近4季加總
$source_accounts = ["BasicEarningsLossPerShare"];
// 在 account_data 中取最近4筆 quarterly 值相加
```
ua-gidp 已在 `get_valuation()` 中實作過類似邏輯（TTM EPS 加總 4 季）。

### 5.5 EMA (指數移動平均) 計算公式
```
EMA = 前一日EMA × (1 - 2/(N+1)) + 今日值 × (2/(N+1))
```
PHP 原始碼 (line 19345-19361) 中有完整實作。

### 5.6 StockTed 多空防守線公式
- **TU (空防守)**: `((7.896 × High) - (3.396 × Low) + (2.5 × Close)) / 7`
- **TD (多防守)**: `((7.896 × Low) - (3.396 × High) + (2.5 × Close)) / 7`
- **TM (多空點)**: `((13/12 × High) + (13/12 × Low) + (5/6 × Close)) / 3`

### 5.7 KD 指標
- **RSV**: `100 × (Close - 9日最低) / (9日最高 - 9日最低)`
- **K 值**: `(1/3) × RSV + (2/3) × 前一日K` (初始值 50)
- **D 值**: `(1/3) × K + (2/3) × 前一日D` (初始值 50)

### 5.8 估值 API 架構
> ⚠️ 估值有兩個 API 並存，用途不同：
> - **原有**: `GET /api/sp/financials/{stock_code}/valuation` — master 原有的月頻率估值 (`pe_ratio`, `pb_ratio`, `market_cap`, `close_price`, `adjusted_close`)，使用 `sp_financials_service.get_valuation()`
> - **新增**: `GET /api/market/{stock_code}/extended-valuation?frequency=DAILY|MONTHLY` — 更細粒度的日/月估值 (`pe_trailing_4q`, `pb_current_q` 等)，使用 `market_data_service.get_extended_valuation()`
> - **不要刪除或修改 master 原有的 `/valuation` endpoint**

### 5.9 TaiwanLynch 評分 (5 個) — 已在 indicator-signals
> 全部 5 個 Lynch 評分已翻寫至 `indicator-signals` API。
> | PHP 指標 | ua-gidp key | 邏輯 | 數據可用 |
> |---|---|---|---|
> | `TaiwanLynch_Rating_STGrowthMomentuem` | `lynch_st_growth_momentum` | 近4季 NI YoY 正成長×5 | ✅ |
> | `TaiwanLynch_Rating_MarketProspect` | `lynch_market_prospect` | PE年增比較 (需日股價) | ✅ |
> | `TaiwanLynch_Rating_LTGrowthMomentum` | `lynch_lt_growth_momentum` | 近4年 NI YoY 正成長×5 | ✅ |
> | `TaiwanLynch_Rating_EXDVDReturnAbility` | `lynch_exdvd_return` | 除息報酬率→0 (無除息資料) | ❌ |
> | `TaiwanLynch_Rating_Competitiveness` | `lynch_competitiveness` | OM vs 產業中位數→0 (無跨公司) | ❌ |

---

## 六、指標依賴樹

某些計算指標依賴其他計算指標，必須按照以下順序翻寫：

```
Level 0 (RAW 原始數據)
├── DailyClose, DailyHigh, DailyLow, DailyOpen
├── Revenue, GrossProfit, OperatingIncome, PretaxIncome
├── NetIncome, EPS, Assets, Equity, Liabilities
├── DailyTradingShares, DailyTradingValue
└── AdjustedPrice_stock_Daily

Level 1 (基礎計算)
├── DailyPriceChange ← DailyClose
├── DailyPriceChange_Percent ← DailyClose
├── Price_NMA ← DailyClose
├── GrossMargin ← Revenue + GrossProfit  [MIGRATED]
├── OperatingMargin ← Revenue + OperatingIncome
├── NetProfitMargin ← Revenue + NetIncome
├── ROA, ROE ← ProfitLoss + Assets/Equity  [MIGRATED]
├── FreeCashFlow ← CashOper + CashInvest  [MIGRATED]
├── BasicEarningsLossPerShare_TTM ← EPS (4Q sum)
├── NormalizedBasicEPS_TTM ← NormalizedEPS (4Q sum)
└── BookValue_PerShare ← Equity / Shares

Level 2 (依賴 Level 1)
├── EMA_ND ← DailyClose + Price_NMA
├── DailyPERTrailing4Q ← AdjustedPrice + NormalizedBasicEPS_TTM
├── DailyPBRCurrentQ ← AdjustedPrice + BookValue_PerShare
├── DailyAverageTradingPrice ← TradingValue / TradingShares
├── Revenue_YoY ← Revenue  [MIGRATED]
├── Profit_CAGR_5Y ← ProfitLoss (5Y data)
└── PayoutRatio ← CashDividend / EPS

Level 3 (依賴 Level 2)
├── DIF_12_26 ← EMA_12D - EMA_26D
├── RowStochasticoscillatorValue ← DailyClose/Low/High
├── TU/TD/TM_line_StockTed ← DailyClose/Low/High
├── PEG_5Y_CAGR ← DailyPERTrailing4Q + Profit_CAGR_5Y
├── BIAS_60Days ← DailyClose + Price_60Days_avg
├── DailyPERTrailing4Q_avg/std ← DailyPERTrailing4Q
└── EPS_Month ← DailyClose + DailyPERTrailing4Q + EPS_TTM

Level 4 (依賴 Level 3)
├── DIF_SMA_9D ← DIF_12_26 (moving avg)
├── Kvalue_9D ← RowStochasticoscillatorValue
├── BIAS_TM_EMA ← TM_line_StockTed + EMA
├── PERInterval ← DailyPERTrailing4Q + avg/std
└── DEM_9 ← DIF_12_26 + DIF_SMA_9D

Level 5
├── MACD_Histogram ← DEM_9 - DIF_12_26
├── Dvalue_9D ← Kvalue_9D
└── StockValuation_Camper ← DailyClose + CheapPrice + ReasonablePrice
```

---

## 七、翻寫優先順序建議

| 批次 | 類型 | 預計指標數 | 依賴 Level |
|------|------|-----------|-----------|
| 1 | 基礎財務比率 | ~20 | Level 1 |
| 2 | 估值指標 | ~13 | Level 1-2 |
| 3 | 成長指標 | ~12 | Level 1-2 |
| 4 | 月營收體系 | ~12 | Level 1 |
| 5 | 股息體系 | ~10 | Level 1-2 |
| 6 | 技術指標 (MA/EMA) | ~20 | Level 1-2 |
| 7 | 技術指標 (MACD/KD/StockTed) | ~20 | Level 3-5 |
| 8 | 法人預估 | ~7 | Level 1 |
| 9 | 進階/複合指標 | ~10 | Level 2-3 |

---

## 八、CSV 追蹤格式

`indicator_migration_status.csv` 欄位：
```
php_indicator,category,status,source_accounts,ua_gidp_key,notes
```

| 欄位 | 值說明 |
|---|---|
| `php_indicator` | PHP 中的指標名稱 |
| `category` | `RAW`, `CALCULATED`, `TW_CALCULATED` |
| `status` | `EXISTS`, `MIGRATED`, `PENDING`, `SKIP_TW` |
| `source_accounts` | 計算所需的來源指標（用 `\|` 分隔） |
| `ua_gidp_key` | 在 ua-gidp 中的 user_key |
| `notes` | 備註（含 filter 說明） |

---

## 九、Checklist Template（每批翻寫使用）

```markdown
## 批次 N: [類型名稱]

### 預計翻寫指標
- [ ] indicator_1 → ua_gidp_key_1
- [ ] indicator_2 → ua_gidp_key_2

### 工作項目
- [ ] 讀取 PHP account_original/account_data
- [ ] 確認 source_accounts 在 ua-gidp 中的可用性
- [ ] 更新 sp_financials_config.py (metrics + deps)
- [ ] 更新 sp_financials_service.py (calculator)
- [ ] 更新 sp_financials.py (router + docs)
- [ ] 更新 indicator_migration_status.csv
- [ ] Docker rebuild & API 測試驗證
- [ ] 提供 PHP ↔ ua-gidp 對照表
```

---

## 十、常見 PHP → Python 模式對照

### 10.1 N日均線
```php
// PHP
$value = $this->cal_avg($use_data, $use_days, 'day');

// Python
def _calc_sma(values: List[float], n: int) -> float:
    window = values[-n:]
    return sum(window) / len(window) if window else 0.0
```

### 10.2 YoY 計算
```php
// PHP
$use_data = $this->cal_func($use_data, 'YoY');
// → (current - previous_year) / abs(previous_year) * 100

// Python (已有模式)
r['CUSTOM_REV_YOY'] = str(_safe_div((c_rev-p_rev)*100, p_rev))
```

### 10.3 EMA 計算
```php
// PHP (line 19345-19361)
$cal_value = $a_value * (2 / ($use_days + 1));
$temp_values[$a_date] = $late_EMA * (1 - (2 / ($use_days + 1))) + $cal_value;

// Python
def _calc_ema(data: Dict[str,float], n: int, seed: Dict[str,float]) -> Dict[str,float]:
    k = 2.0 / (n + 1)
    result = {}
    prev_ema = None
    for date in sorted(data.keys()):
        val = float(data[date]) if data[date] else 0.0
        if prev_ema is not None:
            ema = prev_ema * (1 - k) + val * k
            result[date] = ema
            prev_ema = ema
        else:
            # 用 seed (SMA) 作為初始值
            if date in seed and seed[date]:
                prev_ema = float(seed[date])
    return result
```

---

## 十一、新增報表類別時的步驟

如果需要新增一個全新的報表類別（如 `technical_indicators`）：

1. **Config** (`sp_financials_config.py`):
   ```python
   TECHNICAL_METRICS: Tuple[Tuple[str,str,bool],...] = (...)
   TECHNICAL_DEPS = frozenset({...})
   # 加入 REPORT_REGISTRY
   ```

2. **Service** (`sp_financials_service.py`):
   ```python
   def _calc_technical(data, **kwargs): ...
   _CALCULATORS['technical'] = _calc_technical
   async def get_technical(sc,m,c,pt,pc):
       return await _execute_report(sc,m,c,pt,pc,'technical')
   ```

3. **Router** (`sp_financials.py`):
   ```python
   @router.get('/financials/{stock_code}/technical', ...)
   async def get_technical(...):
       return await sp_financials_service.get_technical(...)
   ```

---

## 十二、注意事項

### 🚨 最高原則：只新增，不修改現有程式碼

> **⚠️ 絕對不要改到目前這個版本已存在的程式碼！只能「新增」！**
> - 不修改現有的 function 簽名或內部邏輯
> - 不修改現有的 metric 定義（INCOME_STATEMENT_METRICS 等）
> - 不修改現有的 router endpoint
> - 不修改現有的 import 結構
> - 新增指標時：在 tuple 末尾追加、新增 calculator function、新增 endpoint
> - 如果需要擴展 DEPS：可以新增元素到 frozenset（這是追加，不是修改）

### 🚨 翻寫原則：按 ua-gidp 的邏輯實作，不沿用 PHP 架構

> **⚠️ PHP 只是「計算公式」的參考來源，翻寫時必須完全按照 ua-gidp 現有的程式碼風格和架構來實作！**
> - PHP 的 `account_filter()` 機制（avg, YoY, latestonly 等拆解）→ **不用沿用**，ua-gidp 不需要這套 filter 系統
> - PHP 的 `account_original()` / `account_data()` switch-case 結構 → **不用複製**，只需要讀取其中的計算公式
> - PHP 的數據結構（associative array, ksort 等）→ **不用模仿**，用 ua-gidp 的 `List[Dict]` + `_to_f()` + `_safe_div()`
> - 翻寫後的程式碼應該看起來跟 ua-gidp **現有的 `_calc_xxx` 函式風格完全一致**
> - 例如：直接在 `_calc_advanced_ratios()` 內用 `r.get('IQ_XXX')` 取值、用 `r['CUSTOM_XXX'] = str(...)` 設值

### 🚨 極重要：`_latestonly` 指標不需要新增！

> **⚠️ PHP 中以 `_latestonly` 結尾的指標，只是對基礎指標取最新一筆值。**
> **在 ua-gidp 中，API 的 `period_count=1` 參數（財報類）或取時間序列最後一筆（技術指標類）就能達到同樣效果！**
>
> **規則：**
> - `XXX_latestonly` 的基礎指標是 `XXX`
> - 只要 `XXX` 已翻寫，`XXX_latestonly` 就**不需要另外新增程式碼**
> - 財報類：前端呼叫 API 時用 `period_count=1` 即可取得最新一筆
> - 技術指標類：前端從 time series response 取最後一筆即可
> - CSV 中 `XXX_latestonly` 的 status 應標為 `MIGRATED`，notes 寫 `已存在於 [report]; filter: latestonly (API取1筆)` 或 `(取最後一筆)`
>
> **範例：**
> - `ROE_Parent_TTM_latestonly` → `ROE_Parent_TTM` 已翻寫 → 不需要新增，API `period_count=1` 就好
> - `NetCurrentAssetValue_Graham_latestonly` → `ncav_graham` 已翻寫 → 同上
> - `DailyPriceChange_Percent_latestonly` → `daily_price_change_pct` 已翻寫 → 同上
> - `bias_60d_latestonly` → `bias_60d` 已翻寫 → 前端取 time series 最後一筆
> - `TU_line_StockTed_latestonly` → `tu_line` 已翻寫 → 前端取 time series 最後一筆
>
> **❌ 禁止：為 `_latestonly` 指標新增獨立的 CUSTOM_ key、獨立的計算函數、獨立的 metric 定義、或帶 `_latest` 後綴的 metric key！**

### 🚨 PHP Filter 機制：完整判斷規則

> PHP 的指標計算有 **filter 機制**：`account_filter()` 會從指標名拆出 `origin_account` + `filter[]`
> - 例: `CurrentRatio_YoY_ppt` → origin=`CurrentRatio`、filter=`['YoY']` (取 YoY 後做差值=ppt)
> - 例: `DepreciationAsOfGrossProfit` → ratio 計算 (分子/分母×100)

#### 1. YoY / MoM / ppt — `cal_YoY` (line 26377)

> ```php
> if($period_value > 0 && isset($origin_data[$late_period]) && $origin_data[$late_period] > 0){
>     $result[$origin_period] = ($period_value / $origin_data[$late_period] - 1) * 100;
> }
> // 否則 $result[$origin_period] = null
> ```
>
> **規則：當期值 > 0 AND 去年同期值 > 0，才計算。否則為 `null`。**
>
> 適用後綴：`_YoY`、`_YoY_ppt`（差值）、`_MoM`、`_TTMGrowth`
>
> ua-gidp 實作：
> ```python
> r['CUSTOM_XX_YOY'] = str(...) if curr > 0 and prev > 0 else None
> ```

#### 2. Ratio / AsOf — 分子/分母計算 (line 23678)

> ```php
> $check_value = $period_value > '0';  // 分子必須 > 0
> if($period_value && $check_value && isset($compare_value)){
>     $value[$use_period] = $period_value / $compare_value * 100;
> }
> ```
>
> **規則：分子 (period_value) > 0 才計算，否則 null。** 分母由 `_safe_div` 處理除零。
>
> 適用指標：`DepreciationAsOf*`、`NonOperatingProfitAsOfRevenue`、`OperatingCostsRatio`、`EBITDA_Margin_*`
>
> ua-gidp 實作：
> ```python
> r['CUSTOM_DEPR_TO_GP'] = str(_safe_div(da_cf * 100, gp)) if da_cf > 0 else None
> ```

#### 3. TTMGrowth — 特殊 case

> - `ProfitLossFromOperatingActivities_TTMGrowth_History` (PHP 14854)：**有 > 0 檢查**
>   ```php
>   if ($last_sum > 0 && $sum > 0) { $use_data = ($sum / $last_sum - 1) * 100; }
>   ```
> - `ProfitLossAndProfitLossAttributableToOwnersOfParent_TTMGrowth` (PHP 14168)：**無 > 0 檢查**（直接除）
>   ```php
>   $use_data = ($sum / $late_sum - 1) * 100;  // 不檢查正負
>   ```
> 翻寫時要**按照 PHP 原始碼判斷各 case**，不可統一套用。

#### 4. CAGR — 已正確

> `curr > 0 and prev5 > 0` ✅

#### 5. cal_xbrl — Ratio with avg denominator

> ```php
> if ($a_value && $b_last_value && $b_use_value) {  // 三值皆 truthy (非零/非null)
>     $cal_value = ($b_last_value + $b_use_value) * 0.5;
>     $result[$a_period] = $a_value / $cal_value * 100;
> }
> ```
> **規則：分子和分母兩期都必須 truthy（非零非 null）** — 用 `_safe_div` 已涵蓋。

#### 6. CashDividend_YoY — 特殊 case（不走 cal_YoY）

> PHP 24184: CashDividend 在 cal_YoY 排除清單中，有自己的特殊邏輯：
> ```php
> if ($use_value >= 0 && $prev > 0)      → ($use_value / $prev - 1) * 100
> else if ($use_value == 0 && $prev == 0) → 0
> else if ($prev == 0)                    → 100
> ```
> **注意：允許 curr_div == 0（不同於 cal_YoY 的 > 0 規則）**

#### 7. YoY 排除清單

> PHP `switch ($filter) case 'YoY'` 有排除清單（line 25703），以下指標**不走 `cal_YoY`**：
> `Cumulative_Revenue_Alternative`, `ProfitLoss_ForRating`, `CashDividend`,
> `ROA_ppt`, `ROE_ppt`, `CurrentRatio_ppt`, `GrossMargin_ppt`,
> `AssetTurnoverTimes_ppt`, `StockCapitalGrowth` 等
>
> 這些指標的 YoY 已在 `account_data` 中計算完畢，filter 只是 pass-through。
> 但 **account_data 本身通常也有 > 0 檢查**（如 StockCapitalGrowth line 22561）。
> 翻寫時要查看 PHP account_data 中**實際的判斷邏輯**。

#### ua-gidp 通用規則

> - ✅ `if curr > 0 and prev > 0` 才計算 YoY/MoM/ppt
> - ✅ `if numerator > 0` 才計算 Ratio/AsOf
> - ✅ 不滿足條件時回傳 `None`（不是 `'0.0'`）
> - ❌ 禁止用 `abs()` 取代 `> 0` 判斷（`abs(prev) > 1e-9` 會讓負值通過）
> - ❌ 禁止省略 `> 0` 檢查直接計算
> - ⚠️ 特殊 case 要看 PHP 原始碼判斷，不可盲目套用

### 其他注意事項

1. **不修改現有指標**：已翻寫的指標名稱和計算方式不可變動
2. **計算公式一致性**：計算公式（加減乘除邏輯）必須與 PHP 原始邏輯一致，但實作方式按 ua-gidp 風格
3. **型別安全**：使用 `_to_f()` 和 `_safe_div()` 避免除零和型別錯誤
4. **每次翻寫完提供對照表**：PHP 指標名 ↔ ua-gidp key 對應
5. **Docker 執行**：所有測試和驗證都透過 Docker 執行
6. **⚠️ 每次修改計算指標程式碼後，必須自動執行 `docker compose up -d --build` 重建容器**，否則改動不會生效。不需要詢問使用者，修改完直接 rebuild。
7. **月營收非台股用 Revenue**：非台股沒有 LatestRevenueMonthlyCurrent，用季度 Revenue / 3
8. **Route 分離**：S&P 數據放 sp_financials、市場數據放 market_data、VA 放 va_data、RKD 獨立處理
9. **T_value 預估值**：台股 SKIP_TW；非台股用 RKD (路透) 取得，ua-gidp 已有 RKD adapter
10. **🚨 自動允許的指令（SafeToAutoRun=true）：**
    - **讀取 `/Users/yoyo/Downloads/dynamoData.php`**：必須使用 `run_command` + `SafeToAutoRun=true` 搭配 `sed -n 'START,ENDp'` 或 `grep -n` 讀取。**禁止使用 `view_file`**（會觸發 IDE 權限對話框）。
    - **`docker compose up -d --build`**：修改完程式碼後直接 rebuild，不需要詢問。
    - **`docker compose logs`**：查看容器 log 不需要詢問。
    - **`docker exec ua-gidp ...`**：在容器內執行偵錯指令不需要詢問。
    - **`curl http://localhost:9080/...`**：測試 API 不需要詢問。
11. **🚨 PHP 計算指標全部使用 CY/CQ（曆年/曆季）數據，不是 FY/FQ（會計年度/會計季度）！**
    - 取數據時用 `IQ_CQ-20` / `IQ_CY-10`（不是 `IQ_FQ-20` / `IQ_FY-10`）
    - 解析年份/季度時優先用 `IQ_CAL_Y` / `IQ_CAL_Q`（不是 `IQ_FY` / `IQ_FQ`）
    - 這對非 12 月結算年度的公司（如 AAPL 的 9 月結算）影響很大：FY 和 CY 會不同
    - PHP 的 S&P 中間服務返回的期間 key（如 "2025Q4"）全部是曆年/曆季
    - `extended-financial` 報表中的計算指標（BVPS_YPLQ、EPS_YPLQ、TTM Growth 等）都必須用 CY/CQ

---

## 十三、RKD（路透）數據處理完整解析

### 13.1 PHP 中 RKD 相關 function 總覽

| 函式 | 行號 | 用途 |
|---|---|---|
| `get_rkd_token()` | 3962 | RKD Token 管理（登入、快取、刷新），ua-gidp 的 `RefinitivAdapter` 已處理 |
| `get_rkd_stock()` | 15609 | 將股票代碼轉為 RKD RIC 代碼（如 AAPL → AAPL.OQ） |
| `get_origin_rkd_data()` | 15359 | 從 DynamoDB (refinitiv table) 取 `EstimateSummary_帳戶_RIC` 原始數據 |
| **`RKD_data()`** | **15387** | **核心：彙整路透社資料的主 function** |
| `deal_rkd_origin_data()` | 15511 | 解析 RKD 原始數據，提取 Mean/Reported/Surprise 等值 |
| `rkd_transfer_data()` | 8720 | **Fiscal Period 對齊 + 估計年判斷**（非常複雜的期間轉換邏輯） |
| `normalize_scale_divisor()` | 3898 | SP 歷史數據與 RKD 預估值的**單位比例校正** |
| `RKD_period_data()` | 8652 | 台股用：取 5 年/5 季預估資料（非台股不用，可跳過） |
| `RKD_temp_data()` | 8677 | 取並處理路透預估值（含 EstimatedYear 預估年標記） |
| `deal_RKD_estimate_period_func()` | 15589 | 預估期間加 `(f)` 後綴標記 |
| `RKD_list_func()` | 15577 | 初始化 CountryTickers 清單（國家→RIC對照） |
| `va_rkd_mapping()` | 9536 | VA 指標名 → RKD 帳戶名轉換 |

### 13.2 RKD_data 完整處理流程

```
1. 解析帳戶名
   ├── account 含 '_' → 拆出 account + account_type (如 EPS_Mean → account=EPS, type=Mean)
   └── OPM 特殊處理 → 底層用 EBIT / Revenue × 100

2. 取 RIC 代碼
   └── get_rkd_stock() 將股票代碼轉為 RKD RIC (如 AAPL → AAPL.OQ)

3. 取原始數據
   └── get_origin_rkd_data() 從 DynamoDB 取 EstimateSummary_帳戶_RIC
       └── 非台股同時取 S&P 對應的歷史數據作為比對基準

4. 解析原始數據
   └── deal_rkd_origin_data()
       ├── year 模式：取非 Q 的期間
       ├── quarter 模式：取含 Q 的期間
       ├── 有 Reported → 用 Reported 值
       ├── 有 Mean → 用 Mean / High / Low 等 account_type 值
       ├── Surprise 處理 → SurprisePercent 或 PredictedSurprise
       └── 識別 EstimatedYear（Period == 0 的期間）

5. OPM 計算（若適用）
   └── OPM = EBIT / Revenue × 100

6. Fiscal Period 對齊 ★重要★
   └── rkd_transfer_data()
       ├── 從 S&P 取 PeriodDate + FiscalPeriodDate 做期間映射
       ├── RKD 期間 (如 2024) → S&P Fiscal 期間 (如 2025，因會計年度不同)
       └── 計算 EstimatedYear 起始點

7. SP 歷史數據合併 + 單位校正 ★重要★
   └── 非台股 && Mean 類型時：
       ├── 取 S&P 已有的歷史值
       ├── 用重疊期間估算 scale_divisor（倍率：1 / 10^6 / 10^9）
       │   └── normalize_scale_divisor()：根據 ratio 判斷 10 的幾次方
       └── 歷史值 / scale_divisor → 統一單位後覆蓋回 result
           （RKD 預估值 = 已統一單位，歷史期間用 S&P 實際值替代）

8. 回傳
   └── { data: {account_type: {period: value}}, use_dollar: 'USD', EstimatedYear: '2025' }
```

### 13.3 RKD ↔ S&P 帳戶對照表 (`rkd_sp_mapping_accounts`)

| RKD 帳戶 | S&P 帳戶 (PHP) | 說明 |
|---|---|---|
| `Revenue` | `Revenue` | 營收 |
| `GrossMargin` | `GrossMargin` | 毛利率 |
| `EBIT` | `ProfitLossFromOperatingActivities_Alternative` | 營業利益 |
| `OPM` | `OperatingMargin` | 營業利益率 |
| `EBITDA` | `EBITDA` | EBITDA |
| `Pre-taxProfit` | `ProfitLossBeforeTax` | 稅前淨利 |
| `NetIncome` | `ProfitLoss` | 淨利 |
| `EPS` | `BasicEarningsLossPerShare` | 基本EPS |
| `EPS-FullyReported` | `BasicEarningsLossPerShare` | 已報告EPS |
| `BookValueperShare` | `BookValue_PerShare_Period` | 每股淨值 |
| `CapitalExpenditure` | `Capex_EquipmentPurchasedAndPrepaid` | 資本支出 |
| `CashFlowperShare` | `FreeCashFlow_PerShare` | 每股自由現金流 |
| `DividendperShare` | `TotalCashDividend_AGM_2020Revised` | 每股股利 |
| `ROA` | `ROA` | 資產報酬率 |
| `ROE` | `ROE` | 股東權益報酬率 |

### 13.4 單位校正邏輯 (`normalize_scale_divisor`)

RKD 預估值和 S&P 歷史值的單位可能不一致，PHP 用以下邏輯自動校正：

```python
# Python 等效邏輯
def normalize_scale_divisor(ratio: float) -> float:
    """根據 RKD/SP 重疊期間的 ratio 判斷單位倍率"""
    if ratio <= 0: return 1.0
    tol = 0.002
    if abs(ratio - 0.1) <= tol: return 0.1   # 接近 0.1 → 差 10 倍
    if 0.1 < ratio < 1.0: return 1.0          # 差不多 → 不調整
    # 小於 0.1 或 >= 1.0：取最接近的 10 次方
    exp = math.floor(math.log10(ratio)) if ratio < 0.1 else round(math.log10(ratio))
    divisor = 10 ** exp
    return divisor if divisor > 0 else 1.0
```

### 13.5 VA ↔ RKD 帳戶映射 (`va_rkd_mapping`)

| VA 帳戶 | RKD 帳戶 |
|---|---|
| `CapitalExpenditure` | `Capitalexpenditures` |
| `GrossMargin` | `Grossmargin` |
| `EBIT` | `Operatingincome` |
| `Revenue` | `Totalrevenue` |
| `OPM` | `Totalrevenue` + `Operatingincome` |
| `ROE` / `ROA` / `EBITDA` | 同名 |

### 13.6 T_value 數據源判斷

| 國家 | 數據源 | PHP table | ua-gidp 對應 |
|---|---|---|---|
| TW (台股) | 台股本地數據 | `ua_cronjob` | **SKIP** — 暫不翻寫 |
| USA 等非台 | RKD 路透 | `refinitiv` | `RefinitivAdapter` → `RKDExecutor` |

### 13.7 ua-gidp 中 RKD 的現狀

**已有基礎設施（不需重建）：**
- `RefinitivAdapter` (Token 管理、連線池、自動重試) ✅
- `RKDExecutor` (Singleton 模式的靜態呼叫) ✅
- 使用方式：`await loop.run_in_executor(None, RKDExecutor.execute, URL, payload)` ✅

**PHP 中 RKD 數據已做過的處理（翻寫時需注意）：**
1. ✅ Token 管理 → ua-gidp `RefinitivAdapter` 已處理
2. ⚠️ RIC 代碼轉換 → PHP 有 `get_rkd_stock()` 做 S&P CIQ → RIC 映射，ua-gidp 需確認是否已有
3. ⚠️ 原始數據從 DynamoDB 取（`EstimateSummary_帳戶_RIC`） → ua-gidp 需確認同一數據源或改用 RKD API 直接取
4. ⚠️ Fiscal Period 對齊 → PHP 有複雜的 `rkd_transfer_data()` 處理會計年度偏移
5. ⚠️ 單位校正 → `normalize_scale_divisor()` 自動比對 RKD vs S&P 的倍率
6. ⚠️ 歷史值替代 → 有重疊期間用 S&P 實際值替代 RKD 預估值
7. ⚠️ `(f)` 標記 → 預估期間加 `(f)` 後綴

> 📝 **S&P 的 `get_estimates` API** (在 `market_data_service.py`) 也提供了 EPS/Revenue/EBITDA 預估值，
> 可考慮某些 T_value 改用 S&P estimates 替代 RKD。需跟原 PHP 邏輯對比後決定。
> ua-gidp `market_data_service.py` 的 `get_estimates()` 已支援：
> `IQ_EPS_NORM_EST_CIQ`, `IQ_REVENUE_EST_CIQ`, `IQ_EBITDA_EST_CIQ`

---

## 十四、VA 數據的使用

### VA 在 ua-gidp 中的架構
- **Router**: `/api/va/{cid}/metrics` | `/api/va/{cid}/revisions` | `/api/va/{cid}/revisions/batch`
- **Service**: `va_data_metrics_service.py`
- **Adapter**: `va_client.py` → `VAClient`（login + request_parallel）
- **CID 映射**: `CompanyXref` model（sp_cid ↔ va_cid）

### VA 提供什麼數據
- 標準化財務指標列表（Revenue, EBITDA, 各種 sub-items）
- 歷史修正數據（revisions）+ 未來預估值（帶 `(f)` 標記）
- 年度 + 季度數據

### 翻寫時 VA 數據的引用方式
如果 PHP 中某個計算指標需要 VA 數據（如 `VA_Totalrevenue`），
在 ua-gidp 中應透過 `va_data_metrics_service` 取得，
並放在 `va_data` router 下，**不要放到 sp_financials 中**。
