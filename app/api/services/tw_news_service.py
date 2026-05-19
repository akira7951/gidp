from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,func
import math,re,time,logging

from app.models.tw_news import TwNews

logger = logging.getLogger(__name__)

# ── 常數 ──────────────────────────────────────────────────────
NO_COMPANY = '-'  # company_matched 無公司標記（區分 NULL=未處理）

# ── 格式化 / 去重工具 ───────────────────────────────────────
TITLE_CLEAN_RE = re.compile(r'[\s\u3000、，！？。「」『』\'\'"\"（）()\-\u2013\u2014·•｜|:;：；]')

def _normalize_title(title: str)->str:
    """標題正規化：移除標點符號、空白、-KY 後綴，用於模糊去重"""
    cleaned = re.sub(r'-KY','',title,flags=re.IGNORECASE)
    return TITLE_CLEAN_RE.sub('',cleaned).lower()

def _format_row(row,company_matched: str = None)->dict:
    """統一格式化單筆新聞回傳資料"""
    item = {
        'source_name': row.source_name,
        'title': row.title,
        'url': row.url,
        'pub_time': row.pub_time.strftime('%Y-%m-%d %H:%M:%S') if row.pub_time else None
    }
    if company_matched and company_matched != NO_COMPANY:
        item['company_matched'] = company_matched.split(',')
    return item

# ── 主查詢 ───────────────────────────────────────────────────
async def get_news_list(
    start_date: str,
    end_date: str,
    search: str = '',
    page: int = 1,
    page_size: int = 10,
    db: AsyncSession = None
)->dict:
    """台灣財經新聞查詢：日期區間 + 去重 + company_matched 篩選"""
    start_time = time.perf_counter()

    date_start = f'{start_date} 00:00:00'
    date_end = f'{end_date} 23:59:59'

    # ① 同標題去重：每個 title 只保留最早入庫的那筆（MIN(id)）
    oldest_per_title = (
        select(func.min(TwNews.id).label('win_id'))
        .where(TwNews.pub_time.between(date_start,date_end))
        .group_by(TwNews.title)
        .subquery()
    )

    # ② 主查詢：join 回原表，僅回傳有公司配對的新聞
    query = (
        select(
            TwNews.id,
            TwNews.source_name,
            TwNews.title,
            TwNews.url,
            TwNews.pub_time,
            TwNews.company_matched
        )
        .join(oldest_per_title,TwNews.id==oldest_per_title.c.win_id)
        .where(TwNews.company_matched.is_not(None))
        .where(TwNews.company_matched != NO_COMPANY)
    )

    # 搜尋過濾（比對 company_matched）
    if search:
        query = query.where(TwNews.company_matched.like(f'%{search}%'))

    query = query.order_by(TwNews.pub_time.desc())

    result = (await db.execute(query)).all()
    logger.info(f'[TW News] DB returned {len(result)} rows')

    # ③ 組合結果
    data = [_format_row(row,row.company_matched) for row in result]

    # ─ 模糊去重（標點/空白不同但內容相同的標題只保留一筆）
    seen_titles = set()
    deduped = []
    for item in data:
        norm = _normalize_title(item['title'])
        if norm in seen_titles:
            continue
        seen_titles.add(norm)
        deduped.append(item)

    # 按時間排序
    deduped.sort(key=lambda x: x['pub_time'] or '',reverse=True)

    # ─ 分頁
    total_count = len(deduped)
    total_pages = max(1,math.ceil(total_count / page_size))
    start_idx = (page - 1) * page_size
    end_idx = start_idx + page_size
    page_data = deduped[start_idx:end_idx]

    msg = f'Found {total_count} news article(s)'
    if search:
        msg += f' matching "{search}"'

    return {
        'success': True,
        'message': msg,
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'pagination': {
            'page': page,
            'page_size': page_size,
            'total_count': total_count,
            'total_pages': total_pages
        },
        'data': page_data
    }
