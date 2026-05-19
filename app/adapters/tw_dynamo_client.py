import aioboto3
from typing import Any,Optional,List
from decimal import Decimal
from zoneinfo import ZoneInfo
from botocore.exceptions import ClientError
from boto3.dynamodb.conditions import Key

from app.core.config import (
    AWS_ACCESS_KEY_ID,
    AWS_SECRET_ACCESS_KEY,
    AWS_TW_INDICATOR_REGION,
    TIME_ZONE
)

class TwDynamoDBClient:
    """
    台股指標 DynamoDB 非同步客戶端
    - 獨立 Region (ap-east-2)
    - 適用於 FastAPI 依賴注入
    - 內建自動憑證管理
    """
    def __init__(self):
        self._session = aioboto3.Session()
        self._resource_kwargs = {
            'region_name': AWS_TW_INDICATOR_REGION,
            'aws_access_key_id': AWS_ACCESS_KEY_ID,
            'aws_secret_access_key': AWS_SECRET_ACCESS_KEY
        }
        self._cache: dict[str,Any] = {}
        self._timezone = ZoneInfo(TIME_ZONE)

    async def _get_table(self,table_name: str):
        """取得指定 Table 的物件"""
        if table_name in self._cache:
            return self._cache[table_name]
        async with self._session.resource('dynamodb',**self._resource_kwargs) as dynamodb:
            table = await dynamodb.Table(table_name)
            self._cache[table_name] = table
            return table

    async def get_item(self,table_name: str,key: dict):
        """根據主鍵查詢單筆資料"""
        table = await self._get_table(table_name)
        response = await table.get_item(Key=key)
        return response.get('Item')

    async def query_range(
        self,
        table_name: str,
        pk_value: str,
        sk_start: str,
        sk_end: str,
        scan_forward: bool = True,
        limit: Optional[int] = None
    ) -> List[dict]:
        """
        範圍查詢：pk = X AND sk BETWEEN Y AND Z
        自動處理 DynamoDB 分頁（1MB 回應上限）
        """
        table = await self._get_table(table_name)
        key_expr = Key('pk').eq(pk_value) & Key('sk').between(sk_start,sk_end)
        params = {
            'KeyConditionExpression': key_expr,
            'ScanIndexForward': scan_forward
        }
        if limit:
            params['Limit'] = limit
        try:
            items = []
            while True:
                response = await table.query(**params)
                items.extend(response.get('Items',[]))
                # 若有 LastEvaluatedKey 表示還有下一頁
                last_key = response.get('LastEvaluatedKey')
                if not last_key:
                    break
                params['ExclusiveStartKey'] = last_key
            return items
        except ClientError as e:
            return {'success': False,'error': str(e)}

    async def query_begins_with(
        self,
        table_name: str,
        pk_value: str,
        sk_prefix: str,
        scan_forward: bool = True,
        limit: Optional[int] = None
    ) -> List[dict]:
        """
        前綴查詢：pk = X AND sk begins_with(prefix)
        """
        table = await self._get_table(table_name)
        key_expr = Key('pk').eq(pk_value) & Key('sk').begins_with(sk_prefix)
        params = {
            'KeyConditionExpression': key_expr,
            'ScanIndexForward': scan_forward
        }
        if limit:
            params['Limit'] = limit
        try:
            response = await table.query(**params)
            return response.get('Items',[])
        except ClientError as e:
            return {'success': False,'error': str(e)}

    @staticmethod
    def convert_decimals(obj):
        """遞迴轉換 DynamoDB Decimal 為 Python int/float"""
        if isinstance(obj,list):
            return [TwDynamoDBClient.convert_decimals(i) for i in obj]
        elif isinstance(obj,dict):
            return {k: TwDynamoDBClient.convert_decimals(v) for k,v in obj.items()}
        elif isinstance(obj,Decimal):
            return int(obj) if obj == obj.to_integral_value() else float(obj)
        return obj
