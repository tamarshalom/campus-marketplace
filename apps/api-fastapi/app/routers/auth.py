"""
Authentication router for Campus Market API.

This module provides core authentication endpoints including user registration
and login functionality with JWT token generation.
"""

from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import hash_password, verify_password, create_access_token
from app.database import get_db
from app.deps import get_current_user
from app.models import User, University, UserRole, UserStatus

router = APIRouter()


# Request/Response Models
class UserRegister(BaseModel):
    """Request model for user registration."""
    email: EmailStr
    password: str
    first_name: str
    last_name: str


class UserRegisterResponse(BaseModel):
    """Response model for user registration."""
    message: str
    user_id: str
    university_id: Optional[int] = None
    access_token: str
    token_type: str = "bearer"


class TokenResponse(BaseModel):
    """Response model for authentication tokens."""
    access_token: str
    token_type: str = "bearer"


class LoginResponse(BaseModel):
    """Response model for login."""
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str
    role: str
    university_id: Optional[int] = None


@router.post("/register", response_model=UserRegisterResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_data: UserRegister,
    db: AsyncSession = Depends(get_db)
):
    """
    Register a new user.
    
    This endpoint:
    1. Checks if email is already in use
    2. Hashes the password
    3. Determines university based on email domain
    4. Creates the user record
    5. Returns access token
    
    Args:
        user_data: User registration data
        db: Database session
        
    Returns:
        User registration response with access token
        
    Raises:
        HTTPException: 400 if email already exists or validation fails
    """
    # Check if email is already in use
    result = await db.execute(select(User).where(User.email == user_data.email))
    existing_user = result.scalar_one_or_none()
    
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email address is already registered"
        )
    
    # Extract domain from email
    email_domain = user_data.email.split('@')[1].lower()
    
    # Find university by domain
    university_result = await db.execute(
        select(University).where(University.domain == email_domain)
    )
    university = university_result.scalar_one_or_none()
    
    university_id = university.id if university else None
    
    # Hash the password
    hashed_password = hash_password(user_data.password)
    
    # Create new user
    new_user = User(
        email=user_data.email,
        password_hash=hashed_password,
        role=UserRole.STUDENT,  # Default role for new users
        status=UserStatus.ACTIVE,
        university_id=university_id,
        is_verified=False  # Email verification can be implemented later
    )
    
    # Add user to database
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    
    # Create access token
    access_token = create_access_token(
        user_id=new_user.id,
        university_id=university_id
    )
    
    return UserRegisterResponse(
        message="User registered successfully",
        user_id=str(new_user.id),
        university_id=university_id,
        access_token=access_token
    )


@router.post("/login", response_model=LoginResponse)
async def login_user(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db)
):
    """
    Authenticate user and return access token.
    
    This endpoint:
    1. Finds user by email
    2. Verifies password
    3. Returns access token if successful
    
    Args:
        form_data: OAuth2 password form data (username=email, password=password)
        db: Database session
        
    Returns:
        Login response with access token and user info
        
    Raises:
        HTTPException: 401 if credentials are invalid
    """
    # Find user by email (OAuth2PasswordRequestForm uses 'username' field for email)
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()
    
    # Check if user exists and password is correct
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Check if user account is active
    if user.status != UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is not active",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create access token
    access_token = create_access_token(
        user_id=user.id,
        university_id=user.university_id
    )
    
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user_id=str(user.id),
        email=user.email,
        role=user.role.value,
        university_id=user.university_id
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Refresh access token for authenticated user.
    
    Args:
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        New access token
    """
    # Create new access token
    access_token = create_access_token(
        user_id=current_user.id,
        university_id=current_user.university_id
    )
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer"
    )


@router.get("/me")
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """
    Get current user information.
    
    Args:
        current_user: Current authenticated user
        
    Returns:
        Current user information
    """
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "role": current_user.role.value,
        "status": current_user.status.value,
        "university_id": current_user.university_id,
        "is_verified": current_user.is_verified,
        "created_at": current_user.created_at,
        "last_login": current_user.last_login
    }
