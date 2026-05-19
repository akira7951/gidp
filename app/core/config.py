import os
from dotenv import load_dotenv
from typing import List

load_dotenv()

# basic application settings
APP_DOMAIN: str = os.getenv('APP_DOMAIN')
PROJECT_NAME: str = os.getenv('PROJECT_NAME')
TIME_ZONE: str = os.getenv('TIME_ZONE','Asia/Taipei')
ENVIRONMENT: str = os.getenv('ENVIRONMENT')
DOCS: str = os.getenv('DOCS','/docs')
DOCS_USERNAME: str = os.getenv('DOCS_USERNAME','')
DOCS_PASSWORD: str = os.getenv('DOCS_PASSWORD','')
ENABLE_SCHEDULER: bool = os.getenv('ENABLE_SCHEDULER',False).lower() in ('1','true','yes')

# CORS
ALLOWED_HOST = os.getenv('ALLOWED_HOST')
ALLOWED_HOST: List[str] = [h.strip() for h in ALLOWED_HOST.split(",") if h.strip()]

# Admin
COOKIE_SECURE: bool = os.getenv('COOKIE_SECURE',False).lower() in ('1','true')
HTTP_ONLY: bool = os.getenv('HTTP_ONLY',False).lower() in ('1','true')
MAX_AGE: int = os.getenv('MAX_AGE',14400)

# RQ
RQ_DEFAULT_TIMEOUT = os.getenv('RQ_DEFAULT_TIMEOUT',14400)
RQ_TTL = os.getenv('RQ_TTL',604800)

# redis
REDIS_HOST: str = os.getenv('REDIS_HOST')
REDIS_PASSWORD: str = os.getenv('REDIS_PASSWORD')
REDIS_PORT: str = os.getenv('REDIS_PORT',2330)
REDIS_DB: int = int(os.getenv('REDIS_DB','0'))

# mysql
DB_HOST_WRITE: str = os.getenv('DB_HOST_WRITE')
DB_HOST_READ: str = os.getenv('DB_HOST_READ')
DB_PORT_WRITE: int = os.getenv('DB_PORT_WRITE')
DB_PORT_READ: int = os.getenv('DB_PORT_READ')
DB_USERNAME: str = os.getenv('DB_USERNAME')
DB_PASSWORD: str = os.getenv('DB_PASSWORD')
DB_NAME: str = os.getenv('DB_NAME')

# AWS
AWS_ACCESS_KEY_ID: str = os.getenv('AWS_ACCESS_KEY_ID')
AWS_SECRET_ACCESS_KEY: str = os.getenv('AWS_SECRET_ACCESS_KEY')
AWS_REGION: str = os.getenv('AWS_REGION')
# TW dynamo region
AWS_TW_INDICATOR_REGION: str = os.getenv('AWS_TW_REGION')
# dynamo
DYNAMODB_TABLE: str = os.getenv('DYNAMODB_TABLE')
# S3
S3_BUCKET: str = os.getenv('S3_BUCKET')

# S&P global
SNP_BASE_URL: str = os.getenv('SNP_BASE_URL','https://api-ciq.marketintelligence.spglobal.com/gdsapi/rest')
SNP_AUTH_URL: str = os.getenv('SNP_AUTH_URL',f'{SNP_BASE_URL}/authenticate/api/v1/token')
SNP_REFRESH_URL: str = os.getenv('SNP_REFRESH_URL',f'{SNP_BASE_URL}/authenticate/api/v1/tokenRefresh')
SNP_DATA_URL: str = os.getenv('SNP_DATA_URL',f'{SNP_BASE_URL}/v3/clientservice.json')
SNP_USERNAME: str = os.getenv('SNP_USERNAME')
SNP_PASSWORD: str = os.getenv('SNP_PASSWORD')

#snowflake
SNOWFLAKE_USER: str = os.getenv('SNOWFLAKE_USER')
SNOWFLAKE_PASSWORD: str = os.getenv('SNOWFLAKE_PASSWORD')
SNOWFLAKE_ACCOUNT: str = os.getenv('SNOWFLAKE_ACCOUNT')
SNOWFLAKE_WAREHOUSE: str = os.getenv('SNOWFLAKE_WAREHOUSE')
SNOWFLAKE_DATABASE: str = os.getenv('SNOWFLAKE_DATABASE')
SNOWFLAKE_SCHEMA: str = os.getenv('SNOWFLAKE_SCHEMA')

# spgmi api sdk
SPGMI_USERNAME: str = os.getenv('SPGMI_USERNAME')
SPGMI_PASSWORD: str = os.getenv('SPGMI_PASSWORD')

# refinitiv
REFINITIV_APPID: str = os.getenv('REFINITIV_APPID')
REFINITIV_USERNAME: str = os.getenv('REFINITIV_USERNAME')
REFINITIV_PASSWORD: str = os.getenv('REFINITIV_PASSWORD')
REFINITIV_NEWS_PASSWORD: str = os.getenv('REFINITIV_NEWS_PASSWORD')

# VA
VA_URL: str = os.getenv('VA_URL','https://app.visiblealpha.com')
VA_USERNAME: str = os.getenv('VA_USERNAME')
VA_PASSWORD: str = os.getenv('VA_PASSWORD')

# Finchat
FINCHAT_URL: str = os.getenv('FINCHAT_URL','https://datafeed.finchat.io/')
FINCHAT_API_KEY: str = os.getenv('FINCHAT_API_KEY')

# tradeing economic
TRADING_ECONOMIC: str = os.getenv('TRADING_ECONOMIC','https://api.tradingeconomics.com/')
TRADING_ECONOMIC_API_KEY: str = os.getenv('TRADING_ECONOMIC_API_KEY')

# alphavantage
ALPHAVANTAGE_URL: str = os.getenv('ALPHAVANTAGE_URL','https://www.alphavantage.co/query?')
ALPHAVANTAGE_TOKEN: str= os.getenv('ALPHAVANTAGE_TOKEN')

# Google API
GOOGLE_API_KEY: str = os.getenv('GOOGLE_API_KEY')
GOOGLE_TRANSLATE_URL: str = os.getenv('GOOGLE_TRANSLATE_URL','https://translation.googleapis.com/language/translate/v2')
GOOGLE_CHAT_WEBHOOK_TEST: str = os.getenv('GOOGLE_CHAT_WEBHOOK_TEST')

# Gemini
GEMINI_API_KEY: str = os.getenv('GEMINI_API_KEY')

# GCP Vertex AI (Gemini ADC)
GOOGLE_ADC_SECRET_NAME: str = os.getenv('GOOGLE_ADC_SECRET_NAME')
GOOGLE_CLOUD_PROJECT: str = os.getenv('GOOGLE_CLOUD_PROJECT')
GOOGLE_CLOUD_LOCATION: str = os.getenv('GOOGLE_CLOUD_LOCATION','global')

# yt-dlp Proxy (Webshare residential proxy for YouTube)
YT_PROXY: str = os.getenv('YT_PROXY','')
