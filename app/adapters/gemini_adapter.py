import google.generativeai as genai
from app.core.config import GEMINI_API_KEY

DEFAULT_MODEL = 'gemini-3-flash-preview'

class GeminiAdapter:
    _instance = None
    _models: dict = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(GeminiAdapter,cls).__new__(cls)
            cls._instance._initialize_client()
        return cls._instance

    def _initialize_client(self):
        """初始化 Google GemAI Client"""
        if not GEMINI_API_KEY:
            raise ValueError('GEMINI_API_KEY is missing in environment variables')
        genai.configure(api_key=GEMINI_API_KEY)

    def get_model(self,model_name: str = DEFAULT_MODEL):
        """取得 model 實例（快取），預設使用 flash，逐字稿傳入 'gemini-3-pro-preview'"""
        if model_name not in self._models:
            self._models[model_name] = genai.GenerativeModel(model_name)
        return self._models[model_name]

gemini_adapter = GeminiAdapter()
