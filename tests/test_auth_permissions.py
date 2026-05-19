import pytest
from unittest.mock import AsyncMock,MagicMock
from fastapi import HTTPException


class TestLoadPermissions:

    def _mock_db(self,enabled_keys):
        db = AsyncMock()
        result = MagicMock()
        result.scalars.return_value.all.return_value = list(enabled_keys)
        db.execute = AsyncMock(return_value=result)
        return db

    @pytest.mark.asyncio
    async def test_admin_has_all_permissions(self):
        """Admin 從白名單取得全部權限"""
        from app.dependencies.auth import load_permissions
        all_keys = ['dashboard','company_info','schedule','data_update',
                     'user_management','permission_management',
                     'schedule.single_add','schedule.batch_add',
                     'data_update.trigger','data_update.va_upload',
                     'user_management.create','user_management.edit','user_management.delete']
        db = self._mock_db(all_keys)
        request = MagicMock()
        request.state.user = {'sub':'admin@test.com','uid':1,'role_id':0}
        request.url.path = '/admin'
        
        await load_permissions(request,db)
        assert 'dashboard' in request.state.permissions
        assert 'permission_management' in request.state.permissions
        assert len(request.state.permissions) == len(all_keys)

    @pytest.mark.asyncio
    async def test_user_whitelist(self):
        """一般使用者只有白名單中的權限"""
        from app.dependencies.auth import load_permissions
        db = self._mock_db(['dashboard','company_info'])
        request = MagicMock()
        request.state.user = {'sub':'user@test.com','uid':2,'role_id':1}
        request.url.path = '/admin'
        
        await load_permissions(request,db)
        assert request.state.permissions == {'dashboard','company_info'}

    @pytest.mark.asyncio
    async def test_blocked_route(self):
        """沒權限進入 /users → 403"""
        from app.dependencies.auth import load_permissions
        db = self._mock_db(['dashboard'])
        request = MagicMock()
        request.state.user = {'sub':'user@test.com','uid':2,'role_id':1}
        request.url.path = '/users'
        
        with pytest.raises(HTTPException) as exc:
            await load_permissions(request,db)
        assert exc.value.status_code == 403

    @pytest.mark.asyncio
    async def test_allowed_route(self):
        """有權限進入 /schedule → 正常"""
        from app.dependencies.auth import load_permissions
        db = self._mock_db(['dashboard','schedule'])
        request = MagicMock()
        request.state.user = {'sub':'editor@test.com','uid':3,'role_id':2}
        request.url.path = '/schedule/company/description'
        
        await load_permissions(request,db)
        assert 'schedule' in request.state.permissions

    @pytest.mark.asyncio
    async def test_db_error_graceful(self):
        """DB 異常 → permissions 為空"""
        from app.dependencies.auth import load_permissions
        db = AsyncMock()
        db.execute = AsyncMock(side_effect=Exception('DB error'))
        request = MagicMock()
        request.state.user = {'sub':'user@test.com','uid':2,'role_id':1}
        request.url.path = '/login'
        
        await load_permissions(request,db)
        assert request.state.permissions == set()

    @pytest.mark.asyncio
    async def test_no_user(self):
        """沒有 user → permissions 為空"""
        from app.dependencies.auth import load_permissions
        db = AsyncMock()
        request = MagicMock()
        request.state.user = None
        
        await load_permissions(request,db)
        assert request.state.permissions == set()

    @pytest.mark.asyncio
    async def test_unmatched_route_no_block(self):
        """不在 ROUTE_PERMISSION_MAP 的路由 → 不阻擋"""
        from app.dependencies.auth import load_permissions
        db = self._mock_db(['dashboard'])
        request = MagicMock()
        request.state.user = {'sub':'user@test.com','uid':2,'role_id':1}
        request.url.path = '/api/something'
        
        await load_permissions(request,db)
        assert request.state.permissions == {'dashboard'}


class TestJWTPayloadWithRole:

    @pytest.mark.asyncio
    async def test_login_includes_role_id_in_token(self):
        from app.api.services.auth_service import AuthService
        mock_user = MagicMock()
        mock_user.email = 'admin@test.com'
        mock_user.id = 1
        mock_user.name = 'Admin'
        mock_user.password = AuthService.get_password_hash('testpass123')
        mock_user.role_id = 0
        mock_user.is_active = True
        mock_user.last_login = None
        
        mock_result = MagicMock()
        mock_result.scalars.return_value.first.return_value = mock_user
        mock_db = AsyncMock()
        mock_db.execute = AsyncMock(return_value=mock_result)
        mock_db.commit = AsyncMock()
        
        result = await AuthService.login_admin(mock_db,{'email':'admin@test.com','password':'testpass123'})
        
        from app.core.jwt import jwt_handler
        payload = jwt_handler.decode_token(result['access_token'])
        assert payload['role_id'] == 0
        assert payload['uid'] == 1
