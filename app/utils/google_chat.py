import logging,httpx

from app.core.config import GOOGLE_CHAT_WEBHOOK_TEST

logger = logging.getLogger(__name__)

class GoogleChatNotifier:
    """Google Chat Webhook Notifier"""
    
    def __init__(self,webhook_url: str = GOOGLE_CHAT_WEBHOOK_TEST):
        self.webhook_url = webhook_url
    
    async def _post(self,payload: dict)->bool:
        """發送 post 到 webhook"""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(self.webhook_url,json=payload)
                if resp.status_code == 200:
                    logger.info(f'[GoogleChat] Message sent successfully')
                    return True
                else:
                    logger.warning(f'[GoogleChat] Failed: {resp.status_code} {resp.text[:200]}')
                    return False
        except Exception as e:
            logger.error(f'[GoogleChat] Error sending message: {e}')
            return False
    
    async def send(self,text: str)->bool:
        """傳送純文字訊息"""
        payload = {'text': text}
        return await self._post(payload)
    
    async def send_card(self,title: str,subtitle: str = '',body: str = '')->bool:
        """傳送 Card V2 格式訊息"""
        widgets = []
        if body:
            widgets.append({
                'textParagraph': {'text': body}
            })
        
        payload = {
            'cardsV2': [{
                'cardId': 'notification',
                'card': {
                    'header': {
                        'title': title,
                        'subtitle': subtitle,
                    },
                    'sections': [{
                        'widgets': widgets
                    }] if widgets else []
                }
            }]
        }
        return await self._post(payload)

notifier = GoogleChatNotifier()
