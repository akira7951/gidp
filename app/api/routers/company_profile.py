from fastapi import APIRouter,Depends,Path,Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.commonResponse import AppResponse
from app.core.database import get_db,get_read_db
from app.api.services import company_profile_service

router = APIRouter()

@router.get('/company/{cid}/description',summary='取得公司介紹(支援中文&英文)',response_model=AppResponse)
async def get_company_description(
    cid: int = Path(...,description='公司 ID'),
    lang: str = Query('zh-TW',description='語系：zh-TW 或 en'),
    db: AsyncSession = Depends(get_db)
):
    """
    取得企業簡介內容，包含短版與長版說明，系統會依語系參數自動回傳適當的內容
    
    ### 📘 功能說明
    - 支援公司介紹短版（short）與長版（long）
    - 自動依語系回傳內容（中文 / 英文）
    - 若無對應語系資料，自動進行 fallback
    
    ### 🔧 請求參數
    - `cid`：公司 ID
    - `lang`：語系選擇，預設 `zh-TW`，可用：  
      - `zh-TW`
      - `en`
    
    ### 📤 回傳範例（AppResponse.data）
    ```json
    {
      "company_id": 380075,
      "lang": "zh-TW",
      "short_description": "台積電及其子公司在台灣...",
      "long_description": "台積電利用其製造工藝，根據客戶提供的專有積體電路設計..."
    }
    ```
    
    ### ⚠️ 錯誤案例
    - 404 → No description found for this company
    """
    return await company_profile_service.company_description_translate(cid,lang,db)

@router.get('/company/{cid}/description/stream',summary='取得公司介紹(支援中文&英文) stream')
async def get_company_description_stream(
    cid: int = Path(...,description='公司 ID'),
    lang: str = Query('zh-TW',description='語系：zh-TW 或 en')
):
    """
    取得企業簡介內容 (Streaming Mode)

    ### 📘 功能說明
    資料會一段一段回傳，前端需使用 `TextDecoder` 讀取。
    
    ### 📤 回傳格式 (NDJSON - 每行一個 JSON)
    ```json
    {"section": "short", "content": "台積電", "is_finished": false}
    {"section": "short", "content": "是一家", "is_finished": false}
    {"section": "short", "content": "", "is_finished": true}
    {"section": "long", "content": "台積電...", "is_finished": false}
    ```
    """
    
    data_generator = company_profile_service.company_description_translate_stream(cid,lang)
    
    return StreamingResponse(
        data_generator,
        media_type='text/event-stream',
        headers={
            'X-Accel-Buffering': 'no',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
        }
    )

@router.get('/company/{cid}/events',summary='取得公司事件',response_model=AppResponse)
async def get_company_events(
  cid: int = Path(...,description='公司 ID'),
  event_type = Query(...,description='historical 事件 or upcoming 未來事件'),
  db: AsyncSession = Depends(get_read_db)
):
    """
    取得企業事件內容
    
    ### 📘 功能說明
    - 支援公司事件標題、內容、日期、類型
    
    ### 🔧 請求參數
    - `cid`：公司 ID
    - `event_type`：事件選擇：  
      - `historical` 事件
      - `upcoming` 未來事件

    ### 📤 回傳範例（AppResponse.data）
    ```json
    {
      "headline": "Taiwan Semiconductor Manufacturing Company Limited...", # 事件標題
      "summary": "Taiwan Semiconductor Manufacturing Company Limited Board...", # 事件內容摘要
      "announce_at": "2025-11-12T11:14:00", # 公告日期
      "announce_at_utc": "2025-11-12T11:14:00", # 公告時間
      "created_at_utc": "2025-11-26T20:45:00", # 寫入系統時間
      "updated_at_utc": "2025-11-26T20:47:00", # 最後修改時間
      "event_at_utc": "2025-11-12T11:14:00", # 事件主要日期
      "event_type": "Dividend Increases" # 事件類型
    }
    ```

    ### ⚠️ 錯誤案例
    - 404 → No corporate events found for the specified company
    """
    return await company_profile_service.corporate_events(cid,event_type,db)

@router.get('/company/{cid}/products',summary='取得公司產品',response_model=AppResponse)
async def get_company_products(
  cid: int = Path(...,description='公司 ID'),
  db: AsyncSession = Depends(get_read_db)
):
    """
    取得企業產品內容
    
    ### 📘 功能說明
    - 支援公司產品名稱與描述

    ### 🔧 請求參數
    - `cid`：公司 ID
    
    ### 📤 回傳範例（AppResponse.data）
    ```json
    {
      "title": "Bipolar Complementary Metal Oxide Silicon Semiconductors", # 標題
      "desp": "Bipolar complementary metal oxide silicon (“BiCMOS”, which uses CMOS transistors in conjunction with bipolar junction transistor) mixed-signal." # 內容
    },
    ```
    
    ### ⚠️ 錯誤案例
    - 404 → No product information found for company_id={cid}
    """
    return await company_profile_service.company_products(cid,db)

@router.get('/company/{cid}/competitor',summary='取得公司競爭者',response_model=AppResponse)
async def get_company_competitors(
  cid: int = Path(...,description='公司 ID'),
  db: AsyncSession = Depends(get_read_db)
):
    """
    取得企業競爭者名單
    
    ### 📘 功能說明
    - 支援公司產品名稱與描述
    
    ### 🔧 請求參數
    - `cid`：公司 ID
    """
  
    return await company_profile_service.get_company_competitors(cid,db)
