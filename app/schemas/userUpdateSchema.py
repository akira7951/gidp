from pydantic import BaseModel,field_validator
from typing import Optional
import re

class UserUpdateSchema(BaseModel):
    username: str
    role_id: int
    is_active: int
    password: Optional[str] = None

    @field_validator('password')
    @classmethod
    def validate_password_strength(cls,v):
        if v is None or v == '':
            return None
        if not (8 <= len(v) <= 20):
            raise ValueError('Password must be 8-20 characters long')
        if not re.search(r'[A-Za-z]',v) or not re.search(r'\d',v):
            raise ValueError('Password must contain both letters and numbers')
        return v
