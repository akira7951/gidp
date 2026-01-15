from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from typing import Optional,Dict,Any
import requests,datetime,threading,logging

from app.core.config import (
    REFINITIV_APPID,REFINITIV_USERNAME,REFINITIV_PASSWORD
)

logger = logging.getLogger(__name__)

class RefinitivAdapter:
    """
    負責與 Refinitiv 建立底層連線、管理 Token 生命週期與連線
    """
    AUTH_URL = 'https://api.rkd.refinitiv.com/api/TokenManagement/TokenManagement.svc/REST/Anonymous/TokenManagement_1/CreateServiceToken_1'
    
    def __init__(self,pool_size: int = 10):
        self.app_id = str(REFINITIV_APPID).strip()
        self.username = str(REFINITIV_USERNAME).strip()
        self.password = str(REFINITIV_PASSWORD).strip()
        
        self._token: Optional[str] = None
        self._token_expiry: Optional[datetime.datetime] = None
        self._lock = threading.Lock()
        
        # session & connection pooling
        self.session = requests.Session()
        
        # Retry 設定 自動連線錯誤
        retries = Retry(total=3,backoff_factor=0.5,status_forcelist=[502,503,504])
        
        adapter = HTTPAdapter(
            pool_connections=pool_size,
            pool_maxsize=pool_size,
            max_retries=retries
        )
        self.session.mount('https://',adapter)
        self.session.mount('http://',adapter)
    
    def _get_common_headers(self)->Dict[str,str]:
        """統一管理 Headers，確保包含 User-Agent"""
        headers = {
            'content-type': 'application/json',
            'User-Agent': 'RKD_Supportportal'
        }
        if self._token:
            headers['X-Trkd-Auth-Token'] = self._token
            headers['X-Trkd-Auth-ApplicationID'] = self.app_id
        return headers

    def _is_token_valid(self)->bool:
        if not self._token or not self._token_expiry:
            return False
        # 提前 60 秒視為過期
        return datetime.datetime.now(datetime.timezone.utc) < (self._token_expiry - datetime.timedelta(seconds=60))
    
    def _refresh_token(self):
        """sync refresh token"""
        payload = {
            'CreateServiceToken_Request_1': {
                'ApplicationID': self.app_id,
                'Username': self.username,
                'Password': self.password
            }
        }
        try:
            logger.info(f'Refinitiv Adapter: Refreshing token for User {self.username}...')
            
            headers = {
                'content-type': 'application/json',
                'User-Agent': 'RKD_Supportportal'
            }

            resp = self.session.post(self.AUTH_URL,json=payload,headers=headers,timeout=10)
            
            if resp.status_code != 200:
                logger.error(f'Auth Failed: {resp.status_code} - {resp.text}')

            resp.raise_for_status()
            
            data = resp.json()
            result = data.get('CreateServiceToken_Response_1',{})
            self._token = result.get('Token')
            expiration_str = result.get('Expiration')
            
            if self._token and expiration_str:
                self._token_expiry = datetime.datetime.fromisoformat(expiration_str)
                logger.debug(f'Token refreshed. Valid until: {self._token_expiry}')
            else:
                raise ValueError(f'Response missing Token or Expiration. Response: {data}')
        except Exception as e:
            logger.error(f'Token refresh failed: {e}')
            raise
    
    def request(self,url: str,payload: Dict[str,Any],timeout: int = 30)->Dict[str,Any]:
        if not self._is_token_valid():
            with self._lock:
                # double check locking 防止多個執行排隊重複刷新
                if not self._is_token_valid():
                    self._refresh_token()
        
        headers = self._get_common_headers()
        
        try:
            response = self.session.post(url,json=payload,headers=headers,timeout=timeout)
            
            if response.status_code == 401:
                logger.warning('Token expired (401), refreshing and retrying...')
                with self._lock:
                    self._refresh_token()
                headers = self._get_common_headers()
                response = self.session.post(url,json=payload,headers=headers,timeout=timeout)
            
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            logger.error(f'API Request Error to {url}: {str(e)}')
            if e.response is not None:
                logger.error(f'Error Details: {e.response.text}')
            raise
