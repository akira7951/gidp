import aioboto3
from typing import Optional
from botocore.exceptions import ClientError

from app.core.config import(
    AWS_ACCESS_KEY_ID,
    AWS_SECRET_ACCESS_KEY,
    AWS_REGION
)

class S3Client:
    _instance: Optional['S3Client'] = None

    def __init__(self):
        self._session = aioboto3.Session()
        self._client_kwargs = {
            'region_name': AWS_REGION,
            'aws_access_key_id': AWS_ACCESS_KEY_ID,
            'aws_secret_access_key': AWS_SECRET_ACCESS_KEY
        }

    @classmethod
    def get_instance(cls)->'S3Client':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def client(self):
        """取得 S3 async client context manager"""
        return self._session.client('s3',**self._client_kwargs)
