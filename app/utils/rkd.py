from typing import Dict,Any

from app.adapters.refinitiv_adapter import RefinitivAdapter

class RKDExecutor:
    _adapter_instance = None
    
    @classmethod
    def _get_adapter(cls)->RefinitivAdapter:
        """Singletone mod"""
        if cls._adapter_instance is None:
            cls._adapter_instance = RefinitivAdapter(pool_size=20)
        return cls._adapter_instance
    
    @classmethod
    def execute(cls,url: str,payload: Dict[str,Any])->Dict[str,Any]:
        """
        Public static function
        
        Args:
            url (str): 目標 API URL
            payload (dict): 請求參數
        
        Returns:
            dict: 回傳 data
        """
        adapter = cls._get_adapter()
        return adapter.request(url,payload)
