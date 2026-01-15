from pydantic import BaseModel,ConfigDict

class CountrySchema(BaseModel):
    COUNTRYID: int
    COUNTRY: str | None = None
    ISOCOUNTRY2: str | None = None
    ISOCOUNTRY3: str | None = None
    REGIONID: int | None = None
    REGION: str | None = None
    
    model_config = ConfigDict(from_attributes=True)