from rq import Queue

from app.core.config import RQ_TTL,RQ_DEFAULT_TIMEOUT
from app.adapters.redis_client import RedisClient

class RQHelper:
    """
    RQ 任務佇列統一入口

    設計目的：
    1. 統一 Redis / Queue 建立方式，避免各處重複實作
    2. 集中管理 timeout / ttl
    3. 支援長時間任務（> 3 小時）
    4. RQ Dashboard 能完整顯示歷史紀錄
    """
    def __init__(self,queue_name: str = 'default'):
        """
        初始化 Queue 與 Redis 連線

        queue_name:
            - 預設使用 default queue
            - 未來可擴充 high / low / snowflake 等不同 queue
        """
        self.redis_conn = RedisClient.get_sync()
        self.queue = Queue(
            name=queue_name,
            connection=self.redis_conn,
            default_timeout=RQ_DEFAULT_TIMEOUT # 預設 4 小時
        )
    
    def enqueue(self,func,*args,job_timeout: int | None = None,result_ttl: int = RQ_TTL,failure_ttl: int = RQ_TTL,**kwargs):
        """
        封裝 enqueue 行為（所有任務請從這裡進）

        - func: 實際要執行的 function（不可為 async）
        - args: 傳給 function 的 positional arguments
        - job_timeout:
            - 任務最長執行時間（秒）
            - None 時會使用 Queue 的 default_timeout
            - 長任務務必明確指定，避免誤判 timeout
        - result_ttl:
            - 任務成功結果在 Redis 保留多久
            - Dashboard 是否「看得到歷史紀錄」的關鍵
            - default = 7 days
        - failure_ttl: 任務失敗紀錄保留時間
        """
        return self.queue.enqueue(func,*args,job_timeout=job_timeout,result_ttl=result_ttl,failure_ttl=failure_ttl,**kwargs)
