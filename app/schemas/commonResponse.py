from pydantic import BaseModel
from typing import Optional,Any

class AppResponse(BaseModel):
    success: bool
    message: str
    elapsed_seconds: Optional[float] = None
    data: Optional[Any] = None

class PaginatedResponse(BaseModel):
    success: bool
    message: str
    elapsed_seconds: Optional[float] = None
    pagination: Optional[dict] = None
    data: Optional[Any] = None

class SyncResponse(BaseModel):
    status: str
    elapsed_seconds: float
    total_processed: int
    inserted: int
    updated: int
    errors: list[str] = None

class VaResponse(BaseModel):
    success: bool
    message: str
    elapsed_seconds: Optional[float] = None
    statistics: Optional[dict] = None
    data: Optional[Any] = None
