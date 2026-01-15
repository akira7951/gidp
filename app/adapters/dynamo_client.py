import aioboto3
from typing import Any,Optional,Dict,List
from zoneinfo import ZoneInfo
from botocore.exceptions import ClientError
from boto3.dynamodb.conditions import Key

from app.core.config import(
    AWS_ACCESS_KEY_ID,
    AWS_SECRET_ACCESS_KEY,
    AWS_REGION,
    TIME_ZONE
)

class DynamoDBClient:
    """
    AWS DynamoDB 非同步客戶端
    - 支援多 Table
    - 適用於 FastAPI 依賴注入
    - 內建自動憑證管理
    """
    def __init__(self):
        self._session = aioboto3.Session()
        self._resource_kwargs = {
            'region_name': AWS_REGION,
            'aws_access_key_id': AWS_ACCESS_KEY_ID,
            'aws_secret_access_key': AWS_SECRET_ACCESS_KEY
        }
        self._cache: dict[str,Any] = {}
        self._timezone = ZoneInfo(TIME_ZONE)
    
    async def _get_resource(self):
        """
        取得非同步 DynamoDB 資源物件
        """
        return await self._session.resource('dynamodb',**self._resource_kwargs).__aenter__()
    
    async def _get_table(self,table_name: str):
        """
        取得指定 Table 的物件
        """
        if table_name in self._cache:
            return self._cache[table_name]
        
        async with self._session.resource('dynamodb',**self._resource_kwargs) as dynamodb:
            table = await dynamodb.Table(table_name)
            self._cache[table_name] = table
            return table
    
    # CRUD
    async def put_item(self,table_name: str,item: dict):
        """
        插入或覆蓋一筆資料
        """
        table = await self._get_table(table_name)
        await table.put_item(Item=item)
        return {'success': True,'message': f'Item saved to {table_name}'}
    
    async def get_item(self,table_name: str,key: dict):
        """
        根據主鍵查詢單筆資料
        """
        table = await self._get_table(table_name)
        response = await table.get_item(Key=key)
        return response.get('Item')
    
    async def delete_item(self,table_name: str,key: dict):
        """
        刪除單筆資料
        """
        table = await self._get_table(table_name)
        await table.delete_item(Key=key)
        return {'success': True,'message': f'Item deleted from {table_name}'}

    # extension
    async def query_items(
        self,
        table_name: str,
        key_name: str,
        key_value: Any,
        index_name: Optional[str] = None,
        filter_expression: Optional[Any] = None,
        limit: Optional[int] = None
    )->List[dict]:
        """
        查詢符合條件的多筆資料（使用 Partition Key）
        - key_name/key_value 必填
        - 可選 index_name 與 filter_expression
        """
        table = await self._get_table(table_name)
        
        query_params = {
            'KeyConditionExpression': Key(key_name).eq(key_value)
        }
        
        if index_name:
            query_params['IndexName'] = index_name
        if filter_expression:
            query_params['FilterExpression'] = filter_expression
        if limit:
            query_params['Limit'] = limit
        
        try:
            response = await table.query(**query_params)
            return response.get('Items',[])
        except ClientError as e:
            return {'success': False,'error': str(e)}

    async def update_item(
        self,
        table_name: str,
        key: dict,
        update_data: dict
    ):
        """
        更新指定欄位（部分更新）
        """
        table = await self._get_table(table_name)
        
        update_expr = 'SET'+', '.join(f'#{k} = :{k}' for k in update_data.keys())
        expr_attr_names = {f'#{k}': k for k in update_data.keys()}
        expr_attr_values = {f':{k}': v for k,v in update_data.keys()}
        
        try:
            await table.update_item(
                Key=key,
                UpdateExpression=update_expr,
                ExpressionAttributeNames=expr_attr_names,
                ExpressionAttributeValues=expr_attr_values,
                ReturnValues="UPDATED_NEW",
            )
            return {'success': True,'message': 'Item updated successfully'}
        except ClientError as e:
            return {'success': False,'error': str(e)}
    
    async def scan_items(
        self,
        table_name: str,
        filter_expression: Optional[Any] = None,
        limit: Optional[int] = None
    )->List[dict]:
        """
        掃描整張表（可帶條件）
        """
        table = await self._get_table(table_name)
        
        scan_params: Dict[str,Any] = {}
        if filter_expression:
            scan_params['FilterExpression'] = filter_expression
        if limit:
            scan_params['Limit'] = limit
        
        try:
            response = await table.scan(**scan_params)
            return response.get('Items',{})
        except ClientError as e:
            return {'success': False,'error': str(e)}
