from fastapi import APIRouter,Depends,Query

from app.adapters.dynamodb import get_dynamodb_client
from app.adapters.dynamo_client import DynamoDBClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from app.adapters.snowflake_client import get_sf_db
from app.core.database import get_db
from app.schemas.exampleResponse import TestResponse
from app.api.services import test_service

router = APIRouter()

@router.post('/test-1',summary='Dynamo connection',response_model=TestResponse)
async def test_1(
    dynamo: DynamoDBClient = Depends(get_dynamodb_client),
    db: AsyncSession = Depends(get_db)
):
    return await test_service.test_1(dynamo,db)

@router.post('/test-2',summary='test 2',response_model=TestResponse)
async def test_2(
    sfdb: Session = Depends(get_sf_db),
    db: AsyncSession = Depends(get_db)
):
    return await test_service.test_2(sfdb,db)

@router.post('/test-3',summary='GoogleTranslate',response_model=TestResponse)
async def test_3(
    db: AsyncSession = Depends(get_db)
):
    return await test_service.test_3(db)

@router.post('/test-4',summary='Redis test',response_model=TestResponse)
async def test_4():
    return await test_service.test_4()

@router.post('/test-5',summary='SPG Connection')
async def test_5():
    return await test_service.test_5()

@router.post('/test-6',summary='RQ TEST',response_model=TestResponse)
async def run_task(
    x: int = Query(...,description='INT value'),
    y: int = Query(...,description='INT value')
):
    return await test_service.test_6(x,y)

@router.post('/test-7',summary='Gemini Test',response_model=TestResponse)
async def test_7():
    return await test_service.test_7()

@router.post('/search_organization',summary='Search Organization',response_model=TestResponse)
async def get_search_organization(
    stock_code: str = Query(...,description='Stock code')
):
    return await test_service.search_organization(stock_code)

@router.get('/get_ceo',summary='CEO',response_model=TestResponse)
async def get_ceo(
    stock_code: str = Query(...,description='Stock code')
):
    return await test_service.get_company_profile_and_ceo(stock_code)
