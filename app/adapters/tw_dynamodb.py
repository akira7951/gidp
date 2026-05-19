from app.adapters.tw_dynamo_client import TwDynamoDBClient

tw_dynamodb_client = TwDynamoDBClient()

async def get_tw_dynamodb_client():
    yield tw_dynamodb_client
