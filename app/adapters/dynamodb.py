from app.adapters.dynamo_client import DynamoDBClient

dynamodb_client = DynamoDBClient()

async def get_dynamodb_client():
    yield dynamodb_client
