from fastapi import APIRouter,Depends,Path,Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.commonResponse import AppResponse,PaginatedResponse
from app.core.database import get_read_db
from app.api.services import transcript_service

router = APIRouter()

@router.get('/transcripts',summary='逐字稿列表',response_model=PaginatedResponse,responses={
    200: {
        'description': 'Transcript list retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 12 transcript(s) for 2330',
                    'elapsed_seconds': 0.523,
                    'pagination': {
                        'page': 1,
                        'page_size': 12,
                        'total': 12,
                        'total_pages': 1
                    },
                    'data': [
                        {
                            'uuid': 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
                            'stock_code': '2330',
                            'earnings_call_date': '2026-01-15',
                            'title': '台積電114年第四季法人說明會',
                            'has_transcript': True,
                            'has_pdf': True,
                            'has_video': True
                        },
                        {
                            'uuid': 'f9e8d7c6-b5a4-3210-fedc-ba0987654321',
                            'stock_code': '2330',
                            'earnings_call_date': '2025-10-17',
                            'title': '台積電114年第三季法人說明會',
                            'has_transcript': True,
                            'has_pdf': False,
                            'has_video': True
                        }
                    ]
                }
            }
        }
    }
})
async def get_transcript_list(
    stock_code: str = Query(None,description='股票代號（不帶則回傳全部）'),
    page: int = Query(1,ge=1,description='頁碼（從 1 開始）'),
    page_size: int = Query(12,ge=1,le=100,description='每頁筆數（預設 12，上限 100）'),
    db: AsyncSession = Depends(get_read_db)
):
    return await transcript_service.transcript_list(stock_code=stock_code,page=page,page_size=page_size,db=db)

@router.get('/transcripts/{uuid}',summary='逐字稿內容',response_model=AppResponse,responses={
    200: {
        'description': 'Transcript content retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Transcript content retrieved successfully',
                    'elapsed_seconds': 0.187,
                    'data': {
                        'uuid': 'a1b2c3d4-e5f6-7890-abcd-ef1234567890',
                        'stock_code': '2330',
                        'earnings_call_date': '2026-01-15',
                        'text': '## 台積電114年第四季法人說明會\n\n各位投資人大家好...',
                        'pdf_zh_url': 'https://s3.amazonaws.com/...briefing_zh.pdf?...(presigned)',
                        'pdf_en_url': 'https://s3.amazonaws.com/...briefing_en.pdf?...(presigned)',
                        'video_url': 'https://example.com/video.mp4'
                    }
                }
            }
        }
    },
    404: {
        'description': 'Transcript not found',
        'content': {
            'application/json': {
                'example': {'detail': 'Transcript not found'}
            }
        }
    },
    400: {
        'description': 'Transcript not completed',
        'content': {
            'application/json': {
                'example': {'detail': 'Transcript is not completed yet'}
            }
        }
    }
})
async def get_transcript_content(
    uuid: str = Path(...,description='Transcript UUID'),
    include_pdf_zh: bool = Query(False,description='是否帶出中文 PDF 下載連結'),
    include_pdf_en: bool = Query(False,description='是否帶出英文 PDF 下載連結'),
    db: AsyncSession = Depends(get_read_db)
):
    return await transcript_service.transcript_content(
        transcript_uuid=uuid,
        db=db,
        include_pdf_zh=include_pdf_zh,
        include_pdf_en=include_pdf_en
    )
