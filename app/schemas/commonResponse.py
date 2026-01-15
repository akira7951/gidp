from pydantic import BaseModel
from typing import Optional,Any

class AppResponse(BaseModel):
    success: bool
    message: str
    elapsed_seconds: Optional[float] = None
    data: Optional[Any] = None
