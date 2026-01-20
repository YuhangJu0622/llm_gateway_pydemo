"""
加密工具模块 - API Key 哈希和 Provider 凭据加密/解密

Requirements: 4.5 - THE Gateway SHALL 对存储的 Provider_Credential 进行加密保护
"""

import hashlib
import secrets
import base64
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken


def generate_api_key(prefix: str = "llm") -> str:
    """
    生成新的 API Key
    
    Args:
        prefix: API Key 前缀，用于标识来源
        
    Returns:
        格式为 "{prefix}_{random_token}" 的 API Key
    """
    # 生成 32 字节的随机 token，编码为 base64
    token = secrets.token_urlsafe(32)
    return f"{prefix}_{token}"


def hash_api_key(api_key: str) -> str:
    """
    对 API Key 进行哈希处理
    
    使用 SHA-256 哈希算法，确保 API Key 不以明文存储
    
    Args:
        api_key: 原始 API Key
        
    Returns:
        64 字符的十六进制哈希值
    """
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def verify_api_key(api_key: str, key_hash: str) -> bool:
    """
    验证 API Key 是否匹配存储的哈希值
    
    Args:
        api_key: 待验证的 API Key
        key_hash: 存储的哈希值
        
    Returns:
        True 如果匹配，否则 False
    """
    return secrets.compare_digest(hash_api_key(api_key), key_hash)


def generate_encryption_key() -> str:
    """
    生成新的 Fernet 加密密钥
    
    Returns:
        Base64 编码的 Fernet 密钥
    """
    return Fernet.generate_key().decode("utf-8")


class CredentialEncryptor:
    """
    Provider 凭据加密器
    
    使用 Fernet 对称加密算法保护敏感凭据
    
    Requirements: 4.5 - THE Gateway SHALL 对存储的 Provider_Credential 进行加密保护
    """
    
    def __init__(self, encryption_key: str):
        """
        初始化加密器
        
        Args:
            encryption_key: Fernet 加密密钥 (base64 编码)
            
        Raises:
            ValueError: 如果密钥格式无效
        """
        if not encryption_key:
            raise ValueError("Encryption key cannot be empty")
        
        try:
            self._fernet = Fernet(encryption_key.encode("utf-8"))
        except Exception as e:
            raise ValueError(f"Invalid encryption key format: {e}")
    
    def encrypt(self, plaintext: str) -> str:
        """
        加密明文数据
        
        Args:
            plaintext: 待加密的明文字符串
            
        Returns:
            Base64 编码的密文
        """
        if not plaintext:
            return ""
        
        encrypted = self._fernet.encrypt(plaintext.encode("utf-8"))
        return encrypted.decode("utf-8")
    
    def decrypt(self, ciphertext: str) -> str:
        """
        解密密文数据
        
        Args:
            ciphertext: Base64 编码的密文
            
        Returns:
            解密后的明文字符串
            
        Raises:
            ValueError: 如果解密失败（密钥不匹配或数据损坏）
        """
        if not ciphertext:
            return ""
        
        try:
            decrypted = self._fernet.decrypt(ciphertext.encode("utf-8"))
            return decrypted.decode("utf-8")
        except InvalidToken:
            raise ValueError("Decryption failed: invalid token or corrupted data")
        except Exception as e:
            raise ValueError(f"Decryption failed: {e}")


# 全局加密器实例（延迟初始化）
_encryptor: Optional[CredentialEncryptor] = None


def init_encryptor(encryption_key: str) -> None:
    """
    初始化全局加密器
    
    Args:
        encryption_key: Fernet 加密密钥
    """
    global _encryptor
    _encryptor = CredentialEncryptor(encryption_key)


def get_encryptor() -> CredentialEncryptor:
    """
    获取全局加密器实例
    
    Returns:
        CredentialEncryptor 实例
        
    Raises:
        RuntimeError: 如果加密器未初始化
    """
    if _encryptor is None:
        raise RuntimeError("Encryptor not initialized. Call init_encryptor() first.")
    return _encryptor


def encrypt_credential(plaintext: str) -> str:
    """
    使用全局加密器加密凭据
    
    Args:
        plaintext: 待加密的明文
        
    Returns:
        加密后的密文
    """
    return get_encryptor().encrypt(plaintext)


def decrypt_credential(ciphertext: str) -> str:
    """
    使用全局加密器解密凭据
    
    Args:
        ciphertext: 待解密的密文
        
    Returns:
        解密后的明文
    """
    return get_encryptor().decrypt(ciphertext)


# JSON 凭据加密/解密辅助函数

import json
from typing import Any


def encrypt_credentials(credentials: dict[str, Any]) -> str:
    """
    加密 JSON 格式的凭据
    
    Args:
        credentials: 凭据字典
        
    Returns:
        加密后的密文字符串
    """
    plaintext = json.dumps(credentials)
    return encrypt_credential(plaintext)


def decrypt_credentials(ciphertext: str) -> dict[str, Any]:
    """
    解密 JSON 格式的凭据
    
    Args:
        ciphertext: 加密的密文字符串
        
    Returns:
        解密后的凭据字典
    """
    plaintext = decrypt_credential(ciphertext)
    return json.loads(plaintext)
