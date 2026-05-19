from fastapi import APIRouter,Query,Depends,Path
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.core.database import get_db,get_read_db
from app.schemas.commonResponse import VaResponse
from app.api.services import va_data_metrics_service

router = APIRouter()

@router.get('/{cid}/metrics',summary='VA 指標列表',response_model=VaResponse,
    description='''
取得指定企業的 Visible Alpha 標準化財務指標列表。

回傳依主指標名稱分組的 PID 清單，可用於後續查詢 revisions 資料。

**資料來源：** VA API `/api3/parametermeta_opssd`

**回傳格式：**
```json
{
  "success": true,
  "message": "Processed CID: 380075",
  "elapsed_seconds": 1.61,
  "statistics": {
    "total_items_retrieved": 158,
    "thread_pool_duration": 0.31
  },
  "data": {
    "Revenue": [
      {"pid": 48382, "sub_item": "YoY Growth"},
      {"pid": 48383, "sub_item": null}
    ],
    "EBITDA": [
      {"pid": 50021, "sub_item": "Margin"}
    ]
  }
}
```
''')
async def va_indicators(
    cid: int = Path(...,description='標普企業 CID'),
    db: AsyncSession = Depends(get_db)
):
    return await va_data_metrics_service.get_va_indicator_list(cid,db)

@router.get('/{cid}/revisions',summary='指標數據',response_model=VaResponse,
    description='''
查詢單一指標的歷史修正數據與未來預估值。

- **歷史值（Actual）：** 以年份或季度為 key，如 `2024`、`2024Q1`
- **預估值（Estimate）：** 僅包含當年及未來年度，date 帶有 `(f)` 標記，如 `2026(f)`、`2027Q1(f)`
- **去重邏輯：** 同一期間若有多筆 revision，保留最新一筆
- **資料分類：** 回傳分為 `annual`（年度）與 `quarterly`（季度）兩組

**資料來源：** VA API `/api3/revisions`

**回傳格式：**
```json
{
  "success": true,
  "message": "Processed CID: 380075, PID: 48382",
  "elapsed_seconds": 2.1,
  "statistics": {
    "total_items_retrieved": 55,
    "api_duration": 0.97
  },
  "data": {
    "annual": [
      {"date": "2023", "value": "-5.657618468227926"},
      {"date": "2024", "value": "41.41263212737691"},
      {"date": "2025", "value": "41.00535553625549"},
      {"date": "2026(f)", "value": "12.345678"},
      {"date": "2027(f)", "value": "8.901234"}
    ],
    "quarterly": [
      {"date": "2024Q1", "value": "29.069844042802053"},
      {"date": "2024Q2", "value": "38.25158658616919"},
      {"date": "2026Q1(f)", "value": "15.678"}
    ]
  }
}
```
''')
async def va_revisions(
    cid: int = Path(...,description='標普企業 CID'),
    pid: int = Query(...,description='指標 PID（可從 /metrics 取得）'),
    db: AsyncSession = Depends(get_read_db)
):
    return await va_data_metrics_service.get_revisions(cid,pid,db)

@router.get('/{cid}/revisions/batch',summary='多指標數據批次查詢',response_model=VaResponse,
    description='''
批次查詢多個指標的修正數據，所有 PID 請求**同時並行發送**（aiohttp async），大幅縮短多指標查詢時間。

- **使用方式：** `?pids=123&pids=456&pids=789`
- **回傳結構：** `data` 以 PID 為 key，每個 PID 下包含 `annual` 與 `quarterly`
- **資料處理邏輯：** 與單筆 `/revisions` 完全一致（過濾、period 解析、去重、預估值標記）

**資料來源：** VA API `/api3/revisions`（並行請求）

**回傳格式：**
```json
{
  "success": true,
  "message": "Processed CID: 380075, PIDs: 3",
  "elapsed_seconds": 3.2,
  "statistics": {
    "total_pids": 3,
    "total_items_retrieved": 165,
    "api_duration": 1.85
  },
  "data": {
    "48382": {
      "annual": [
        {"date": "2024", "value": "41.412"},
        {"date": "2026(f)", "value": "12.345"}
      ],
      "quarterly": [
        {"date": "2024Q1", "value": "29.069"}
      ]
    },
    "48383": {
      "annual": [...],
      "quarterly": [...]
    }
  }
}
```
''')
async def va_revisions_batch(
    cid: int = Path(...,description='標普企業 CID'),
    pids: List[int] = Query(...,description='指標 PID 列表（可從 /metrics 取得）'),
    db: AsyncSession = Depends(get_read_db)
):
    return await va_data_metrics_service.get_revisions_batch(cid,pids,db)
