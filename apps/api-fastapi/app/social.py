"""
Social features module for Campus Market API.

This module provides social functionality including user interactions,
follows, reviews, and social features for the marketplace.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import Follow, User

# Create FastAPI router
router = APIRouter(prefix="/social", tags=["social"])


@router.post("/follow/{user_id}")
async def follow_user(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Follow a user.
    
    Args:
        user_id: ID of the user to follow
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Success message
        
    Raises:
        HTTPException: 400 if trying to follow self or already following
        HTTPException: 404 if user to follow doesn't exist
    """
    # Prevent users from following themselves
    if current_user.id == user_id:
        raise HTTPException(
            status_code=400,
            detail="You cannot follow yourself"
        )
    
    # Check if the user to follow exists
    from sqlalchemy import select
    result = await db.execute(select(User).where(User.id == user_id))
    user_to_follow = result.scalar_one_or_none()
    
    if not user_to_follow:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )
    
    # Check if already following
    existing_follow = await db.execute(
        select(Follow).where(
            Follow.follower_id == current_user.id,
            Follow.following_id == user_id
        )
    )
    
    if existing_follow.scalar_one_or_none():
        raise HTTPException(
            status_code=400,
            detail="You are already following this user"
        )
    
    # Create new follow relationship
    new_follow = Follow(
        follower_id=current_user.id,
        following_id=user_id
    )
    
    db.add(new_follow)
    await db.commit()
    
    return {
        "message": f"Successfully followed user {user_to_follow.email}",
        "followed_user_id": str(user_id)
    }


@router.delete("/unfollow/{user_id}")
async def unfollow_user(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Unfollow a user.
    
    Args:
        user_id: ID of the user to unfollow
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Success message
        
    Raises:
        HTTPException: 404 if not following the user
    """
    # Find the follow relationship
    from sqlalchemy import select, delete
    result = await db.execute(
        select(Follow).where(
            Follow.follower_id == current_user.id,
            Follow.following_id == user_id
        )
    )
    
    follow_relationship = result.scalar_one_or_none()
    
    if not follow_relationship:
        raise HTTPException(
            status_code=404,
            detail="You are not following this user"
        )
    
    # Delete the follow relationship
    await db.execute(
        delete(Follow).where(
            Follow.follower_id == current_user.id,
            Follow.following_id == user_id
        )
    )
    
    await db.commit()
    
    return {
        "message": f"Successfully unfollowed user",
        "unfollowed_user_id": str(user_id)
    }


@router.get("/followers/{user_id}")
async def get_followers(
    user_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Get followers of a user.
    
    Args:
        user_id: ID of the user whose followers to retrieve
        db: Database session
        
    Returns:
        List of followers with total count
        
    Raises:
        HTTPException: 404 if user not found
    """
    from sqlalchemy import select
    
    # Check if the user exists
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )
    
    # Get followers with user details
    followers_result = await db.execute(
        select(User, Follow.created_at).join(
            Follow, User.id == Follow.follower_id
        ).where(
            Follow.following_id == user_id
        ).order_by(Follow.created_at.desc())
    )
    
    followers_data = followers_result.all()
    
    # Format followers data
    followers = []
    for user_data, follow_date in followers_data:
        followers.append({
            "user_id": str(user_data.id),
            "email": user_data.email,
            "role": user_data.role.value,
            "status": user_data.status.value,
            "followed_since": follow_date.isoformat() if follow_date else None
        })
    
    return {
        "user_id": str(user_id),
        "user_email": user.email,
        "followers": followers,
        "total_count": len(followers)
    }


@router.get("/following/{user_id}")
async def get_following(
    user_id: UUID,
    db: AsyncSession = Depends(get_db)
):
    """
    Get users that a user is following.
    
    Args:
        user_id: ID of the user whose following list to retrieve
        db: Database session
        
    Returns:
        List of users being followed with total count
        
    Raises:
        HTTPException: 404 if user not found
    """
    from sqlalchemy import select
    
    # Check if the user exists
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )
    
    # Get users being followed with follow details
    following_result = await db.execute(
        select(User, Follow.created_at).join(
            Follow, User.id == Follow.following_id
        ).where(
            Follow.follower_id == user_id
        ).order_by(Follow.created_at.desc())
    )
    
    following_data = following_result.all()
    
    # Format following data
    following = []
    for user_data, follow_date in following_data:
        following.append({
            "user_id": str(user_data.id),
            "email": user_data.email,
            "role": user_data.role.value,
            "status": user_data.status.value,
            "followed_since": follow_date.isoformat() if follow_date else None
        })
    
    return {
        "user_id": str(user_id),
        "user_email": user.email,
        "following": following,
        "total_count": len(following)
    }
