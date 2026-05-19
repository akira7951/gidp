from fastapi import status
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor,as_completed
import logging,time,requests

from app.core.config import VA_URL,VA_USERNAME,VA_PASSWORD

logger = logging.getLogger(__name__)

class VAClient:
    def __init__(self):
        self.base_url = VA_URL
        self.username = VA_USERNAME
        self.password = VA_PASSWORD
        self.token = None
        self.session = requests.Session()
    
        self.session.headers.update({
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "VAClient/Python-Batch"
        })
        
    def login(self)->float:
        url = urljoin(self.base_url,'/auth/')
        payload = {'username': self.username,'password': self.password}
    
        try:
            response = self.session.post(url,json=payload,timeout=30)
            response.raise_for_status()
            data = response.json()
            self.token = data.get('jwt')
            
            if not self.token:
                raise ValueError("Login succeeded but 'jwt' field is missing")
            
            self.session.headers.update({'Authorization': f'Bearer {self.token}'})
            
            return response.elapsed.total_seconds()
        except Exception as e:
            logger.error(f'Auth Failed: {e}')
            raise
    
    def request(self,endpoint: str,payload: dict,method: str = 'POST')->dict:
        start_time = time.time()
        
        url = urljoin(self.base_url,endpoint)
        if not self.token:
            self.login()
        
        status_code = 0
        response_content = ''
        
        try:
            if method.upper() == 'POST':
                response = self.session.post(url,json=payload,timeout=60)
            else:
                response = self.session.get(url,params=payload,timeout=60)
            
            status_code = response.status_code
            response_content = response.text
            
            try:
                data = response.json()
            except Exception:
                data = response_content

            duration = time.time()-start_time
            
            return {
                'payload': payload,
                'data': data,
                'duration': duration,
                'status_code': status_code,
                'success': status.HTTP_200_OK <= status_code < status.HTTP_300_MULTIPLE_CHOICES
            }
        except Exception as e:
            logger.error(f'Request Error ({endpoint}): {e}')
            return {
                'cid': payload.get('cid'),
                'data': str(e),
                'duration': time.time()-start_time,
                'status_code': status_code or status.HTTP_500_INTERNAL_SERVER_ERROR,
                'success': False,
                'error_detail': response_content
            }
        
    def request_parallel(self,endpoint: str,payloads: list[dict],max_workers: int=20,method: str = 'POST'):
        results = []
        start_time = time.time()
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_payload = {
                executor.submit(self.request,endpoint,p,method): p
                for p in payloads
            }
            
            for future in as_completed(future_to_payload):
                try:
                    res = future.result()
                    results.append(res)
                except Exception as exc:
                    logger.error(f'Task generated an exception: {exc}')
                    results.append({
                        'success': False,
                        'status_code': status.HTTP_500_INTERNAL_SERVER_ERROR,
                        'data': f'System Error: {str(exc)}'
                    })
        
        total_time = time.time()-start_time
        return results,total_time
