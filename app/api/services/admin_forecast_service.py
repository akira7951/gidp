import io
import json
import logging
from datetime import date,datetime
from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select,func,delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
import pandas as pd

from app.models.forecast import ForecastReport,ForecastPeriodData,InvestmentBank
from app.utils.time import TimeService

logger = logging.getLogger(__name__)
templates = Jinja2Templates(directory='app/views')

BATCH_SIZE = 500  # 每批次 commit 筆數，避免大檔 timeout

def _clean(val):
    """空字串轉 None，避免資料庫型別錯誤"""
    if val is None or (isinstance(val,str) and val.strip() == ''):
        return None
    return val

def _derive_forecast_type(base_year_val)->str:
    """根據 forecast_base_year 自動判斷 annual / quarterly"""
    if not base_year_val:
        return 'quarterly'
    return 'annual' if 'Q' not in str(base_year_val).upper() else 'quarterly'


async def forecast_index(request: Request,db: AsyncSession):
    """主頁面：讀取所有報告列表（依 forecast_type 分為季預測 / 年預測）"""
    stmt = (
        select(ForecastReport)
        .options(selectinload(ForecastReport.bank))
        .order_by(ForecastReport.date_released.desc(),ForecastReport.id.desc())
    )
    result = await db.execute(stmt)
    reports = result.scalars().all()

    quarterly_reports = [r for r in reports if r.forecast_type != 'annual']
    annual_reports    = [r for r in reports if r.forecast_type == 'annual']

    # 讀取券商對照表 (僅啟用的)
    bank_stmt = (
        select(InvestmentBank)
        .where(InvestmentBank.is_active==1)
        .order_by(InvestmentBank.code)
    )
    bank_result = await db.execute(bank_stmt)
    banks = bank_result.scalars().all()

    # 券商管理用（含停用）
    all_bank_stmt = select(InvestmentBank).order_by(InvestmentBank.category, InvestmentBank.code)
    all_bank_result = await db.execute(all_bank_stmt)
    all_banks = all_bank_result.scalars().all()

    return templates.TemplateResponse(
        'forecast.html',
        {
            'request': request,
            'header_title': '法人財務預測',
            'quarterly_reports': quarterly_reports,
            'annual_reports': annual_reports,
            'stats': {
                'quarterly': len(quarterly_reports),
                'annual': len(annual_reports),
            },
            'banks': banks,
            'all_banks': all_banks
        }
    )


async def get_report_detail(report_id: int,db: AsyncSession)->dict:
    """取得單筆報告 + 所有期數明細"""
    stmt = (
        select(ForecastReport)
        .options(selectinload(ForecastReport.bank))
        .where(ForecastReport.id==report_id)
    )
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    if not report:
        return {'success': False,'message': '找不到該筆報告'}

    periods_stmt = (
        select(ForecastPeriodData)
        .where(ForecastPeriodData.report_id==report_id)
        .order_by(ForecastPeriodData.period_index)
    )
    periods_result = await db.execute(periods_stmt)
    periods = periods_result.scalars().all()

    return {
        'success': True,
        'data': {
            'id': report.id,
            'stock_code': report.stock_code,
            'forecast_type': report.forecast_type,
            'forecast_base_year': report.forecast_base_year,
            'date_released': report.date_released.isoformat() if report.date_released else None,
            'investment_bank_id': report.investment_bank_id,
            'investment_bank': report.bank.name if report.bank else None,
            'type_of_inv_bank': report.bank.type_code if report.bank else None,
            'point_of_view': report.point_of_view,
            'created_by': report.created_by,
            'updated_by': report.updated_by,
            'created_at': str(report.created_at) if report.created_at else None,
            'updated_at': str(report.updated_at) if report.updated_at else None,
            'periods': [
                {
                    'id': p.id,
                    'period_index': p.period_index,
                    'eps': float(p.eps) if p.eps is not None else None,
                    'revenue': float(p.revenue) if p.revenue is not None else None,
                    'gross_margin': float(p.gross_margin) if p.gross_margin is not None else None,
                    'operating_margin': float(p.operating_margin) if p.operating_margin is not None else None,
                }
                for p in periods
            ]
        }
    }


async def create_report(payload: dict,db: AsyncSession)->dict:
    """新增報告 + 期數明細"""
    try:
        report = ForecastReport(
            stock_code=payload['stock_code'],
            forecast_type=_derive_forecast_type(payload.get('forecast_base_year')),
            forecast_base_year=_clean(payload.get('forecast_base_year')),
            date_released=_clean(payload.get('date_released')),
            investment_bank_id=payload.get('investment_bank_id') or None,
            point_of_view=_clean(payload.get('point_of_view')),
            created_by=payload.get('created_by','System'),
            updated_by=payload.get('created_by','System'),
        )
        db.add(report)
        await db.flush()

        for p in payload.get('periods',[]):
            period = ForecastPeriodData(
                report_id=report.id,
                period_index=p.get('period_index'),
                eps=p.get('eps'),
                revenue=p.get('revenue'),
                gross_margin=p.get('gross_margin'),
                operating_margin=p.get('operating_margin'),
            )
            db.add(period)

        await db.commit()
        return {'success': True,'message': '新增成功','data': {'id': report.id}}
    except Exception as e:
        await db.rollback()
        logger.error(f'[Forecast] Create failed: {e}')
        return {'success': False,'message': f'新增失敗: {str(e)}'}


async def update_report(report_id: int,payload: dict,db: AsyncSession)->dict:
    """更新報告主表 + 重建期數明細"""
    try:
        stmt = select(ForecastReport).where(ForecastReport.id==report_id)
        result = await db.execute(stmt)
        report = result.scalar_one_or_none()
        if not report:
            return {'success': False,'message': '找不到該筆報告'}

        report.stock_code = payload.get('stock_code',report.stock_code)
        report.forecast_type = _derive_forecast_type(payload.get('forecast_base_year')) or report.forecast_type
        report.forecast_base_year = _clean(payload.get('forecast_base_year')) or report.forecast_base_year
        report.date_released = _clean(payload.get('date_released')) or report.date_released
        if 'investment_bank_id' in payload:
            report.investment_bank_id = payload.get('investment_bank_id') or None
        report.point_of_view = _clean(payload.get('point_of_view')) or report.point_of_view
        report.updated_by = payload.get('updated_by',report.updated_by)

        # 刪除舊明細，重建新的
        await db.execute(
            delete(ForecastPeriodData).where(ForecastPeriodData.report_id==report_id)
        )
        for p in payload.get('periods',[]):
            period = ForecastPeriodData(
                report_id=report_id,
                period_index=p.get('period_index'),
                eps=p.get('eps'),
                revenue=p.get('revenue'),
                gross_margin=p.get('gross_margin'),
                operating_margin=p.get('operating_margin'),
            )
            db.add(period)

        await db.commit()
        return {'success': True,'message': '更新成功'}
    except Exception as e:
        await db.rollback()
        logger.error(f'[Forecast] Update failed: {e}')
        return {'success': False,'message': f'更新失敗: {str(e)}'}


async def delete_report(report_id: int,db: AsyncSession)->dict:
    """刪除報告（cascade 會自動刪除明細）"""
    try:
        stmt = select(ForecastReport).where(ForecastReport.id==report_id)
        result = await db.execute(stmt)
        report = result.scalar_one_or_none()
        if not report:
            return {'success': False,'message': '找不到該筆報告'}

        await db.delete(report)
        await db.commit()
        return {'success': True,'message': '刪除成功'}
    except Exception as e:
        await db.rollback()
        logger.error(f'[Forecast] Delete failed: {e}')
        return {'success': False,'message': f'刪除失敗: {str(e)}'}


async def toggle_publish(report_id: int,db: AsyncSession)->dict:
    """切換釋出狀態"""
    try:
        stmt = select(ForecastReport).where(ForecastReport.id==report_id)
        result = await db.execute(stmt)
        report = result.scalar_one_or_none()
        if not report:
            return {'success': False,'message': '找不到該筆報告'}

        new_val = 0 if report.is_published == 1 else 1
        report.is_published = new_val
        await db.commit()
        return {
            'success': True,
            'message': '已釋出' if new_val == 1 else '已取消釋出',
            'data': {'is_published': new_val}
        }
    except Exception as e:
        await db.rollback()
        logger.error(f'[Forecast] Toggle publish failed: {e}')
        return {'success': False,'message': f'操作失敗: {str(e)}'}


async def bulk_publish_all(forecast_type: str, db: AsyncSession) -> dict:
    """一鍵釋出：將指定 forecast_type 的所有未釋出報告設為已釋出"""
    try:
        stmt = (
            select(ForecastReport)
            .where(ForecastReport.is_published == 0)
        )
        if forecast_type == 'annual':
            stmt = stmt.where(ForecastReport.forecast_type == 'annual')
        else:
            stmt = stmt.where(ForecastReport.forecast_type != 'annual')

        result = await db.execute(stmt)
        reports = result.scalars().all()

        if not reports:
            return {'success': True, 'message': '沒有需要釋出的報告', 'data': {'count': 0}}

        for r in reports:
            r.is_published = 1

        await db.commit()
        label = '年預測' if forecast_type == 'annual' else '季預測'
        return {
            'success': True,
            'message': f'已成功釋出 {len(reports)} 筆{label}報告',
            'data': {'count': len(reports)}
        }
    except Exception as e:
        await db.rollback()
        logger.error(f'[Forecast] Bulk publish failed: {e}')
        return {'success': False, 'message': f'操作失敗: {str(e)}'}

def _parse_date_released(val)-> date | None:
    """解析 DateReleased 欄位（支援 20230703 / 2023-07-03 / datetime 格式）"""
    if val is None or (isinstance(val,str) and val.strip() == ''):
        return None
    if isinstance(val,date):
        return val
    if isinstance(val,datetime):
        return val.date()
    s = str(val).strip()
    for fmt in ('%Y%m%d','%Y-%m-%d','%Y/%m/%d'):
        try:
            return datetime.strptime(s,fmt).date()
        except ValueError:
            continue
    return None

def _clean(val: str)->str | None:
    """清理字串 空字串回傳 None"""
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None

def _safe_float(val):
    """安全轉換為 float 空值回傳 None"""
    if val is None:
        return None
    if isinstance(val,str):
        val = val.strip()
        if val == '':
            return None
    try:
        f = float(val)
        if pd.isna(f):
            return None
        return f
    except (ValueError,TypeError):
        return None

async def import_file(file_bytes: bytes,filename: str,created_by: str,db: AsyncSession):
    """
    匯入 CSV 或 XLSX 檔案到 ForecastReport + ForecastPeriodData。
    Async generator：每批 commit 後 yield NDJSON 進度事件。
    事件格式：
      {"type":"progress","imported":500,"total":7419,"skipped":0}
      {"type":"done","success":true,"message":"...","data":{...}}
    """
    errors = []
    imported = 0
    skipped = 0

    # 讀取檔案
    try:
        lower = filename.lower()
        if lower.endswith('.xlsx') or lower.endswith('.xls'):
            df = pd.read_excel(io.BytesIO(file_bytes),dtype=str)
        else:
            text = None
            for enc in ('utf-8-sig','utf-8','big5','gbk','latin1'):
                try:
                    text = file_bytes.decode(enc)
                    break
                except (UnicodeDecodeError,LookupError):
                    continue
            if text is None:
                yield json.dumps({'type':'done','success':False,'message':'無法偵測檔案編碼，請使用 UTF-8 格式'}) + '\n'
                return
            df = pd.read_csv(io.StringIO(text),dtype=str)
    except Exception as e:
        logger.error(f'[Forecast] Import file parse error: {e}')
        yield json.dumps({'type':'done','success':False,'message':f'檔案解析失敗: {str(e)}'}) + '\n'
        return

    total_rows = len(df)
    if total_rows == 0:
        yield json.dumps({'type':'done','success':False,'message':'檔案中沒有資料'}) + '\n'
        return

    # 欄位名稱正規化
    df.columns = [c.strip() for c in df.columns]

    # 確認必要欄位
    if 'StockCode' not in df.columns:
        yield json.dumps({'type':'done','success':False,'message':'缺少必要欄位: StockCode'}) + '\n'
        return

    # 按位置取出欄位
    col_list = list(df.columns)
    num_cols = len(col_list)
    batch_count = 0

    # 預載券商名稱 → ID 對照表（一次查詢，避免每行都查 DB）
    bank_result = await db.execute(select(InvestmentBank.id,InvestmentBank.name))
    bank_name_map = {row.name: row.id for row in bank_result.all()}
    logger.info(f'[Forecast] Loaded {len(bank_name_map)} investment bank mappings')

    # 統一匯入時間戳（所有匯入資料共用同一個建立時間）
    import_time = TimeService.taipei_now()

    # 通知前端開始處理
    yield json.dumps({'type':'start','total':total_rows}) + '\n'

    try:
        for row_idx, row in df.iterrows():
            line_num = row_idx+2

            stock_code = str(row.iloc[0]).strip() if pd.notna(row.iloc[0]) else ''
            if not stock_code:
                errors.append({'line': line_num,'reason': 'StockCode 為空'})
                skipped+=1
                continue

            # header fields
            forecast_base_year = _clean(row.iloc[1]) if pd.notna(row.iloc[1]) else None
            date_released = _parse_date_released(row.iloc[2]) if pd.notna(row.iloc[2]) else None
            bank_name = _clean(row.iloc[3]) if pd.notna(row.iloc[3]) else None
            # 透過預載對照表查找 ID (跳過第5欄 type_of_inv_bank，已由 FK 取代)
            bank_id = bank_name_map.get(bank_name) if bank_name else None
            point_of_view = _clean(row.iloc[5]) if pd.notna(row.iloc[5]) else None

            # 建立主表
            report = ForecastReport(
                stock_code=stock_code,
                forecast_type=_derive_forecast_type(forecast_base_year),
                forecast_base_year=forecast_base_year,
                date_released=date_released,
                investment_bank_id=bank_id,
                point_of_view=point_of_view,
                is_published=1,
                created_by=created_by,
                updated_by=created_by,
                created_at=import_time,
                updated_at=import_time,
            )
            db.add(report)
            await db.flush()

            # 解析 5 期數據（位置 6~25，每指標 5 欄）
            for p_idx in range(5):
                eps_col = 6+p_idx
                rev_col = 11+p_idx
                gm_col = 16+p_idx
                opm_col = 21+p_idx

                eps = _safe_float(row.iloc[eps_col]) if eps_col < num_cols else None
                rev = _safe_float(row.iloc[rev_col]) if rev_col < num_cols else None
                gm = _safe_float(row.iloc[gm_col]) if gm_col < num_cols else None
                opm = _safe_float(row.iloc[opm_col]) if opm_col < num_cols else None

                if any(v is not None for v in [eps,rev,gm,opm]):
                    period = ForecastPeriodData(
                        report_id=report.id,
                        period_index=p_idx+1,
                        eps=eps,
                        revenue=rev,
                        gross_margin=gm,
                        operating_margin=opm,
                        created_at=import_time,
                        updated_at=import_time,
                    )
                    db.add(period)

            imported+=1
            batch_count+=1

            # 分批 commit + yield 進度
            if batch_count >= BATCH_SIZE:
                await db.commit()
                batch_count = 0
                logger.info(f'[Forecast] Import batch committed: {imported}/{total_rows}')
                yield json.dumps({'type':'progress','imported':imported,'total':total_rows,'skipped':skipped}) + '\n'

        # commit 剩餘
        if batch_count > 0:
            await db.commit()

    except Exception as e:
        await db.rollback()
        logger.error(f'[Forecast] Import DB error at row ~{imported+skipped+1}: {e}')
        yield json.dumps({
            'type':'done','success':False,
            'message':f'資料庫寫入失敗（已成功 {imported} 筆）: {str(e)}',
            'data':{'total':total_rows,'imported':imported,'skipped':skipped,'errors':errors}
        }) + '\n'
        return

    yield json.dumps({
        'type':'done','success':True,
        'message':f'匯入完成：共 {total_rows} 筆，成功 {imported} 筆，略過 {skipped} 筆',
        'data':{
            'total':total_rows,
            'imported':imported,
            'skipped':skipped,
            'error_count':len(errors),
            'errors':errors[:50]
        }
    }) + '\n'


# ═══════════════════════════════════════════════
#  InvestmentBank CRUD
# ═══════════════════════════════════════════════

async def list_banks(db: AsyncSession) -> dict:
    """列出所有券商"""
    stmt = select(InvestmentBank).order_by(InvestmentBank.category, InvestmentBank.code)
    result = await db.execute(stmt)
    banks = result.scalars().all()
    return {
        'success': True,
        'data': [
            {
                'id': b.id,
                'code': b.code,
                'name': b.name,
                'full_name': b.full_name,
                'category': b.category,
                'type_code': b.type_code,
                'is_active': b.is_active,
            }
            for b in banks
        ]
    }


async def create_bank(payload: dict, db: AsyncSession) -> dict:
    """新增券商"""
    try:
        code = (payload.get('code') or '').strip()
        name = (payload.get('name') or '').strip()
        category = (payload.get('category') or '').strip()
        if not code or not name or not category:
            return {'success': False, 'message': '代碼、簡稱、類型為必填'}

        # 檢查 code 唯一性
        exists = await db.execute(select(InvestmentBank).where(InvestmentBank.code == code))
        if exists.scalar_one_or_none():
            return {'success': False, 'message': f'券商代碼 {code} 已存在'}

        type_code = f'{category}{code}'
        bank = InvestmentBank(
            code=code,
            name=name,
            full_name=_clean(payload.get('full_name')),
            category=category,
            type_code=type_code,
            is_active=int(payload.get('is_active', 1)),
        )
        db.add(bank)
        await db.commit()
        await db.refresh(bank)
        return {
            'success': True,
            'message': f'已新增券商「{name}」',
            'data': {
                'id': bank.id, 'code': bank.code, 'name': bank.name,
                'full_name': bank.full_name, 'category': bank.category,
                'type_code': bank.type_code, 'is_active': bank.is_active,
            }
        }
    except Exception as e:
        await db.rollback()
        logger.error(f'[Bank] Create failed: {e}')
        return {'success': False, 'message': f'新增失敗: {str(e)}'}


async def update_bank(bank_id: int, payload: dict, db: AsyncSession) -> dict:
    """更新券商"""
    try:
        stmt = select(InvestmentBank).where(InvestmentBank.id == bank_id)
        result = await db.execute(stmt)
        bank = result.scalar_one_or_none()
        if not bank:
            return {'success': False, 'message': '找不到該券商'}

        code = (payload.get('code') or '').strip()
        name = (payload.get('name') or '').strip()
        category = (payload.get('category') or '').strip()
        if not code or not name or not category:
            return {'success': False, 'message': '代碼、簡稱、類型為必填'}

        # 檢查 code 唯一性 (排除自己)
        dup = await db.execute(
            select(InvestmentBank).where(InvestmentBank.code == code, InvestmentBank.id != bank_id)
        )
        if dup.scalar_one_or_none():
            return {'success': False, 'message': f'券商代碼 {code} 已被其他券商使用'}

        bank.code = code
        bank.name = name
        bank.full_name = _clean(payload.get('full_name'))
        bank.category = category
        bank.type_code = f'{category}{code}'
        bank.is_active = int(payload.get('is_active', bank.is_active))
        await db.commit()
        return {
            'success': True,
            'message': f'已更新券商「{name}」',
            'data': {
                'id': bank.id, 'code': bank.code, 'name': bank.name,
                'full_name': bank.full_name, 'category': bank.category,
                'type_code': bank.type_code, 'is_active': bank.is_active,
            }
        }
    except Exception as e:
        await db.rollback()
        logger.error(f'[Bank] Update failed: {e}')
        return {'success': False, 'message': f'更新失敗: {str(e)}'}


async def delete_bank(bank_id: int, db: AsyncSession) -> dict:
    """刪除券商"""
    try:
        stmt = select(InvestmentBank).where(InvestmentBank.id == bank_id)
        result = await db.execute(stmt)
        bank = result.scalar_one_or_none()
        if not bank:
            return {'success': False, 'message': '找不到該券商'}

        # 檢查是否有報告關聯
        ref = await db.execute(
            select(func.count()).select_from(ForecastReport).where(ForecastReport.investment_bank_id == bank_id)
        )
        cnt = ref.scalar()
        if cnt and cnt > 0:
            return {'success': False, 'message': f'該券商仍有 {cnt} 筆報告關聯，無法刪除'}

        await db.delete(bank)
        await db.commit()
        return {'success': True, 'message': f'已刪除券商「{bank.name}」'}
    except Exception as e:
        await db.rollback()
        logger.error(f'[Bank] Delete failed: {e}')
        return {'success': False, 'message': f'刪除失敗: {str(e)}'}

