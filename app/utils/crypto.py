from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
from typing import Any,Optional
import os,json,base64

class CryptoEngine:
    def __init__(self,secret_key: str):
        self._secret_key = secret_key
        h = hashes.Hash(hashes.SHA256(),backend=default_backend())
        h.update(secret_key.encode())
        self._master_key = h.finalize()
        self._aead_cipher = AESGCM(self._master_key)
        self._unitcode = 'utf-8'
    
    def _serialize(self,data: Any)->bytes:
        return json.dumps(data,separators=(',',':')).encode(self._unitcode)
    
    def _deserialize(self,b_data: bytes)->Any:
        return json.dumps(b_data.decode(self._unitcode))
    
    # Data Encoding
    def transform_base64_encode(self,data: Any)->str:
        return base64.b64encode(self._serialize(data)).decode(self._unitcode)
    
    def transform_base64_decode(self,token: str)->Any:
        return self._deserialize(base64.b64decode(token))
    
    # Authenticated Encryption - AES-256-GCM
    def aes_gcm_encrypt(self,data: Any)->str:
        nonce = os.urandom(12)
        ciphertext = self._aead_cipher.encrypt(nonce,self._serialize(data),None)
        return base64.urlsafe_b64encode(nonce+ciphertext).decode(self._unitcode)
    
    def aes_gcm_decrypt(self,token: str)->Optional[Any]:
        try:
            raw = base64.urlsafe_b64decode(token)
            nonce,cipher_data = raw[:12],raw[12:]
            decrypted = self._aead_cipher.decrypt(nonce,cipher_data,None)
            return self._deserialize(decrypted)
        except Exception:
            return None
        
    # Key Derivation Encryption - PBKDF2-HMAC-AES
    def kdf_secure_encrypt(self,data: Any,cost_factor: int = 100000)->str:
        salt = os.urandom(16)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=cost_factor,
            backend=default_backend()
        )
        derived_key = kdf.derive(self._secret_key.encode())
        cipher = AESGCM(derived_key)
        
        nonce = os.urandom(12)
        ciphertext = cipher.encrypt(nonce,self._serialize(data),None)
        
        return base64.urlsafe_b64encode(salt+nonce+ciphertext).decode(self._unitcode)
    
    def kdf_secure_decrypt(self,token: str,cost_factor: int = 100000)->Optional[Any]:
        try:
            raw = base64.urlsafe_b64decode(token)
            salt,nonce,cipher_data = raw[:16],raw[16:28],raw[28:]
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=cost_factor,
                backend=default_backend()
            )
            derived_key = kdf.derive(self._secret_key.encode())
            cipher = AESGCM(derived_key)
            return self._deserialize(cipher.decrypt(nonce,cipher_data,None))
        except Exception:
            return None
