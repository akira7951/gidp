import logging,signal,os
from rq import Worker,Queue,Connection
from app.adapters.redis_client import RedisClient

listen = ['default']

def setup_logger():
    logger = logging.getLogger('rq_worker')
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler()
    formatter = logging.Formatter("[%(asctime)s] %(levelname)s - %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    return logger

logger = setup_logger()

def graceful_shutdown(signum,frame):
    logger.info(f'Received signal {signum}, shutting down worker...')
    exit(0)
    
signal.signal(signal.SIGTERM,graceful_shutdown)
signal.signal(signal.SIGINT,graceful_shutdown)

def main():
    redis_conn = RedisClient.get_sync()

    max_jobs = int(os.getenv('WORKER_MAX_JOBS'),10)
    
    with Connection(redis_conn):
        worker = Worker([Queue(name,connection=redis_conn) for name in listen])
        logger.info(f'Starting RQ Worker, listening queues: {listen} | Max Jobs before restart: {max_jobs}')
        worker.work(
            logging_level='INFO',
            max_jobs=max_jobs
        )

if __name__ == '__main__':
    main()
