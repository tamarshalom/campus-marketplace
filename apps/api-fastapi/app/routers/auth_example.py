"""
Example authentication router to demonstrate JWT authentication usage.

This router shows how to use the authentication dependencies in your API endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from uuid import UUID

from app.deps import get_current_user, get_current_active_user, require_admin
from app.models import User

router = APIRouter()


class TokenResponse(BaseModel):
    """Response model for authentication endpoints."""
    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    """Request model for login endpoint."""
    email: str
    password: str


# Example endpoints demonstrating different authentication levels

@router.get("/me")
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """
    Get current user information.
    
    This endpoint requires a valid JWT token.
    """
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "role": current_user.role.value,
        "status": current_user.status.value,
        "university_id": current_user.university_id,
        "is_verified": current_user.is_verified
    }


@router.get("/me/active")
async def get_current_active_user_info(current_user: User = Depends(get_current_active_user)):
    """
    Get current active user information.
    
    This endpoint requires a valid JWT token AND an active user account.
    """
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "role": current_user.role.value,
        "university_id": current_user.university_id,
        "is_verified": current_user.is_verified,
        "last_login": current_user.last_login
    }


@router.get("/admin-only")
async def admin_only_endpoint(current_user: User = Depends(require_admin)):
    """
    Admin-only endpoint.
    
    This endpoint requires a valid JWT token AND admin role.
    """
    return {
        "message": "This is an admin-only endpoint",
        "admin_user": current_user.email
    }


@router.get("/public")
async def public_endpoint():
    """
    Public endpoint that doesn't require authentication.
    """
    return {"message": "This is a public endpoint, no authentication required"}


# Note: In a real application, you would implement login/register endpoints here
# that would use the hash_password and create_access_token functions from app.auth
