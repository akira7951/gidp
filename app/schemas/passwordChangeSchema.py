from pydantic import BaseModel,field_validator
import re

class PasswordChangeSchema(BaseModel):
    current_password: str
    new_password: str
    confirm_password: str

    @field_validator('new_password')
    @classmethod
    def validate_password_strength(cls,v):
        if not (8 <= len(v) <= 20):
            raise ValueError('密碼長度需 8-20 字元')
        if not re.search(r'[A-Za-z]',v) or not re.search(r'\d',v):
            raise ValueError('密碼需包含英文與數字')
        return v

    @field_validator('confirm_password')
    @classmethod
    def passwords_match(cls,v,info):
        new_pw = info.data.get('new_password')
        if new_pw and v != new_pw:
            raise ValueError('新密碼與確認密碼不一致')
        return v
