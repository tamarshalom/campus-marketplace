"""
Personalized feed module for Campus Market API.

This module provides personalized listing feeds based on user preferences
and viewing history stored in the memories table.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_active_user
from app.models import User, Memory, Listing, ListingStatus, ListingCategory


class ListingPublic:
    """Pydantic model for displaying a listing."""
    def __init__(self, listing: Listing):
        self.id = listing.id
        self.seller_id = listing.user_id
        self.university_id = listing.university_id
        self.status = listing.status.value
        self.created_at = listing.created_at
        self.title = listing.title
        self.description = listing.description
        self.price_cents = int(listing.price * 100)
        self.category = listing.category.value
        self.condition = listing.condition
        self.images = listing.images or []


# Create FastAPI router
router = APIRouter(prefix="/feed", tags=["feed"])


@router.get("/", response_model=List[dict])
async def get_personalized_feed(
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get personalized feed of listings based on user preferences.
    
    Args:
        limit: Maximum number of listings to return (default: 50)
        offset: Number of listings to skip (default: 0)
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        List of personalized listings
    """
    if not current_user.university_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must be associated with a university to view feed"
        )
    
    # Validate pagination parameters
    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="limit must be between 1 and 100"
        )
    
    if offset < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="offset must be non-negative"
        )
    
    try:
        # Fetch user's top_categories memory
        result = await db.execute(
            select(Memory).where(
                Memory.user_id == current_user.id,
                Memory.memory_type == "preference",
                Memory.title == "top_categories"
            )
        )
        user_memory = result.scalar_one_or_none()
        
        if not user_memory or not user_memory.meta_data:
            # User has no preferences, return most recent listings
            return await get_fallback_feed(current_user.university_id, limit, offset, db)
        
        # User has preferences, create personalized feed
        return await get_personalized_feed_from_preferences(
            current_user.university_id, 
            user_memory.meta_data, 
            limit, 
            offset, 
            db
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error generating feed: {str(e)}"
        )


async def get_fallback_feed(university_id: int, limit: int, offset: int, db: AsyncSession) -> List[dict]:
    """
    Get fallback feed with most recent listings when user has no preferences.
    
    Args:
        university_id: University ID to filter by
        limit: Maximum number of listings
        offset: Number of listings to skip
        db: Database session
        
    Returns:
        List of recent listings
    """
    query = (
        select(Listing)
        .where(Listing.university_id == university_id)
        .where(Listing.status != ListingStatus.REMOVED)
        .order_by(desc(Listing.created_at))
        .offset(offset)
        .limit(limit)
    )
    
    result = await db.execute(query)
    listings = result.scalars().all()
    
    return [ListingPublic(listing).__dict__ for listing in listings]


async def get_personalized_feed_from_preferences(
    university_id: int, 
    preferences: dict, 
    limit: int, 
    offset: int, 
    db: AsyncSession
) -> List[dict]:
    """
    Get personalized feed based on user's category preferences.
    
    Args:
        university_id: University ID to filter by
        preferences: User's category preferences dictionary
        limit: Maximum number of listings
        offset: Number of listings to skip
        db: Database session
        
    Returns:
        List of personalized listings
    """
    # Sort categories by view count in descending order
    sorted_categories = sorted(
        preferences.items(), 
        key=lambda x: x[1], 
        reverse=True
    )
    
    # Extract category names
    preferred_categories = [category for category, _ in sorted_categories]
    
    # Convert to ListingCategory enums
    try:
        category_enums = [ListingCategory(cat) for cat in preferred_categories]
    except ValueError as e:
        # If invalid categories, fall back to recent listings
        return await get_fallback_feed(university_id, limit, offset, db)
    
    # Build query for preferred categories
    query = (
        select(Listing)
        .where(Listing.university_id == university_id)
        .where(Listing.status != ListingStatus.REMOVED)
        .where(Listing.category.in_(category_enums))
        .order_by(desc(Listing.created_at))
        .offset(offset)
        .limit(limit)
    )
    
    result = await db.execute(query)
    listings = result.scalars().all()
    
    return [ListingPublic(listing).__dict__ for listing in listings]
