from fastapi import APIRouter,status

from app.schemas.exampleResponse import ExampleResponse
from app.api.services import example_service

router = APIRouter()

@router.get('/',summary='Example Endpoint',status_code=status.HTTP_200_OK,response_model=ExampleResponse)
async def example():
    """Example"""
    return example_service.example()
