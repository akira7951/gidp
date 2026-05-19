from typing import Optional,Dict,Any
import time,logging,asyncio,pandas as pd

from app.core.config import SPGMI_USERNAME,SPGMI_PASSWORD
from app.vendor.spgmi_api_sdk.ciq.services import SDKDataServices

logger = logging.getLogger(__name__)

class SPGMIClient:
    """
    Enterprise-grade SPGMI Client
    - 使用 SDKDataServices 提供的 get_token(), get_refresh_token()
    - 所有 API 透過 request() 動態呼叫 SDK method
    """
    
    MAX_RETRY = 3
    RETRY_INTERVAL = 1.5
    TIMEOUT = 20 # sec
    
    def __init__(self):
        self.username = SPGMI_USERNAME
        self.password = SPGMI_PASSWORD
        
        # core object
        self.client = SDKDataServices(self.username,self.password)
        
        # token cache
        self._access_token: Optional[str] = None
        self._refresh_token: Optional[str] = None
        self._token_expire_at: float = 0
    
    # token management
    def _store_token(self,access: str,refresh: str,ttl: int):
        self._access_token = access
        self._refresh_token = refresh
        self._token_expire_at = time.time()+ttl-60 # 提前一分鐘
    
    async def _refresh_by_password(self)->str:
        """使用帳密強制刷新 Token"""
        logger.info('[SPGMI] Logging in with username/password...')
        resp = await self._run_with_timeout(self.client.get_token,self.TIMEOUT)
        
        access = resp.get('access_token') or resp.get('accessToken')
        refresh = resp.get('refresh_token') or resp.get('refreshToken')
        ttl = resp.get('expires_in') or resp.get('expiresIn') or 3600
        
        self._store_token(access,refresh,ttl)
        return self._access_token
    
    async def _refresh_by_refresh_token(self)->str:
        """用 refresh token 換新 token"""
        if not self._refresh_token:
            return await self._refresh_by_password()
        
        try:
            logger.debug('[SPGMI] Refreshing token using Refresh Token...')
            resp = await self._run_with_timeout(
                self.client.get_refresh_token,
                self.TIMEOUT,
                refresh_token=self._refresh_token
            )
            
            access = resp.get('access_token') or resp.get('accessToken')
            refresh = resp.get('refresh_token') or resp.get('refreshToken') or self._refresh_token
            ttl = resp.get('expires_in') or resp.get('expiresIn') or 3600
            
            self._store_token(access,refresh,ttl)
            return self._access_token
        except Exception as e:
            logger.warning(f'[SPGMI] Refresh token failed/expired ({e}). Fallback to password login')
            self._refresh_token = None
            return await self._refresh_by_password()
    
    async def get_token(self)->str:
        """若 token 過期則刷新"""
        if self._access_token and time.time() < self._token_expire_at:
            return self._access_token
        
        return await self._refresh_by_refresh_token()
    
    # low level executor
    async def _run_with_timeout(self,func,timeout: int,**kwargs):
        """確保同步 SDK 能 async 呼叫"""
        return await asyncio.wait_for(
            asyncio.to_thread(func,**kwargs),
            timeout=timeout
        )
    
    # unified request
    async def request(self,endpoint: str,payload: Dict[str,Any]):
        """統一物件調用"""
        
        await self.get_token()
        
        # sdk method
        sdk_method = getattr(self.client,endpoint,None)
        if not sdk_method:
            raise ValueError(f"SDK method '{endpoint}' not found")
        
        for attempt in range(1,self.MAX_RETRY+1):
            try:
                result = await self._run_with_timeout(
                    sdk_method,
                    timeout=self.TIMEOUT,
                    **payload
                )
                
                if isinstance(result,pd.DataFrame):
                    return result.to_dict(orient='records')
                
                return result
            except Exception as e:
                msg = str(e).lower()
                is_auth_error = (
                    '401' in msg or 
                    'unauthorized' in msg or 
                    'tokenrequest' in msg or 
                    'expired' in msg
                )
                
                if is_auth_error:
                    logger.warning(f'[SPGMI] Token invalid (Attempt {attempt}/{self.MAX_RETRY}). Error: {e}')
                    if attempt < self.MAX_RETRY:
                        logger.info('[SPGMI] Forcing re-login via password for next attempt...')
                        self._access_token = None
                        self._refresh_token = None
                        try:
                            await self._refresh_by_password()
                        except Exception as login_err:
                            logger.error(f'[SPGMI] Re-login failed: {login_err}')
                            raise
                        continue
                
                logger.error(f'[SPGMI] Request failed → {endpoint}, attempt={attempt}, error={e}')
                if attempt >= self.MAX_RETRY: raise
                
                await asyncio.sleep(self.RETRY_INTERVAL)
