# 🧭 Global Intelligence Data Platform（GIDP）專案文件

## 📁 專案架構說明
專案採用 PEP8 命名規範 與 Domain-Driven Design (DDD)、Clean Architecture 設計原則，目的是建立一個高內聚、低耦合、易維護、易測試的後端系統

---

## 🧾 命名規範（Naming Convention Guide）
依循 PEP8 標準 並採用領域驅動設計（DDD）語意導向的命名原則，確保程式結構一致、可維護且可擴充：

### 📁 檔案命名（Files）
使用 `snake_case`，名稱應能清楚表達模組責任：

stock_service.py
user_router.py

### 🧱 類別命名（Classes）
採用 `PascalCase`，對應領域概念、資料模型或核心物件：

StockInfo
UserProfile

### 🔧 函式與變數（Functions & Variables）
使用 `snake_case`，並以動詞開頭，表達具體行為：

get_stock_info()
update_user_profile()

### 🧩 類別內部函式（Internal Methods）
採用 `_snake_case`，表示僅供類別內部使用：

_get_stock_info()
_update_user_profile()

### 🔒 常數（Constants）
使用 **全大寫 + 底線**，表達不可變動的設定：

MAX_RETRY_COUNT

---

## 🏗️ 專案結構
```python
app/
 ├── adapters/ # 外部基礎設施層 Infrastructure Layer
 │   ├── snowflake_client.py # snowflake client DB
 │   ├── dynamo.py # AWS DynamoDB 操作模組
 │   └── dynamodb.py # DynamoDB 連線與 CRUD 工具
 │
 ├── api/ # Interface layer
 │   ├── routers/
 │   │    ├── __init__.py # route 集合&初始化
 │   │    ├── example.py
 │   │    ├── compony.py
 │   │    └── admin.py
 │   │
 │   └── services/
 │        ├── example_service.py
 │        ├── admin_service.py # 股票數據更新及維護服務
 │        └── company_service.py # 使用者相關業務邏輯
 │
 ├── dependencies/ # 相依性 dependency layer
 │   ├── auth.py # 驗證授權 Bearer Token
 │   └── scheduler.py # 自動化任務排程設定
 │
 ├── core/ # core configuration
 │   ├── config.py # 環境變數與全域設定
 │   ├── middleware.py # middleware 中介層邏輯
 │   ├── security.py # 安全性與加密設定
 │   └── database.py # orm 資料庫連線與 Session 管理
 │
 ├── data/ # raw data
 │
 ├── models/ # orm models
 │
 ├── schemas/ # pydantic schemas
 │   ├── __init__.py # 匯出 init_scheduler, shutdown_scheduler
 │   ├── wrappers.py # 定義任務執行器 (Runner)：負責處理 DB/Snowflake 連線管理
 │   ├── jobs.py # 定義任務清單 (Config)：負責設定 時間、函式、任務類型
 │   └── lifecycle.py # 定義生命週期：負責啟動、關閉、載入任務
 │
 ├── schemas/ # pydantic schemas
 │
 ├── static/ # css、js、images
 │ 
 ├── tasks/ # task 分散式執行
 │
 ├── views/ # views -> admin dashboard
 │   ├── auth # layouts
 │   ├── error # error page 
 │   ├── layouts # layout
 │   ├── template.html # template html
 │   └── base.html # core html
 │
 ├── workers/ # rq worker container
 │
 ├── vendor/ # sdk
 │
 ├── utils/ # common function
 │   └── financials # 財務指標計算
 │
 └── main.py # FastAPI application entry point
```

---

## ⚙️ 環境與部署
專案採用 Docker 為主要部署方式，同時支援本機開發環境快速啟動。

### 📦 核心部署檔案
| 檔案                    | 功能說明                                   |
| --------------------- | -------------------------------------- |
| `Dockerfile`          | 定義容器環境與應用程式建置設定                        |
| `docker-compose.yaml` | 自動化服務編排 (DB / Redis / API / Scheduler) |
| `requirements.txt`    | 套件依賴與版本管理，保障環境一致性                         |

### 🚀 本機快速啟動流程
#### 1️⃣ 建立並啟用虛擬環境
```bash
python -m venv venv
source venv/bin/activate
```

#### 2️⃣ 安裝專案依賴
```bash
pip install -r requirements.txt
```

#### 3️⃣ 啟動服務
```bash
uvicorn app.main:app --reload --port 9080
```

#### 使用 Docker（推薦）
```bash
docker compose up -d --build
```

---

## 🧩 延伸建議
開發階段：建議啟用 reload 模式，加快測試與驗證速度

正式部署：整合 Gunicorn + Uvicorn Workers 提升效能

任務排程：使用 APScheduler 或 Celery 管理長期執行任務

安全建議：透過 .env 管理機密資訊，避免硬編碼在程式中
