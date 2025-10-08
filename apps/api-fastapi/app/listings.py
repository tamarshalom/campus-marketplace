from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_active_user
from app.models import User, Listing, ListingStatus, ListingCategory


class ListingCreate(BaseModel):
    """Pydantic model for creating a new listing."""
    title: str
    description: str
    price_cents: int
    category: str
    condition: str
    images: List[str]


class ListingPublic(BaseModel):
    """Pydantic model for displaying a listing."""
    id: int
    seller_id: UUID
    university_id: int
    status: str
    created_at: datetime
    title: str
    description: str
    price_cents: int
    category: str
    condition: str
    images: List[str]

    class Config:
        from_attributes = True


class ListingUpdate(BaseModel):
    """Pydantic model for updating a listing."""
    title: Optional[str] = None
    description: Optional[str] = None
    price_cents: Optional[int] = None
    category: Optional[str] = None
    condition: Optional[str] = None
    images: Optional[List[str]] = None


# Create FastAPI router
router = APIRouter(prefix="/listings", tags=["listings"])


@router.post("/", response_model=ListingPublic, status_code=status.HTTP_201_CREATED)
async def create_listing(
    listing_data: ListingCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new listing.
    
    Args:
        listing_data: Listing creation data
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Created listing data
        
    Raises:
        HTTPException: 400 if user has no university or validation fails
    """
    if not current_user.university_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must be associated with a university to create listings"
        )
    
    # Convert price from cents to decimal
    price = Decimal(listing_data.price_cents) / 100
    
    # Validate category
    try:
        category = ListingCategory(listing_data.category)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid category. Must be one of: {[c.value for c in ListingCategory]}"
        )
    
    # Create new listing
    new_listing = Listing(
        user_id=current_user.id,
        university_id=current_user.university_id,
        title=listing_data.title,
        description=listing_data.description,
        price=price,
        category=category,
        condition=listing_data.condition,
        images=listing_data.images,
        status=ListingStatus.DRAFT
    )
    
    db.add(new_listing)
    await db.commit()
    await db.refresh(new_listing)
    
    return ListingPublic(
        id=new_listing.id,
        seller_id=new_listing.user_id,
        university_id=new_listing.university_id,
        status=new_listing.status.value,
        created_at=new_listing.created_at,
        title=new_listing.title,
        description=new_listing.description,
        price_cents=int(new_listing.price * 100),
        category=new_listing.category.value,
        condition=new_listing.condition,
        images=new_listing.images or []
    )


@router.get("/", response_model=List[ListingPublic])
async def get_listings(
    q: str | None = None,
    category: str | None = None,
    condition: str | None = None,
    min_price_cents: int | None = None,
    max_price_cents: int | None = None,
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get listings for the current user's university with advanced filtering and pagination.
    
    Args:
        q: Optional search query for full-text search
        category: Optional category filter
        condition: Optional condition filter
        min_price_cents: Optional minimum price filter (in cents)
        max_price_cents: Optional maximum price filter (in cents)
        limit: Maximum number of listings to return (default: 50)
        offset: Number of listings to skip (default: 0)
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        List of filtered listings with pagination
    """
    if not current_user.university_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User must be associated with a university to view listings"
        )
    
    # Validate category if provided
    if category:
        try:
            ListingCategory(category)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid category. Must be one of: {[c.value for c in ListingCategory]}"
            )
    
    # Validate price filters
    if min_price_cents is not None and min_price_cents < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="min_price_cents must be non-negative"
        )
    
    if max_price_cents is not None and max_price_cents < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="max_price_cents must be non-negative"
        )
    
    if min_price_cents is not None and max_price_cents is not None and min_price_cents > max_price_cents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="min_price_cents cannot be greater than max_price_cents"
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
    
    # Start with base query for user's university
    query = (
        select(Listing)
        .where(Listing.university_id == current_user.university_id)
        .where(Listing.status != ListingStatus.REMOVED)  # Exclude soft-deleted listings
    )
    
    # Dynamically add filters based on provided parameters
    if q:
        query = query.where(Listing.tsv.match(q, postgresql_regconfig='english'))
    
    if category:
        query = query.where(Listing.category == ListingCategory(category))
    
    if condition:
        query = query.where(Listing.condition == condition)
    
    if min_price_cents is not None:
        min_price = Decimal(min_price_cents) / 100
        query = query.where(Listing.price >= min_price)
    
    if max_price_cents is not None:
        max_price = Decimal(max_price_cents) / 100
        query = query.where(Listing.price <= max_price)
    
    # Apply pagination and ordering
    query = query.order_by(Listing.created_at.desc()).offset(offset).limit(limit)
    
    result = await db.execute(query)
    listings = result.scalars().all()
    
    return [
        ListingPublic(
            id=listing.id,
            seller_id=listing.user_id,
            university_id=listing.university_id,
            status=listing.status.value,
            created_at=listing.created_at,
            title=listing.title,
            description=listing.description,
            price_cents=int(listing.price * 100),
            category=listing.category.value,
            condition=listing.condition,
            images=listing.images or []
        )
        for listing in listings
    ]


@router.get("/{listing_id}", response_model=ListingPublic)
async def get_listing(
    listing_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific listing by ID.
    
    Args:
        listing_id: ID of the listing to retrieve
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Listing data
        
    Raises:
        HTTPException: 404 if listing not found
    """
    result = await db.execute(select(Listing).where(Listing.id == listing_id))
    listing = result.scalar_one_or_none()
    
    if not listing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listing not found"
        )
    
    return ListingPublic(
        id=listing.id,
        seller_id=listing.user_id,
        university_id=listing.university_id,
        status=listing.status.value,
        created_at=listing.created_at,
        title=listing.title,
        description=listing.description,
        price_cents=int(listing.price * 100),
        category=listing.category.value,
        condition=listing.condition,
        images=listing.images or []
    )


@router.patch("/{listing_id}", response_model=ListingPublic)
async def update_listing(
    listing_id: int,
    listing_data: ListingUpdate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update a listing (only by the seller).
    
    Args:
        listing_id: ID of the listing to update
        listing_data: Updated listing data
        current_user: Current authenticated user
        db: Database session
        
    Returns:
        Updated listing data
        
    Raises:
        HTTPException: 404 if listing not found, 403 if not the seller
    """
    result = await db.execute(select(Listing).where(Listing.id == listing_id))
    listing = result.scalar_one_or_none()
    
    if not listing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listing not found"
        )
    
    if listing.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own listings"
        )
    
    # Update fields if provided
    if listing_data.title is not None:
        listing.title = listing_data.title
    if listing_data.description is not None:
        listing.description = listing_data.description
    if listing_data.price_cents is not None:
        listing.price = Decimal(listing_data.price_cents) / 100
    if listing_data.category is not None:
        try:
            listing.category = ListingCategory(listing_data.category)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid category. Must be one of: {[c.value for c in ListingCategory]}"
            )
    if listing_data.condition is not None:
        listing.condition = listing_data.condition
    if listing_data.images is not None:
        listing.images = listing_data.images
    
    await db.commit()
    await db.refresh(listing)
    
    return ListingPublic(
        id=listing.id,
        seller_id=listing.user_id,
        university_id=listing.university_id,
        status=listing.status.value,
        created_at=listing.created_at,
        title=listing.title,
        description=listing.description,
        price_cents=int(listing.price * 100),
        category=listing.category.value,
        condition=listing.condition,
        images=listing.images or []
    )


@router.delete("/{listing_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_listing(
    listing_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Soft-delete a listing by setting its status to 'removed' (only by the seller).
    
    Args:
        listing_id: ID of the listing to delete
        current_user: Current authenticated user
        db: Database session
        
    Raises:
        HTTPException: 404 if listing not found, 403 if not the seller
    """
    result = await db.execute(select(Listing).where(Listing.id == listing_id))
    listing = result.scalar_one_or_none()
    
    if not listing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Listing not found"
        )
    
    if listing.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own listings"
        )
    
    # Soft delete by setting status to REMOVED
    listing.status = ListingStatus.REMOVED
    await db.commit()

