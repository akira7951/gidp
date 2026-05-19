from fastapi import Request,HTTPException,status
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,delete,func

from app.models.permission_setting import PermissionSetting,PermissionRole,PermissionFeature

templates = Jinja2Templates(directory='app/views')

async def permission_index(request: Request,db: AsyncSession):
    """頁面：角色列表"""
    result = await db.execute(select(PermissionRole).order_by(PermissionRole.role_id.asc()))
    roles = result.scalars().all()
    return templates.TemplateResponse('permissions.html',{
        'request': request,'header_title': '權限設定','roles': roles
    })

async def get_role_permissions(role_id: int,db: AsyncSession):
    """API：取得指定角色的全部功能 + 已啟用狀態"""
    # 取全部功能
    result = await db.execute(select(PermissionFeature).order_by(PermissionFeature.sort_order.asc()))
    all_features = result.scalars().all()
    
    # 取該角色已啟用的 feature_key（白名單）
    result = await db.execute(
        select(PermissionSetting.feature_key).where(PermissionSetting.role_id==role_id)
    )
    enabled_keys = set(result.scalars().all())
    
    # 組裝 module → children
    modules = []
    children_map = {}
    for f in all_features:
        item = {
            'feature_key': f.feature_key,
            'feature_name': f.feature_name,
            'is_enabled': 1 if f.feature_key in enabled_keys else 0
        }
        if f.parent_key is None:
            modules.append(item)
        else:
            children_map.setdefault(f.parent_key,[]).append(item)
    
    grouped = [{**m,'children': children_map.get(m['feature_key'],[])} for m in modules]
    return {'success': True,'data': grouped}

async def toggle_permission(data: dict,db: AsyncSession):
    """API：切換權限（白名單 INSERT/DELETE）"""
    role_id = data.get('role_id')
    feature_key = data.get('feature_key')
    enabled = data.get('enabled')
    
    if role_id is None or not feature_key or enabled is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail='Missing: role_id, feature_key, enabled')
    
    try:
        if enabled:
            # 新增權限（忽略重複）
            existing = await db.execute(
                select(PermissionSetting)
                .where(PermissionSetting.role_id==role_id,PermissionSetting.feature_key==feature_key)
            )
            if not existing.scalars().first():
                db.add(PermissionSetting(role_id=role_id,feature_key=feature_key))
        else:
            # 移除權限
            await db.execute(
                delete(PermissionSetting)
                .where(PermissionSetting.role_id==role_id,PermissionSetting.feature_key==feature_key)
            )
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail='Internal Server Error')
    
    return {'success': True,'message': f'{"Granted" if enabled else "Revoked"}: {feature_key}'}

async def create_role(data: dict,db: AsyncSession):
    """API：建立新角色"""
    role_name = data.get('role_name','').strip()
    description = data.get('description','').strip()
    feature_keys = data.get('feature_keys',[])
    
    if not role_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail='角色名稱不能為空')
    
    try:
        # 取得下一個 role_id
        result = await db.execute(select(func.max(PermissionRole.role_id)))
        max_id = result.scalar() or 0
        new_role_id = max_id + 1
        
        # 建立角色
        db.add(PermissionRole(role_id=new_role_id,role_name=role_name,description=description or None))
        
        # 批次新增權限（白名單）
        for key in feature_keys:
            db.add(PermissionSetting(role_id=new_role_id,feature_key=key))
        
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail='建立角色失敗')
    
    return {'success': True,'role_id': new_role_id,'message': f'角色 "{role_name}" 建立成功 (role_id={new_role_id})'}

async def delete_role(role_id: int,db: AsyncSession):
    """API：刪除角色 + 所有權限設定"""
    if role_id == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail='系統管理員角色無法刪除')
    
    # 確認角色存在
    result = await db.execute(select(PermissionRole).where(PermissionRole.role_id==role_id))
    role = result.scalars().first()
    if not role:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=f'角色 role_id={role_id} 不存在')
    
    role_name = role.role_name
    try:
        # 先刪除該角色的所有權限設定
        await db.execute(delete(PermissionSetting).where(PermissionSetting.role_id==role_id))
        # 再刪除角色本身
        await db.execute(delete(PermissionRole).where(PermissionRole.role_id==role_id))
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail='刪除角色失敗')
    
    return {'success': True,'message': f'角色 "{role_name}" (role_id={role_id}) 已刪除'}
