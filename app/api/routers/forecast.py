from fastapi import APIRouter,Depends,Path,Query
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.commonResponse import AppResponse
from app.core.database import get_read_db
from app.api.services import forecast_service

router = APIRouter()

@router.get('/forecast/{stock_code}',summary='取得預估值',response_model=AppResponse)
async def get_forecast(
    stock_code: str = Path(...,description='股票代號'),
    type: str = Query(...,description='annual or quarterly'),
    start_date_released: Optional[str] = Query(None,description='起始發布日期'),
    end_date_released: Optional[str] = Query(None,description='結束發布日期'),
    sort: Optional[str] = Query(default='asc',description='排序 asc or desc'),
    db: AsyncSession = Depends(get_read_db)
):
    """
    查詢單一股票的各研究機構預估值

    根據股票代號與預測類型，回傳所有已釋出（is_published=1）的法人預測報告，
    包含各期 EPS、營收、毛利率、營業利益率等財務預估數據。

    ---

    ### Parameters

    | 參數 | 類型 | 必填 | 說明 |
    |------|------|------|------|
    | `stock_code` | string | ✅ | 股票代號，例如 `2330`、`2317` |
    | `type` | string | ✅ | 預測類型：`annual`（年預測）或 `quarterly`（季預測） |
    | `start_date_released` | string | ❌ | 發布日期起始篩選，格式 `YYYY-MM-DD` |
    | `end_date_released` | string | ❌ | 發布日期結束篩選，格式 `YYYY-MM-DD` |
    | `sort` | string | ❌ | 排序方向：`asc`（預設，由舊到新）或 `desc`（由新到舊） |

    ### Response Schema

    ```json
    {
      "success": true,
      "message": "Retrieved 5 forecast reports for 2330",
      "elapsed_seconds": 0.038,
      "data": {
        "total": 5,
        "reports": [
          {
            "id": 14935,
            "stock_code": "2330",
            "forecast_base_year": "2026",
            "date_released": "2026-04-17",
            "investment_bank": "統一",
            "type_of_inv_bank": "本土A10",
            "point_of_view": "樂觀",
            "periods": [
              {
                "period_index": 1,
                "eps": 97.68,
                "revenue": 5229678.0,
                "gross_margin": 65.22,
                "operating_margin": 56.80
              }
            ]
          }
        ]
      }
    }
    ```

    ### Error Codes

    | HTTP Status | Detail |
    |-------------|--------|
    | 400 | `stock_code is required` |
    | 400 | `stock_code must not exceed 10 characters` |
    | 400 | `Invalid type parameter, must be annual or quarterly` |
    | 400 | `Invalid start_date_released format, expected YYYY-MM-DD` |
    | 400 | `Invalid end_date_released format, expected YYYY-MM-DD` |
    | 400 | `start_date_released must not be later than end_date_released` |
    | 400 | `Invalid sort parameter, must be asc or desc` |
    | 404 | `No forecast reports found for stock_code {stock_code}` |
    | 500 | `Query failed, please try again later` |
    """
    return await forecast_service.get_forecast(
        stock_code=stock_code,
        type=type,
        start_date=start_date_released,
        end_date=end_date_released,
        sort=sort,
        db=db
    )
