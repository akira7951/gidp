import os,base64
from dotenv import load_dotenv

load_dotenv()

# security settings
SECRET_KEY: str = os.getenv('SECRET_KEY')
AES_KEY: str = base64.b64decode(os.getenv('AES_KEY'))
