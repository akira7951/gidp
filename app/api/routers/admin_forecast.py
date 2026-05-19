from fastapi import APIRouter,Depends,Request,HTTPException,status,UploadFile,File,Form
from fastapi.responses import HTMLResponse,JSONResponse,StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_read_db,get_db
from app.api.services import admin_forecast_service
from app.models.forecast import ForecastReport

router = APIRouter()

def require_permission(request: Request, key: str):
    """檢查使用者是否擁有指定的子權限"""
    perms = getattr(request.state, 'permissions', set())
    if key not in perms:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f'缺少權限: {key}'
        )

def _derive_type_from_base_year(base_year_val) -> str:
    """從 forecast_base_year 判斷 annual / quarterly"""
    if not base_year_val:
        return 'quarterly'
    return 'annual' if 'Q' not in str(base_year_val).upper() else 'quarterly'

async def _get_report_type(db: AsyncSession, report_id: int) -> str:
    """查詢報告的 forecast_type"""
    stmt = select(ForecastReport.forecast_type).where(ForecastReport.id == report_id)
    result = await db.execute(stmt)
    ft = result.scalar_one_or_none()
    if ft is None:
        raise HTTPException(status_code=404, detail='報告不存在')
    return ft


@router.get('',summary='Forecast index',response_class=HTMLResponse)
async def forecast_index(
    request: Request,
    db: AsyncSession = Depends(get_read_db)
):
    return await admin_forecast_service.forecast_index(request=request,db=db)

# ═══ InvestmentBank CRUD ═══
@router.get('/banks',summary='List all banks')
async def list_banks(
    request: Request,
    db: AsyncSession = Depends(get_read_db)
):
    result = await admin_forecast_service.list_banks(db=db)
    return JSONResponse(content=result)

@router.post('/banks',summary='Create bank')
async def create_bank(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    require_permission(request, 'forecast_bank_create')
    payload = await request.json()
    result = await admin_forecast_service.create_bank(payload=payload,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_201_CREATED if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.put('/banks/{bank_id}',summary='Update bank')
async def update_bank(
    bank_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    require_permission(request, 'forecast_bank_edit')
    payload = await request.json()
    result = await admin_forecast_service.update_bank(bank_id=bank_id,payload=payload,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_200_OK if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.delete('/banks/{bank_id}',summary='Delete bank')
async def delete_bank(
    bank_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    require_permission(request, 'forecast_bank_delete')
    result = await admin_forecast_service.delete_bank(bank_id=bank_id,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_200_OK if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.patch('/bulk-publish',summary='Bulk publish all unpublished reports by type')
async def bulk_publish(
    request: Request,
    forecast_type: str = 'quarterly',
    db: AsyncSession = Depends(get_db)
):
    perm_key = f'forecast_{forecast_type}_bulk_publish'
    require_permission(request, perm_key)
    result = await admin_forecast_service.bulk_publish_all(forecast_type=forecast_type,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_200_OK if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.get('/{report_id}',summary='Get report detail')
async def get_report_detail(
    report_id: int,
    request: Request,
    db: AsyncSession = Depends(get_read_db)
):
    ft = await _get_report_type(db, report_id)
    require_permission(request, f'forecast_{ft}_view')
    result = await admin_forecast_service.get_report_detail(report_id=report_id,db=db)
    return JSONResponse(content=result)

@router.post('',summary='Create report')
async def create_report(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    payload = await request.json()
    ft = _derive_type_from_base_year(payload.get('forecast_base_year'))
    require_permission(request, f'forecast_{ft}_create')
    # 自動帶入操作者帳號
    if hasattr(request.state,'user') and request.state.user:
        payload['created_by'] = request.state.user.get('name') or request.state.user.get('sub') or 'System'
    else:
        payload['created_by'] = 'System'
    result = await admin_forecast_service.create_report(payload=payload,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_201_CREATED if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.put('/{report_id}',summary='Update report')
async def update_report(
    report_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    ft = await _get_report_type(db, report_id)
    require_permission(request, f'forecast_{ft}_edit')
    payload = await request.json()
    if hasattr(request.state,'user') and request.state.user:
        payload['updated_by'] = request.state.user.get('name') or request.state.user.get('sub') or 'System'
    result = await admin_forecast_service.update_report(report_id=report_id,payload=payload,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_200_OK if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.delete('/{report_id}',summary='Delete report')
async def delete_report(
    report_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    ft = await _get_report_type(db, report_id)
    require_permission(request, f'forecast_{ft}_delete')
    result = await admin_forecast_service.delete_report(report_id=report_id,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_200_OK if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.patch('/{report_id}/publish',summary='Toggle publish status')
async def toggle_publish(
    report_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    ft = await _get_report_type(db, report_id)
    require_permission(request, f'forecast_{ft}_publish')
    result = await admin_forecast_service.toggle_publish(report_id=report_id,db=db)
    return JSONResponse(content=result,status_code=status.HTTP_200_OK if result['success'] else status.HTTP_400_BAD_REQUEST)

@router.post('/import',summary='Import CSV/XLSX')
async def import_file(
    request: Request,
    file: UploadFile = File(...),
    forecast_type: str = Form('quarterly'),
    db: AsyncSession = Depends(get_db)
):
    perm_key = f'forecast_{forecast_type}_import'
    require_permission(request, perm_key)

    # 驗證檔案類型
    filename = file.filename or ''
    lower = filename.lower()
    if not (lower.endswith('.csv') or lower.endswith('.xlsx') or lower.endswith('.xls')):
        return JSONResponse(
            content={'success': False,'message': '僅支援 .csv / .xlsx / .xls 格式'},
            status_code=status.HTTP_400_BAD_REQUEST
        )

    # 驗證檔案大小 (10MB)
    file_bytes = await file.read()
    if len(file_bytes) > 10 * 1024 * 1024:
        return JSONResponse(
            content={'success': False,'message': '檔案大小超過 10MB 限制'},
            status_code=status.HTTP_400_BAD_REQUEST
        )

    # 取得操作者名稱
    if hasattr(request.state,'user') and request.state.user:
        created_by = request.state.user.get('name') or request.state.user.get('sub') or 'System'
    else:
        created_by = 'System'

    # 串流回應：service 是 async generator，每批 yield NDJSON 進度
    return StreamingResponse(
        admin_forecast_service.import_file(
            file_bytes=file_bytes,
            filename=filename,
            created_by=created_by,
            db=db
        ),
        media_type='text/plain; charset=utf-8'
    )
