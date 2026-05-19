import psutil,logging

logger = logging.getLogger(__name__)

class SystemMonitor:
    """監控系統資源 (CPU/Memory)"""
    
    @staticmethod
    def check_memory_safety(threshold_percent: float = 85.0,raise_error: bool = False)->None:
        """
        檢查當前記憶體是否超過安全水位
        
        - param threshold_percent: 警告閥值 (預設 85%)
        - param raise_error: 若為 True，超過閥值會直接拋出 MemoryError 中止程式
        """
        try:
            mem = psutil.virtual_memory()
            if mem.percent > threshold_percent:
                msg = f'High Memory Usage detected! Current: {mem.percent}%, Threshold: {threshold_percent}%'
                logger.warning(msg)
                
                if raise_error:
                    raise MemoryError(msg)
        except Exception as e:
            if isinstance(e,MemoryError):
                raise e
            logger.error(f'Failed to check system memory: {e}')
    
    @staticmethod
    def get_status_string()->str:
        """取得當前格式化的系統狀態字串 (供 Log 使用)"""
        try:
            mem = psutil.virtual_memory()
            cpu_p = psutil.cpu_percent(interval=None)
            return (
                f'[System Stats] CPU: {cpu_p}% | '
                f'RAM Used: {mem.used / (1024**3):.2f}GB ({mem.percent}%) | '
                f'RAM Total: {mem.total / (1024**3):.2f}GB'
            )
        except Exception:
            return '[System Stats] Unavailable'
