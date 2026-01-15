from fastapi import Request,HTTPException,status
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,delete,update,insert
import time

from app.utils.time import TimeService
from app.models.company import Company
from app.models.business_description import BusinessDescription
from app.models.business_description_long import BusinessDescriptionLong
from app.models.business_description_translate import BusinessDescriptionTranslate

templates = Jinja2Templates(directory='app/views')

# view 企業簡介翻譯
async def description_translate_index(request: Request,db: AsyncSession)->Jinja2Templates:
    stmt = (
        select(BusinessDescriptionTranslate,Company.company_name)
        .outerjoin(Company,BusinessDescriptionTranslate.cid==Company.company_id)
        .order_by(BusinessDescriptionTranslate.id.desc())
    )
    
    result = await db.execute(stmt)
    rows = result.all()
    
    data_list = []
    for bdt,c_name in rows:
        bdt.company_name = c_name if c_name else 'Unknow Company' # 處理可能為 None 的情況
        data_list.append(bdt)
    
    return templates.TemplateResponse(
        'desp_translate_schedule.html',
        {
            'request': request,
            'header_title': '公司介紹翻譯排程',
            'schedules': data_list
        }
    )

# 單筆新增
async def add_single_schedule(cid: int,db: AsyncSession):
    try:
        stmt_check = select(BusinessDescriptionTranslate).where(BusinessDescriptionTranslate.cid==cid)
        result = await db.execute(stmt_check)
        if result.scalar():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f'公司 ID {cid} 已存在於排程中'
            )

        stmt_company = select(Company).where(Company.company_id==cid)
        res_company = await db.execute(stmt_company)
        if not res_company.scalar():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='公司 ID 不存在'
            )

        now = TimeService.taipei_now()

        new_schedule = BusinessDescriptionTranslate(
            cid=cid,
            is_modified=0,
            created_at=now,
            updated_at=now
        )
        db.add(new_schedule)
        await db.commit()

        return {'success': True,'message': f'新增 {cid} 完成'}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Error: {str(e)}'
        )

# 批次新增
async def add_batch_schedules(cids: list[int],db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        if not cids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='未提供 CID List'
            )
            
        unique_input_cids = list(set(cids))
        total_input = len(unique_input_cids)
        total_new_count = 0
        
        BATCH_SIZE = 5000
        now = TimeService.taipei_now()
        
        for i in range(0,total_input,BATCH_SIZE):
            chunk_cids = unique_input_cids[i:i+BATCH_SIZE]
            
            stmt_check = select(BusinessDescriptionTranslate.cid).where(
                BusinessDescriptionTranslate.cid.in_(chunk_cids)
            )
            result = await db.execute(stmt_check)
            existing_in_chunk = set(result.scalars().all())
            
            to_insert_cids = [cid for cid in chunk_cids if cid not in existing_in_chunk]
            
            if not to_insert_cids:
                continue
            
            insert_data = [
                {
                    'cid': cid,
                    'is_modified': 0,
                    'created_at': now,
                    'updated_at': now
                }
                for cid in to_insert_cids
            ]
            
            await db.execute(
                insert(BusinessDescriptionTranslate),
                insert_data
            )
            
            total_new_count+=len(to_insert_cids)
        
        await db.commit()
        
        skipped_count = total_input-total_new_count
        msg = f'完成新增 {total_new_count} 筆資料'
        if skipped_count > 0:
            msg += f' (已略過 {skipped_count} 筆重複資料)'
        
        return {
            'success': True,
            'message': msg,
            'elapsed_seconds': round(time.perf_counter()-start_time,3)
        }
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Error: {str(e)}'
        )

# 批次刪除
async def delete_batch_schedules(cids: list[int],db: AsyncSession):
    try:
        if not cids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail='未提供 CID List'
            )
        
        stmt = delete(BusinessDescriptionTranslate).where(BusinessDescriptionTranslate.cid.in_(cids))
        result = await db.execute(stmt)
        await db.commit()
        
        del_cnt = result.rowcount
        
        if del_cnt == 0: return {'success': True,'message': '無符合的資料可刪除'}
        
        return {'success': True,'message': f'批次刪除完成，共移除 {del_cnt} 筆資料'}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Error: {str(e)}'
        )

#全部刪除
async def delete_all_schedules(db: AsyncSession):
    try:
        stmt = delete(BusinessDescriptionTranslate)
        result = await db.execute(stmt)
        await db.commit()
        return {'success': True,'message': f'已清空所有排程 (共 {result.rowcount} 筆)'}
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Error: {str(e)}'
        )

# 單筆刪除
async def delete_single_schedule(cid: int,db: AsyncSession):
    try:
        stmt = delete(BusinessDescriptionTranslate).where(BusinessDescriptionTranslate.cid==cid)
        result = await db.execute(stmt)
        await db.commit()
        
        if result.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='找不到該排程 ID'
            )
        
        return {'success': True,'message': '刪除完成'}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Error: {str(e)}'
        )

# preview 公司介紹
async def get_company_description(cid: int,db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        stmt = (
            select(
                Company.company_id,
                BusinessDescription.description.label('short_desc'),
                BusinessDescription.description_zh.label('short_desc_zh'),
                BusinessDescriptionLong.description.label('long_desc'),
                BusinessDescriptionLong.description_zh.label('long_desc_zh')
            )
            .select_from(Company)
            .join(BusinessDescription,Company.company_id==BusinessDescription.company_id,isouter=True)
            .join(BusinessDescriptionLong,Company.company_id==BusinessDescriptionLong.company_id,isouter=True)
            .where(BusinessDescription.company_id==cid)
        )
        
        result = await db.execute(stmt)
        row = result.first()
        
        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Company not found'
            )
        
        field_map = {
            'cid': row.company_id,
            'short_desc': row.short_desc,
            'short_desc_zh': row.short_desc_zh,
            'long_desc': row.long_desc,
            'long_desc_zh': row.long_desc_zh
        }
        response = {k: (v if v is not None else '') for k,v in field_map.items()}

        return {
            'success': True,
            'message': 'Company Description fetched successfully',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': response
        }
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Error: {str(e)}'
        )

# 人工編輯 - 公司中文簡介
async def update_company_description(
    cid: int,
    short_desc_zh: str | None,
    long_desc_zh: str | None,
    db: AsyncSession
):
    try:
        val_short = short_desc_zh if short_desc_zh and short_desc_zh.strip() else None
        val_long = long_desc_zh if long_desc_zh and long_desc_zh.strip() else None
        
        has_change = False
        
        async def _process_update(model,new_value):
            stmt_get = select(model.description_zh).where(model.company_id==cid)
            result = await db.execute(stmt_get)
            current_value = result.scalar_one_or_none()
            
            curr_str = current_value if current_value else ''
            new_str = new_value if new_value else ''
            
            if curr_str != new_str:
                stmt_update = (
                    update(model)
                    .where(model.company_id==cid)
                    .values(description_zh=new_value)
                )
                await db.execute(stmt_update)
                return True
            return False
        
        if await _process_update(BusinessDescription,val_short):
            has_change = True
        if await _process_update(BusinessDescriptionLong,val_long):
            has_change = True
        
        if not has_change:
            return {'success': False,'message': '資料未變更'}
        
        is_cleared = (val_short is None) and (val_long is None)
        target_modified_status = 0 if is_cleared else 1
        
        current_time = TimeService.taipei_now()
        
        stmt_check = select(BusinessDescriptionTranslate).where(BusinessDescriptionTranslate.cid==cid)
        result = await db.execute(stmt_check)
        schedule_obj = result.scalar_one_or_none()
        
        if schedule_obj:
            if schedule_obj.is_modified != target_modified_status:
                schedule_obj.is_modified = target_modified_status
            schedule_obj.updated_at = current_time
        else:
            new_schedule = BusinessDescriptionTranslate(
                cid=cid,
                is_modified=target_modified_status,
                created_at=current_time,
                updated_at=current_time
            )
            db.add(new_schedule)
        
        await db.commit()
        
        msg = '翻譯已清空，重置為未修訂狀態' if is_cleared else '簡介翻譯已更新'
        return {'success': True,'message': msg}
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Error: {str(e)}'
        )
