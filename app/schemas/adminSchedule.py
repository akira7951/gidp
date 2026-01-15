from pydantic import BaseModel
from typing import List,Optional

class ScheduleCreate(BaseModel):
    cid: int

class ScheduleBatch(BaseModel):
    cids: List[int]

class ScheduleUpdate(BaseModel):
    cid: int

class DescriptionUpdate(BaseModel):
    short_desc_zh: Optional[str] = None
    long_desc_zh: Optional[str] = None
