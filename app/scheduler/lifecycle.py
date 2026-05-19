import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from pytz import timezone

from app.core.config import TIME_ZONE
from app.scheduler.jobs import SCHEDULE_JOBS,TYPE_ETL,TYPE_DB,TYPE_ASYNC
from app.scheduler.wrappers import run_etl_task,run_db_task,run_async_task

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler(timezone=timezone(TIME_ZONE))

async def init_scheduler():
    logger.info('⏳ Initializing Scheduler...')
    
    for job in SCHEDULE_JOBS:
        # 根據設定的 job_type 決定使用哪個 Wrapper
        if job.job_type == TYPE_ETL:
            target_wrapper = run_etl_task
        elif job.job_type == TYPE_DB:
            target_wrapper = run_db_task
        elif job.job_type == TYPE_ASYNC:
            target_wrapper = run_async_task
        else:
            logger.warning(f"⚠️ Unknown job type '{job.job_type}' for {job.id}, skipping.")
            continue
    
        trigger = CronTrigger(
            hour=job.hour,
            minute=job.minute,
            day_of_week=job.day_of_week,
            day=job.day,
            month=job.month,
            timezone=timezone(TIME_ZONE)
        )
    
        scheduler.add_job(
            target_wrapper,
            trigger,
            args=[job.func,job.name],
            id=job.id,
            replace_existing=True
        )
    
    scheduler.start()
    logger.info(f'✅ Scheduler started with {len(SCHEDULE_JOBS)} jobs')

async def shutdown_scheduler():
    scheduler.shutdown(wait=False)
    logger.info('🛑 Scheduler stopped')
