import google.generativeai as genai
from app.core.config import GEMINI_API_KEY

class GeminiAdapter:
    _instance = None
    _model = None
    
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
        
        self._model = genai.GenerativeModel('gemini-3-flash-preview')
    
    def get_model(self):
        return self._model

gemini_adapter = GeminiAdapter()
