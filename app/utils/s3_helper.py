import json,logging
from typing import Any,Optional,List,Dict
from botocore.exceptions import ClientError

from app.adapters.s3_client import S3Client
from app.core.config import S3_BUCKET, APP_DOMAIN

logger = logging.getLogger(__name__)

class S3Helper:
    """
    S3 工具物件
    - 封裝常用的 S3 操作(上傳、下載、刪除、列表）
    - 支援 bucket 與 object 層級操作
    - 使用 S3Client adapter 管理連線
    """
    
    _s3: Optional[S3Client] = None
    
    @classmethod
    def _get_client(cls)->S3Client:
        if cls._s3 is None:
            cls._s3 = S3Client.get_instance()
        return cls._s3
    
    # Bucket action
    @classmethod
    async def create_bucket(cls,bucket_name: str,region: str = None)->Dict:
        """建立新的 Bucket"""
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                params = {'Bucket': bucket_name}
                if region:
                    params['CreateBucketConfiguration'] = {
                        'LocationConstraint': region
                    }
                await client.create_bucket(**params)
                logger.info(f'Bucket created: {bucket_name}')
                return {'success': True,'bucket': bucket_name}
            except ClientError as e:
                logger.error(f'Create bucket error: {e}')
                raise
    
    @classmethod
    async def delete_bucket(cls,bucket_name: str)->Dict:
        """刪除 Bucket(必須為空)"""
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                await client.delete_bucket(Bucket=bucket_name)
                logger.info(f'Bucket deleted: {bucket_name}')
                return {'success': True,'bucket': bucket_name}
            except ClientError as e:
                logger.error(f'Delete bucket error: {e}')
                raise
    
    @classmethod
    async def list_buckets(cls)->List[Dict]:
        """列出所有 Bucket"""
        s3 = cls._get_client()
        async with s3.client() as client:
            response = await client.list_buckets()
            return [
                {'name': b['Name'],'created': str(b['CreationDate'])}
                for b in response.get('Buckets',[])
            ]
    
    # Object action
    @classmethod
    async def upload_bytes(cls,key: str,data: bytes,content_type: str = 'application/octet-stream',content_disposition: str = None,bucket: str = None)->Dict:
        """上傳 bytes"""
        bucket = bucket or S3_BUCKET
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                params = {
                    'Bucket': bucket,
                    'Key': key,
                    'Body': data,
                    'ContentType': content_type
                }
                if content_disposition:
                    params['ContentDisposition'] = content_disposition
                await client.put_object(**params)
                logger.info(f'Uploaded: s3://{bucket}/{key}')
                return {'success': True,'key': key,'bucket': bucket}
            except ClientError as e:
                logger.error(f'Upload error: {e}')
                raise
    
    @classmethod
    async def upload_json(cls,key: str,data: Any,bucket: str = None)->Dict:
        """上傳 JSON 資料"""
        json_bytes = json.dumps(data,ensure_ascii=False,indent=2).encode('utf-8')
        return await cls.upload_bytes(
            key=key,
            data=json_bytes,
            content_type='application/json',
            bucket=bucket
        )
    
    @classmethod
    async def download_bytes(cls,key: str,bucket: str = None)->bytes:
        """下載檔案 回傳 bytes"""
        bucket = bucket or S3_BUCKET
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                response = await client.get_object(Bucket=bucket,Key=key)
                return await response['Body'].read()
            except ClientError as e:
                logger.error(f'Download error: {e}')
                raise
    
    @classmethod
    async def download_json(cls,key: str,bucket: str = None)->Any:
        """下載 JSON 檔案 回傳 dict"""
        data = await cls.download_bytes(key=key,bucket=bucket)
        return json.loads(data.decode('utf-8'))
    
    @classmethod
    async def delete_object(cls,key: str,bucket: str = None)->Dict:
        """刪除單一物件"""
        bucket = bucket or S3_BUCKET
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                await client.delete_object(Bucket=bucket,Key=key)
                logger.info(f'Deleted: s3://{bucket}/{key}')
                return {'success': True,'key': key}
            except ClientError as e:
                logger.error(f'Delete object error: {e}')
                raise
    
    @classmethod
    async def delete_prefix(cls,prefix: str,bucket: str = None)->Dict:
        """刪除指定 prefix 下的所有物件(等同刪除資料夾)"""
        bucket = bucket or S3_BUCKET
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                objects = []
                paginator = client.get_paginator('list_objects_v2')
                async for page in paginator.paginate(Bucket=bucket,Prefix=prefix):
                    for obj in page.get('Contents',[]):
                        objects.append({'Key': obj['Key']})
                if not objects:
                    return {'success': True,'delete_count': 0}
                
                # 批次刪除 每次最多1000筆
                deleted_count = 0
                for i in range(0,len(objects),1000):
                    batch = objects[i:i+1000]
                    await client.delete_objects(
                        Bucket=bucket,
                        Delete={'Objects': batch}
                    )
                    deleted_count+=len(batch)
                
                logger.info(f'Deleted prefix s3://{bucket}/{prefix} ({deleted_count} objects)')
                return {'success': True,'deleted_count': deleted_count}
            except ClientError as e:
                logger.error(f'Delete prefix error: {e}')
                raise
    
    @classmethod
    async def list_objects(cls,prefix: str = '',bucket: str = None,max_keys: int = 1000)->List[Dict]:
        """列出指定 prefix 下的物件"""
        bucket = bucket or S3_BUCKET
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                response = await client.list_objects_v2(
                    Bucket=bucket,
                    Prefix=prefix,
                    MaxKeys=max_keys
                )
                return [{
                    'key': obj['Key'],
                    'size': obj['Size'],
                    'last_modified': str(obj['LastModified'])
                }for obj in response.get('Contents',[])]
            except ClientError as e:
                logger.error(f'List objects error: {e}')
                raise
    
    @classmethod
    async def exists(cls,key: str,bucket: str = None)->bool:
        """檢查物件是否存在"""
        bucket = bucket or S3_BUCKET
        s3 = cls._get_client()
        async with s3.client() as client:
            try:
                await client.head_object(Bucket=bucket,Key=key)
                return True
            except ClientError:
                return False
    
    @classmethod
    async def generate_presigned_url(cls,key: str,bucket: str = None,expires_in: int = 3600,filename: str = None,inline: bool = False)->str:
        """
        產生預簽名下載 URL
        - expires_in: 過期秒數(預設1小時)
        - filename: 下載時顯示的檔名(Content-Disposition)
        - inline: 是否在瀏覽器內開啟(預設為 False 即下載)
        """
        from urllib.parse import quote
        bucket = bucket or S3_BUCKET
        s3 = cls._get_client()
        async with s3.client() as client:
            params = {
                'Bucket': bucket,'Key': key
            }
            if filename:
                disposition = 'inline' if inline else 'attachment'
                # RFC 5987: 用 UTF-8 編碼處理非 ASCII 檔名
                encoded = quote(filename,safe='')
                params['ResponseContentDisposition'] = (
                    f"{disposition}; filename=\"{encoded}\"; filename*=UTF-8''{encoded}"
                )
            
            url = await client.generate_presigned_url(
                'get_object',
                Params=params,
                ExpiresIn=expires_in
            )

            if APP_DOMAIN:
                from urllib.parse import urlparse,urlunparse
                
                # S3 原始 URL 資訊
                p_url = urlparse(url)
                
                # 應用程式目標 Domain 資訊
                # 處理 APP_DOMAIN 可能沒有帶協定的情況
                domain_val = APP_DOMAIN if '://' in APP_DOMAIN else f'https://{APP_DOMAIN}'
                p_domain = urlparse(domain_val)
                
                # 重新建構 URL
                new_parts = list(p_url)
                new_parts[0] = p_domain.scheme
                new_parts[1] = p_domain.netloc
                if p_url.path.startswith(f'/{bucket}/'):
                    new_parts[2] = p_url.path.replace(f'/{bucket}/', '/', 1)
                
                url = urlunparse(new_parts)

            return url
