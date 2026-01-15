from pydantic import BaseModel
from typing import Optional,Any

class ExampleResponse(BaseModel):
    detail: str

class TestResponse(BaseModel):
    success: bool
    detail: str
    data: Optional[Any] = None
