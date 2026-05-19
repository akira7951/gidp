from typing import Dict,Any
import time

from app.utils.exchange_rate import ExchangeRate

def current_exchage_rate(from_currency: str,to_currency: str)->Dict[str,Any]:
    start_time = time.perf_counter()
    
    clean_data = ExchangeRate().get_realtime_rate(
        from_currency=from_currency,
        to_currency=to_currency
    )
    
    return {
        'success': True,
        'message': 'Exchange rate retrieved successfully',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': clean_data,
    }
