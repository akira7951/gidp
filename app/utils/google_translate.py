from typing import Optional
from tenacity import retry,stop_after_attempt,wait_exponential
import httpx,logging

from app.core.config import GOOGLE_API_KEY,GOOGLE_TRANSLATE_URL

logger = logging.getLogger(__name__)

class GoogleTranslateClient:
    PARA1 = '<_LINE_>'
    PARA2 = '<_PARA_>'
    
    def __init__(self):
        self.api_key = GOOGLE_API_KEY
        self.endpoint = f'{GOOGLE_TRANSLATE_URL}?key={self.api_key}'
        self.client = httpx.AsyncClient(timeout=12)
    
    def _encode_paragraphs(self,text: str)->str:
        """保留段落格式 避免 Google Translate 換行"""
        return (
            text.replace('\r\n','\n')
            .replace('\n\n',self.PARA2)
            .replace('\n',self.PARA1)
        )
    
    def _decode_paragraphs(self,text: str)->str:
        """還原段落"""
        return (
            text.replace(self.PARA2,'\n\n')
            .replace(self.PARA1,'\n')
        )
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1,min=1,max=1),
        reraise=True,
    )
    async def translate(self,text: str,target_lang: str='zh-TW',source_lang: Optional[str]=None)->str:
        """
        Google Translate API
        
        retry + exponential backoff
        
        - param text: 需要翻譯的內容
        - param target_lang: 目標語言 如 'zh-TW'
        - param source_lang: 原文語言 如 'en'
        """
        if not text:
            return ''
        
        encode_text = self._encode_paragraphs(text)
        
        payload = {
            'q': encode_text,
            'target': target_lang,
            'format': 'text'
        }
        
        if source_lang:
            payload['source'] = source_lang
        
        try:
            resp = await self.client.post(self.endpoint,json=payload)
            resp.raise_for_status()
            
            data = resp.json()
            raw = data['data']['translations'][0]['translatedText']
            
            final_text = self._decode_paragraphs(raw)
            return final_text
        except Exception as e:
            logger.error(f'[GoogleTranslate] 翻譯失敗: {e}')
            raise
