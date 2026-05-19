from fastapi import APIRouter,Depends
from dataclasses import dataclass,field
from typing import List,Any,Dict

from app.dependencies.auth import verify_token,verify_cookie,load_permissions
from app.api.routers import(
    # system reference
    example,system,test,
    # Admin Protected
    login,admin,company_info,admin_schedule,manual_upd,
    admin_va,admin_user,admin_permission,admin_transcript,
    profile,admin_forecast,
    ws_transcript,
    # functional
    sync_data,chart,
    # data
    company_profile,market_data,va_data,sp_financials,
    transcript,forecast,
    tw_news,
    tw_indicator,
    tw_indicator_composite,
    # split modules (新增計算指標)
    sp_growth, sp_extended, sp_signals,
    market_analysis,
    # Pro 數據 API
    pro
)

api_router = APIRouter()

@dataclass
class RouterConfig:
    router: APIRouter
    prefix: str
    tags: List[str]
    auth: bool = False
    web_auth: bool = False
    include_in_schema: bool = True
    kwargs: Dict[str,Any] = field(default_factory=dict)

routers_config = [
    # reference
    RouterConfig(router=example.router,prefix='/exp',tags=['Example'],auth=True),
    RouterConfig(router=system.router,prefix='/system',tags=['System'],auth=True),
    RouterConfig(router=test.router,prefix='/test',tags=['Test'],auth=True,include_in_schema=False),
    
    # Admin Public
    RouterConfig(router=login.router,prefix='/login',tags=['Login'],include_in_schema=False),
    
    # WebSocket (no auth)
    RouterConfig(router=ws_transcript.router,prefix='/transcript',tags=['WS'],include_in_schema=False),
    
    # Admin Protected
    RouterConfig(router=admin.router,prefix='/admin',tags=['Admin Dashboard'],web_auth=True,include_in_schema=False),
    RouterConfig(router=company_info.router,prefix='/company-info',tags=['Admin Company'],web_auth=True,include_in_schema=False),
    RouterConfig(router=admin_schedule.router,prefix='/schedule',tags=['Admin Schedule'],web_auth=True,include_in_schema=False),
    RouterConfig(router=manual_upd.router,prefix='/manul',tags=['Admin Manual'],web_auth=True,include_in_schema=False),
    RouterConfig(router=admin_va.router,prefix='/va',tags=['Admin VA'],web_auth=True,include_in_schema=False),
    RouterConfig(router=admin_transcript.router,prefix='/transcript',tags=['Transcription'],web_auth=True,include_in_schema=False),
    RouterConfig(router=admin_user.router,prefix='/users',tags=['Admin User Management'],web_auth=True,include_in_schema=False),
    RouterConfig(router=admin_permission.router,prefix='/permissions',tags=['Admin Permission'],web_auth=True,include_in_schema=False),
    RouterConfig(router=profile.router,prefix='/profile',tags=['Profile'],web_auth=True,include_in_schema=False),
    RouterConfig(router=admin_forecast.router,prefix='/forecast',tags=['Admin Forecast'],web_auth=True,include_in_schema=False),
    
    # Support
    RouterConfig(router=chart.router,prefix='/charts',tags=['Support'],auth=True),
    
    # Sync Trigger
    RouterConfig(router=sync_data.router,prefix='/sync',tags=['Sync Data'],auth=True),
    
    # API
    RouterConfig(router=company_profile.router,prefix='/api',tags=['Company Profile'],auth=True),
    # Market 
    RouterConfig(router=market_data.router,prefix='/api',tags=['Market Data'],auth=True),
    # Market extended
    RouterConfig(router=market_analysis.router,prefix='/api',tags=['Market Data (Extended)'],auth=True),
    # Financial
    RouterConfig(router=sp_financials.router,prefix='/api/sp',tags=['SP Financials'],auth=True),
    # Financial extended
    RouterConfig(router=sp_growth.router,prefix='/api/sp',tags=['SP Financials (Extended)'],auth=True),
    RouterConfig(router=sp_extended.router,prefix='/api/sp',tags=['SP Financials (Extended)'],auth=True),
    RouterConfig(router=sp_signals.router,prefix='/api/sp',tags=['SP Indicator Signals'],auth=True),
    RouterConfig(router=va_data.router,prefix='/api/va',tags=['VA'],auth=True),
    RouterConfig(router=transcript.router,prefix='/api',tags=['Transcript'],auth=True),
    # Forecast
    RouterConfig(router=forecast.router,prefix='/api',tags=['Forecast'],auth=True),
    # TW News
    RouterConfig(router=tw_news.router,prefix='/api',tags=['TW News'],auth=True),
    # TW Indicator
    RouterConfig(router=tw_indicator.router,prefix='/api',tags=['TW Indicator'],auth=True),
    # TW Indicator (Composite)
    RouterConfig(router=tw_indicator_composite.router,prefix='/api',tags=['TW Indicator (Composite)'],auth=True),
    
    # Pro API
    RouterConfig(router=pro.router,prefix='/data_fetch',tags=['Pro API'],auth=True)
]

for config in routers_config:
    current_dependencies = []
    
    # API 驗證 Bearer Token
    if config.auth:
        current_dependencies.append(Depends(verify_token))
    
    # 網頁驗證 Cookie + 權限載入
    if config.web_auth:
        current_dependencies.append(Depends(verify_cookie))
        current_dependencies.append(Depends(load_permissions))

    api_router.include_router(
        config.router,
        prefix=config.prefix,
        tags=config.tags,
        dependencies=current_dependencies,
        include_in_schema=config.include_in_schema,
        **config.kwargs
    )
