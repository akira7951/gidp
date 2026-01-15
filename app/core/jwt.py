import jwt
from datetime import datetime,timedelta
from typing import Dict,Optional,Any
from zoneinfo import ZoneInfo
from app.core.config import TIME_ZONE
from app.core.security import SECRET_KEY

class JWTHandler:
    def __init__(self,secret_key: str,algorithm: str = 'HS256',access_token_expire_minutes: int = 60):
        self.secret_key = secret_key
        self.algorithm = algorithm
        self.expire_minutes = access_token_expire_minutes
        self.tz = ZoneInfo(TIME_ZONE)
    
    def create_access_token(self,data: Dict[str, Any],expires_delta: Optional[timedelta] = None)->str:
        """
        建立 JWT Token
        - param data: Payload 資料 (例如 user_id, email)
        - param expires_delta: 指定過期時間 (選填)
        - return: 加密後的 Token 字串
        """
        to_encode = data.copy()
        
        now = datetime.now(self.tz)
        
        if expires_delta:
            expire = now+expires_delta
        else:
            expire = now+timedelta(minutes=self.expire_minutes)
        
        to_encode.update({'exp': expire,'iat': now})
        
        encoded_jwt = jwt.encode(to_encode,self.secret_key,algorithm=self.algorithm)
        return encoded_jwt
    
    def decode_token(self,token: str)->Dict[str,Any]:
        """
        解碼 JWT Token
        - param token: JWT 字串
        - return: Payload Dict
        - raises ValueError: 當 Token 過期或無效時
        """
        try:
            payload = jwt.decode(token,self.secret_key,algorithms=[self.algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            raise ValueError('Token has expired')
        except jwt.PyJWTError:
            raise ValueError('Invalid token')

jwt_handler = JWTHandler(secret_key=SECRET_KEY,access_token_expire_minutes=240)
