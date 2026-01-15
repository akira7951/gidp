from google.generativeai.types import GenerationConfig,SafetySettingDict
from google.api_core.exceptions import ResourceExhausted,ServiceUnavailable,DeadlineExceeded,GoogleAPICallError
import logging,asyncio
from app.adapters.gemini_adapter import gemini_adapter

class AIGemini:
    def __init__(self):
        self.model = gemini_adapter.get_model()
        
        # 預設 config
        self.default_config = GenerationConfig(
            temperature=0.7,
            top_p=0.9,
            top_k=40,
            max_output_tokens=8192
        )
        
        self.safety_settings = [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
        ]
    
    def _split_text(self,text: str,max_chunk_size: int=2000)->list[str]:
        """
        強化的分段邏輯：
        1. 優先嘗試用 \n\n (段落) 切割
        2. 如果段落過長，則退化用 \n (行) 切割
        3. 確保沒有任何一個 chunk 超過 max_chunk_size
        """
        if not text:
            return []
        
        if len(text) <= max_chunk_size:
            return [text]

        chunks = []
        current_chunk = ''
        
        paragraphs = text.split('\n\n')
        
        for para in paragraphs:
            if len(para) > max_chunk_size:
                sub_lines = para.split('\n')
                for line in sub_lines:
                    if len(current_chunk)+len(line) < max_chunk_size:
                        current_chunk+=('\n' if current_chunk else '')+line
                    else:
                        if current_chunk: chunks.append(current_chunk)
                        current_chunk = line
                
                if current_chunk: 
                    current_chunk+='\n\n'
                continue
            
            if len(current_chunk)+len(para) < max_chunk_size:
                if current_chunk:
                    current_chunk+='\n\n'+para
                else:
                    current_chunk = para
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = para
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks
    
    async def generate_text(self,prompt: str,temperature: float = None)->str:
        """通用生成方法"""
        config = self.default_config
        if temperature is not None:
            config = GenerationConfig(
                temperature=temperature,
                top_p=self.default_config.top_p,
                top_k=self.default_config.top_k,
                max_output_tokens=self.default_config.max_output_tokens
            )
        
        try:
            response = await self.model.generate_content_async(
                prompt,
                generation_config=config,
                safety_settings=self.safety_settings,
                request_options={'timeout': 600}
            )
            
            if not response.text: return ''
            return response.text.strip()
        except Exception as e:
            raise e

    async def translate(self,text: str,tone: str = '專業、誠懇且具備商業說服力')->str:
        """
        專用翻譯
        - param text: 待翻譯的英文
        - param tone: 語氣 (例如：專業、輕鬆、口語)
        """
        text_chunks = self._split_text(text,max_chunk_size=15000)
        total_chunks = len(text_chunks)
        full_translation = []
        
        system_prompt_base = self._get_translation_prompt(tone)

        for i,chunk in enumerate(text_chunks):
            if not chunk.strip(): continue
            
            part_instruction = ''
            if total_chunks > 1:
                part_instruction = f'\n\n[System Instruction: This is part {i+1} of {total_chunks}. Translate ONLY the content below.]'
            full_prompt = f'{system_prompt_base}{part_instruction}\n\nOriginal Text:\n{chunk}'

            chunk_result = ''
            for attempt in range(3):
                try:
                    response = await self.model.generate_content_async(
                        full_prompt,
                        generation_config=self.default_config,
                        safety_settings=self.safety_settings,
                        request_options={'timeout': 600}
                    )
                    chunk_result = response.text if response.text else ''
                    break
                except Exception as e:
                    if attempt == 2:
                        logging.error(f'Translate chunk {i+1} failed: {e}')
                    await asyncio.sleep(2 ** attempt)
            
            full_translation.append(chunk_result)
            
            # 段落間隔
            if i < total_chunks - 1:
                full_translation.append("\n\n")

        return ''.join(full_translation).strip()

    async def translate_stream(self,text: str,tone: str = '專業、誠懇且具備商業說服力'):
        """支援超長文字分段 + 自動重試機制"""
        text_chunks = self._split_text(text,max_chunk_size=15000)
        total_chunks = len(text_chunks)
        
        system_prompt_base = self._get_translation_prompt(tone)
        
        for i,chunk in enumerate(text_chunks):
            if not chunk.strip(): continue

            part_instruction = ''
            if total_chunks > 1:
                part_instruction = f'\n\n[System Instruction: This is part {i+1} of {total_chunks}. Translate ONLY the content below.]'
            
            full_prompt = f'{system_prompt_base}{part_instruction}\n\nOriginal Text:\n{chunk}'

            max_retries = 3
            chunk_success = False
            
            for attempt in range(max_retries):
                try:
                    response = await self.model.generate_content_async(
                        full_prompt,
                        generation_config=self.default_config,
                        safety_settings=self.safety_settings,
                        stream=True,
                        request_options={'timeout': 600}
                    )
                    
                    async for res_chunk in response:
                        if res_chunk.parts:
                            try:
                                if res_chunk.text:
                                    yield res_chunk.text
                            except ValueError:
                                pass
                    
                    chunk_success = True
                    break 
                except (ResourceExhausted,ServiceUnavailable,DeadlineExceeded,GoogleAPICallError) as api_error:
                    if attempt < max_retries - 1:
                        wait_time = 2 * (2 ** attempt)
                        await asyncio.sleep(wait_time)
                    else:
                        logging.error(f'Gemini API Retry Failed for chunk {i+1}: {api_error}')
                        yield f'\n[系統忙碌，此段落翻譯中斷]\n'
                except Exception as e:
                    logging.error(f'Gemini Unknown Error: {str(e)}')
                    yield f'\n[翻譯發生錯誤: {str(e)}]\n'
                    break
            
            # 確保段落之間有空行
            if i < total_chunks - 1:
                yield "\n\n"
                await asyncio.sleep(0.1)
    
    def _get_translation_prompt(self,tone: str)->str:
        return f"""
        <prompt_settings>
            <role>
                你是一位專精於企業品牌與技術文件的繁體中文翻譯專家。
                你的任務是將「公司簡介」或「技術文檔」翻譯成流暢的台灣繁體中文，必須兼顧商業專業度與在地閱讀習慣。
            </role>

            <style_guide>
                <tone_requirement>{tone}</tone_requirement>
                <instruction>請依據上述語氣要求進行翻譯，確保行文流暢，適合放入公司官網或商業提案中。</instruction>
            </style_guide>

            <constraints>
                <constraint name="No_Translation_Rule" priority="Critical">
                    <rule>1. 公司名稱、品牌名稱、軟體產品名稱：一律保留英文原文。</rule>
                    <rule>2. 程式碼變數、API 參數、專有技術代號：絕對不可翻譯 (如 user_id, API Key, config, false/true)。</rule>
                    <rule>3. 人名、機構名：保留英文原文。</rule>
                    <rule>4. 例外：只有極度知名的跨國企業或通用名詞，才在英文後加上括號 (例如：Google (谷歌)、AI (人工智慧))，否則保持原樣。</rule>
                </constraint>

                <constraint name="Localization_TW" priority="High">
                    <rule>嚴格使用台灣科技界與商業界的習慣用語，禁止使用中國大陸用語。</rule>
                    <vocabulary_mapping>
                        <item>Server -> 伺服器 (禁止：服務器)</item>
                        <item>Project -> 專案 (禁止：項目)</item>
                        <item>Information -> 資訊 (禁止：信息)</item>
                        <item>Video -> 影片 (禁止：視頻)</item>
                        <item>Quality -> 品質 (禁止：質量)</item>
                        <item>Software -> 軟體 (禁止：軟件)</item>
                        <item>User -> 使用者 (禁止：用戶 - 視語境，App/Web多用使用者)</item>
                        <item>Database -> 資料庫 (禁止：數據庫)</item>
                        <item>Optimize -> 最佳化 (禁止：優化)</item>
                        <item>Digital -> 數位 (禁止：數字)</item>
                        <item>Online -> 線上 (禁止：在線)</item>
                    </vocabulary_mapping>
                </constraint>

                <constraint name="Output_Format" priority="Medium">
                    <rule>直接輸出翻譯後的內容，**嚴禁**包含任何「好的，這是翻譯」、「以下是翻譯結果」等開場白或結尾。</rule>
                    <rule>保持原始段落結構，不要隨意合併。</rule>
                    <rule>中英文之間必須保留一個半形空格。</rule>
                </constraint>
            </constraints>

            <workflow>
                1. 接收輸入文本，確認語氣需求 ({tone})。
                2. 掃描文本，鎖定「不翻譯」的變數與專有名詞。
                3. 執行翻譯，並強制套用台灣在地化詞彙表。
                4. 移除所有非翻譯內容的對話文字。
                5. 輸出純淨的翻譯結果。
            </workflow>
        </prompt_settings>
        """