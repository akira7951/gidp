import time,uuid,logging
from fastapi import FastAPI,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger('app.middleware')

# 不記錄日誌的路徑（健康檢查、靜態資源等）
_SKIP_LOG_PREFIXES = ('/health','/static','/favicon.ico','/docs','/openapi.json','/redoc')

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    安全與監控 Middleware
    - 生成 Request ID (X-Request-ID) 用於全路追蹤
    - 記錄請求處理時間 (Process Time)
    - 加入安全標頭 (Security Headers)
    - 記錄請求日誌 (Request Logging)
    """
    async def dispatch(self,request: Request,call_next):
        start_time = time.perf_counter()

        request_id = request.headers.get('X-Request-ID',str(uuid.uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)

        process_time = round(time.perf_counter()-start_time,4)

        # 追蹤標頭
        response.headers['X-Request-ID'] = request_id
        response.headers['X-Process-Time'] = str(process_time)

        # 安全標頭
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
        # 如果有用到 https 環境 開啟 hsts
        # response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'

        # 請求日誌（排除高頻無意義路徑）
        path = request.url.path
        if not path.startswith(_SKIP_LOG_PREFIXES):
            logger.info(
                '%s %s → %s (%.4fs) [%s]',
                request.method,path,response.status_code,process_time,request_id
            )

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
