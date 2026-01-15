import time,uuid,logging
from fastapi import FastAPI,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger('app.middleware') 

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    安全與監控 Middleware
    - 生成 Request ID (X-Request-ID) 用於全路追蹤
    - 記錄請求處理時間 (Process Time)
    - 加入安全標頭 (Security Headers)
    """
    async def dispatch(self,request: Request,call_next):
        start_time = time.perf_counter()
        
        request_id = request.headers.get('X-Request-ID',str(uuid.uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        
        process_time = time.perf_counter()-start_time
        
        response.headers['X-Request-ID'] = request_id
        response.headers['X-Process-Time'] = str(process_time)
        response.headers['X-Content-Type-Options'] = 'nosnif'
        response.headers['X-Frame-Options'] = 'DEN'
        response.headers['X-XSS-Protection'] = '1; mode=bloc'
        # 如果有用到 https 環境 開啟 hsts
        # response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
        
        return response

def _extract_trusted_hosts(allowed_urls: list[str])->list[str]:
    hosts = []
    for url in allowed_urls:
        clean_host = url.split('://')[-1].strip('/')
        hosts.append(clean_host)
    return hosts

def add_middlewares(app: FastAPI,allowed_hosts_config: list[str]):
    # trusted host middleware 最外層防護
    trusted_hosts = _extract_trusted_hosts(allowed_hosts_config)
    if trusted_hosts:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=trusted_hosts
        )
    
    # cors middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_hosts_config if allowed_hosts_config else [],
        allow_credentials=True,
        allow_methods=['*'],
        allow_headers=['*'],
        expose_headers=['X-Request-ID','X-Process-Time']
    )
    
    app.add_middleware(SecurityHeadersMiddleware)
