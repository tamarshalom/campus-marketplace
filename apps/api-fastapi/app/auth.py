"""
Authentication utilities for Campus Market API.

This module provides core authentication functions including password hashing,
JWT token creation, and token validation.
"""

import os
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__default_rounds=12)

# JWT Configuration
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-super-secret-jwt-key-change-this-in-production")
ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "30"))


def hash_password(password: str) -> str:
    """
    Hash a password using bcrypt.
    
    Args:
        password: Plain text password to hash
        
    Returns:
        Hashed password string
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against its hash.
    
    Args:
        plain_password: Plain text password to verify
        hashed_password: Hashed password to verify against
        
    Returns:
        True if password matches, False otherwise
    """
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    user_id: UUID, 
    university_id: Optional[int] = None,
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create a JWT access token.
    
    Args:
        user_id: UUID of the user
        university_id: Optional university ID
        expires_delta: Optional custom expiration time
        
    Returns:
        Encoded JWT token string
    """
    to_encode = {
        "sub": str(user_id),  # Subject (user ID)
        "iat": datetime.utcnow(),  # Issued at
        "exp": datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    }
    
    # Add university_id to payload if provided
    if university_id is not None:
        to_encode["university_id"] = university_id
    
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_token(token: str) -> dict:
    """
    Verify and decode a JWT token.
    
    Args:
        token: JWT token string to verify
        
    Returns:
        Decoded token payload
        
    Raises:
        JWTError: If token is invalid or expired
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError as e:
        raise JWTError(f"Invalid token: {str(e)}")


def get_user_id_from_token(token: str) -> UUID:
    """
    Extract user ID from a JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        User UUID from token
        
    Raises:
        JWTError: If token is invalid or user_id is missing
    """
    payload = verify_token(token)
    user_id = payload.get("sub")
    
    if user_id is None:
        raise JWTError("Token missing user ID")
    
    try:
        return UUID(user_id)
    except ValueError:
        raise JWTError("Invalid user ID format in token")


def get_university_id_from_token(token: str) -> Optional[int]:
    """
    Extract university ID from a JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        University ID from token, or None if not present
    """
    try:
        payload = verify_token(token)
        return payload.get("university_id")
    except JWTError:
        return None


def create_refresh_token(user_id: UUID) -> str:
    """
    Create a JWT refresh token with longer expiration.
    
    Args:
        user_id: UUID of the user
        
    Returns:
        Encoded JWT refresh token string
    """
    refresh_expire_days = int(os.getenv("JWT_REFRESH_TOKEN_EXPIRE_DAYS", "7"))
    expires_delta = timedelta(days=refresh_expire_days)
    
    to_encode = {
        "sub": str(user_id),
        "type": "refresh",
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + expires_delta
    }
    
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_refresh_token(token: str) -> UUID:
    """
    Verify a refresh token and return the user ID.
    
    Args:
        token: JWT refresh token string
        
    Returns:
        User UUID from token
        
    Raises:
        JWTError: If token is invalid or not a refresh token
    """
    payload = verify_token(token)
    
    if payload.get("type") != "refresh":
        raise JWTError("Invalid token type")
    
    user_id = payload.get("sub")
    if user_id is None:
        raise JWTError("Token missing user ID")
    
    try:
        return UUID(user_id)
    except ValueError:
        raise JWTError("Invalid user ID format in token")
