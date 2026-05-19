from fastapi import status,HTTPException
from typing import Dict,Any
import requests

from app.core.config import ALPHAVANTAGE_URL,ALPHAVANTAGE_TOKEN

class ExchangeRate:
    def __init__(self):
        self.base_url = ALPHAVANTAGE_URL.rstrip('?')
        self.api_key = ALPHAVANTAGE_TOKEN
        
    def _validate_response(self,data: Dict,from_c: str,to_c: str):
        if 'Error Message' in data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f'Invalid currency code: {from_c} or {to_c} does not exist'
            )
        
        if 'Note' in data or 'Information' in data:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail='External API rate limit exceeded. Please try again later'
            )
            
        if 'Realtime Currency Exchange Rate' not in data:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail='External service returned unparseable data format'
            )

    def _parse_data(self,raw_data: Dict[str,str])->Dict[str,Any]:
        """Parse and clean data"""
        return {
            'from_currency_code': raw_data.get('1. From_Currency Code'),
            'from_currency_name': raw_data.get('2. From_Currency Name'),
            'to_currency_code': raw_data.get('3. To_Currency Code'),
            'to_currency_name': raw_data.get('4. To_Currency Name'),
            'exchange_rate': float(raw_data.get('5. Exchange Rate',0)),
            'last_refreshed': raw_data.get('6. Last Refreshed'),
            'time_zone': raw_data.get('7. Time Zone'),
            'bid_price': float(raw_data.get('8. Bid Price',0)),
            'ask_price': float(raw_data.get('9. Ask Price',0))
        }
    
    def get_realtime_rate(self,from_currency: str,to_currency: str)->Dict[str,Any]:
        """
        Retrieve the realtime exchange rate for a specific currency pair

        - param from_currency: Source currency code (e.g., BTC, USD)
        - param to_currency: Target currency code (e.g., USD, JPY)
        - return: Exchange rate information
        """
        params = {
            'function': 'CURRENCY_EXCHANGE_RATE',
            'from_currency': from_currency,
            'to_currency': to_currency,
            'apikey': self.api_key
        }
        
        try:
            response = requests.get(self.base_url,params=params)
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f'Failed to connect to external exchange rate service: {str(e)}'
            )
        
        self._validate_response(data,from_currency,to_currency)
        
        return self._parse_data(data['Realtime Currency Exchange Rate'])