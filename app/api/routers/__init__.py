from fastapi import APIRouter,Depends
from dataclasses import dataclass,field
from typing import List,Any,Dict

from app.dependencies.auth import verify_token,verify_cookie
from app.api.routers import(
    example,
    test,
    admin,
    login,
    company_info,
    admin_schedule,
    manual_upd,
    admin_user,
    sync_data,
    company_profile,
    market_data,
    financial_historical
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
    extra_dependencies: List[Any] = field(default_factory=list)
    kwargs: Dict[str,Any] = field(default_factory=dict)

routers_config = [
    # reference
    RouterConfig(router=example.router,prefix='/exp',tags=['Example'],auth=True), # example
    RouterConfig(router=test.router,prefix='/test',tags=['Test'],auth=True,include_in_schema=False), # test
    
    # Admin Public
    RouterConfig(router=login.router,prefix='/login',tags=['Login'],include_in_schema=False), # Login
    
    # Admin Protected
    RouterConfig(router=admin.router,prefix='/admin',tags=['Admin Dashboard'],web_auth=True,include_in_schema=False), # admin dashboard
    RouterConfig(router=company_info.router,prefix='/company-info',tags=['Admin Company'],web_auth=True,include_in_schema=False), # 企業資訊
    RouterConfig(router=admin_schedule.router,prefix='/schedule',tags=['Admin Schedule'],web_auth=True,include_in_schema=False), # 企業簡介翻譯
    RouterConfig(router=manual_upd.router,prefix='/manul',tags=['Admin Manual'],web_auth=True,include_in_schema=False), # 資料數據更新
    RouterConfig(router=admin_user.router,prefix='/users',tags=['Admin User Management'],web_auth=True,include_in_schema=False), # 使用者帳號
    
    # Sync Trigger
    RouterConfig(router=sync_data.router,prefix='/sync',tags=['Sync Data'],auth=True), # 企業基本資料同步
    
    # API
    RouterConfig(router=company_profile.router,prefix='/api',tags=['Company Profile'],auth=True), # 企業基本資料
    RouterConfig(router=market_data.router,prefix='/api',tags=['Market Data'],auth=True), # 股票市場數據
    RouterConfig(router=financial_historical.router,prefix='/api',tags=['Financials Historical'],auth=True) # 財務指標
]

for config in routers_config:
    current_dependencies = []
    
    # API 驗證 Bearer Token
    if config.auth:
        current_dependencies.append(Depends(verify_token))
    
    # 網頁驗證 Cookie
    if config.web_auth:
        current_dependencies.append(Depends(verify_cookie))
    
    if config.extra_dependencies:
        current_dependencies.extend(config.extra_dependencies)

    api_router.include_router(
        config.router,
        prefix=config.prefix,
        tags=config.tags,
        dependencies=current_dependencies,
        include_in_schema=config.include_in_schema,
        **config.kwargs
    )
