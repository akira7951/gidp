from fastapi import APIRouter,Depends,Query
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime,timezone,timedelta

from app.schemas.commonResponse import PaginatedResponse
from app.core.database import get_read_db
from app.api.services import tw_news_service

router = APIRouter()

# 台灣時區 UTC+8
_TW_TZ = timezone(timedelta(hours=8))

def _get_today()->str:
    return datetime.now(_TW_TZ).date().isoformat()

@router.get('/news',summary='台灣財經新聞查詢',response_model=PaginatedResponse,responses={
    200: {
        'description': 'News list retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 5 news article(s) matching "台積電"',
                    'elapsed_seconds': 0.128,
                    'pagination': {
                        'page': 1,
                        'page_size': 10,
                        'total_count': 5,
                        'total_pages': 1
                    },
                    'data': [
                        {
                            'source_name': '工商時報',
                            'title': '台積電法說會釋正面展望',
                            'url': 'https://example.com/news/12345',
                            'pub_time': '2026-04-24 14:30:00',
                            'company_matched': ['台積電']
                        }
                    ]
                }
            }
        }
    }
})
async def get_news_list(
    start_date: str = Query(default=None,example=_get_today(),description='起始日期 (YYYY-MM-DD)，預設當天'),
    end_date: str = Query(default=None,example=_get_today(),description='結束日期 (YYYY-MM-DD)，預設當天'),
    search: str = Query(default='',description='搜尋文字（全文搜尋標題）'),
    page: int = Query(default=1,ge=1,description='頁碼（從 1 開始）'),
    page_size: int = Query(default=10,ge=1,le=100,description='每頁筆數（預設 10，上限 100）'),
    db: AsyncSession = Depends(get_read_db)
):
    today = _get_today()
    return await tw_news_service.get_news_list(
        start_date=start_date or today,
        end_date=end_date or today,
        search=search,
        page=page,
        page_size=page_size,
        db=db
    )
