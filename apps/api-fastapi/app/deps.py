"""
FastAPI dependencies for Campus Market API.

This module provides dependency functions for authentication, database sessions,
and other common functionality used across API endpoints.
"""

from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_user_id_from_token
from app.database import get_db
from app.models import User

# Security scheme for Bearer token authentication
security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    """
    FastAPI dependency to get the current authenticated user.
    
    This function:
    1. Extracts the Bearer token from request headers
    2. Decodes and validates the JWT token
    3. Fetches the user from the database
    4. Returns the User object
    
    Args:
        credentials: HTTP Bearer token credentials from request headers
        db: Database session dependency
        
    Returns:
        User object for the authenticated user
        
    Raises:
        HTTPException: 401 if token is invalid or user not found
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    try:
        # Extract user ID from JWT token
        user_id = get_user_id_from_token(credentials.credentials)
    except JWTError:
        raise credentials_exception
    
    # Fetch user from database
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    
    if user is None:
        raise credentials_exception
    
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    FastAPI dependency to get the current active user.
    
    This extends get_current_user to ensure the user account is active.
    
    Args:
        current_user: Current user from get_current_user dependency
        
    Returns:
        Active User object
        
    Raises:
        HTTPException: 400 if user account is inactive
    """
    if current_user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inactive user account"
        )
    return current_user


async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False))
) -> Optional[User]:
    """
    FastAPI dependency to optionally get the current user.
    
    This is useful for endpoints that work for both authenticated and
    unauthenticated users.
    
    Args:
        credentials: Optional HTTP Bearer token credentials
        
    Returns:
        User object if authenticated, None otherwise
    """
    if credentials is None:
        return None
    
    try:
        return await get_current_user(credentials)
    except HTTPException:
        return None


def require_role(required_role: str):
    """
    Factory function to create a dependency that requires a specific user role.
    
    Args:
        required_role: The role required to access the endpoint
        
    Returns:
        FastAPI dependency function
    """
    async def role_checker(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required role: {required_role}"
            )
        return current_user
    
    return role_checker


def require_roles(required_roles: list[str]):
    """
    Factory function to create a dependency that requires one of several user roles.
    
    Args:
        required_roles: List of roles that can access the endpoint
        
    Returns:
        FastAPI dependency function
    """
    async def roles_checker(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.role not in required_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Required roles: {', '.join(required_roles)}"
            )
        return current_user
    
    return roles_checker


# Role-based dependencies for common use cases
require_admin = require_role("admin")
require_faculty = require_role("faculty")
require_staff = require_role("staff")
require_student = require_role("student")

# Multi-role dependencies
require_faculty_or_admin = require_roles(["faculty", "admin"])
require_staff_or_admin = require_roles(["staff", "admin"])
require_any_authenticated = require_roles(["student", "faculty", "staff", "admin"])
