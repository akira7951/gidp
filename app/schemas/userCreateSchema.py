from pydantic import BaseModel,EmailStr,field_validator
import re

class UserCreateSchema(BaseModel):
    username: str
    email: EmailStr
    password: str
    role_id: int = 1
    
    @field_validator('password')
    @classmethod
    def validate_password_strength(cls,v: str)->str:
        if not (8 <= len(v) <= 20):
            raise ValueError('Password must be 8-20 characters long')
        if not re.search(r'[A-Za-z]',v) or not re.search(r'\d',v):
            raise ValueError('Password must contain both letters and numbers')
        return v
