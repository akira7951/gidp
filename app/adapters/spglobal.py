from datetime import datetime,timedelta
from typing import List,Optional
from zoneinfo import ZoneInfo
import requests,pandas as pd

from app.core.config import(
    SNP_BASE_URL,
    SNP_AUTH_URL,
    SNP_REFRESH_URL,
    SNP_DATA_URL,
    SNP_USERNAME,
    SNP_PASSWORD
)

class SPGlobalAPI:
    """
    S&P Global API
    """
    
    def __init__(self):
        self.base_url = SNP_BASE_URL
        self.auth_url = SNP_AUTH_URL
        self.refresh_url = SNP_REFRESH_URL
        self.data_url = SNP_DATA_URL
        
        self.username = SNP_USERNAME
        self.password = SNP_PASSWORD
    
        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.token_expiry: Optional[datetime] = None
    
    # token verify and refresh
    def authenticate(self)->bool:
        data = {'username': self.username,'password': self.password}
        headers = {
            'accept': 'application/json',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        
        res = requests.post(self.auth_url,headers=headers,data=data)
        
        if res.status_code != 200:
            raise ConnectionError(f'[S&P Global] Authentication failed: {res.status_code} - {res.text}')
        
        payload = res.json()
        self.access_token = payload['access_token']
        self.refresh_token = payload['refresh_token']
        self.token_expiry = datetime.now(ZoneInfo('UTC'))+timedelta(seconds=payload['expires_in_seconds'])
        return True
    
    def refresh_token(self):
        if not self.token_expiry or datetime.now(ZoneInfo('UTC')) >= self.token_expiry:
            data = {'refreshToken': self.refresh_token}
            headers = {
                'accept': 'application/json',
                'Content-Type': 'application/x-www-form-urlencoded'
            }
            
            res = requests.post(self.refresh_url,headers=headers,data=data)
            
            if res.status_code != 200:
                raise ConnectionError(f'[S&P Global] Token refresh failed: {res.status_code} - {res.text}')
        
        payload = res.json()
        self.access_token = payload['access_token']
        self.refresh_token = payload['refresh_token']
        self.token_expiry = datetime.now(ZoneInfo('UTC'))+timedelta(seconds=payload['expires_in_seconds'])
    
    # query data
    def fetch_data(self,identifier: str,mnemonics: List[str])->pd.DataFrame:
        """
        查詢指定標的 identifier 多項財務資料 mnemonics
        """
        self.refresh_token()
        
        headers = {
            'Authorization': f'Bearer {self.access_token}',
            'Content-Type': 'application/json'
        }
        
        data = {
            'inputRequests': [
                {
                    'function': 'GDSP','identifier': identifier,'mnemonic': m,'properties': {}
                }
                for m in mnemonics
            ]
        }
        
        res = requests.post(self.data_url,headers=headers,json=data)
        
        if res.status_code != 200:
            raise ConnectionError(f'[S&P Global] Data fetch failed: {res.status_code} - {res.text}')
        
        parsed = res.json()
        rows = []
        
        for item in parsed.get('GDSSDKResponse',[]):
            if 'Rows' in item and item['Rows']:
                mnemonic = item['Headers'][0]
                value = item['Rows'][0]['Row'][0]
                if value != 'Data Unavailable':
                    rows.append({'Mnemonic': mnemonic,'Data': value})
        
        return pd.DataFrame(rows)
