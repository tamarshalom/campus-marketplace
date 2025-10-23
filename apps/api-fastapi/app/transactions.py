"""
Transaction management for Campus Market.

This module provides endpoints for handling marketplace transactions including:
- Creating transactions
- Processing payments
- Managing transaction status
- Handling refunds
- Transaction history
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from typing import List, Optional
from decimal import Decimal
from datetime import datetime
import uuid
from pydantic import BaseModel
from uuid import UUID

from app.database import get_db
from app.deps import get_current_active_user
from app.models import User, Transaction, Listing
from app.integrations.stripe import StripeIntegration, stripe_integration

router = APIRouter(prefix="/transactions", tags=["transactions"])


class TransactionCreate:
    """Pydantic model for creating a transaction."""
    listing_id: str
    amount_cents: int
    seller_connect_id: str


class PaymentIntentCreate(BaseModel):
    """Pydantic model for creating a payment intent."""
    listing_id: UUID


class TransactionPublic:
    """Pydantic model for displaying transaction details."""
    id: str
    listing_id: str
    buyer_id: str
    seller_id: str
    amount_cents: int
    status: str
    payment_intent_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


@router.post("/", response_model=TransactionPublic)
async def create_transaction(
    transaction_data: TransactionCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new transaction for a listing purchase.
    
    Args:
        transaction_data: Transaction creation data
        current_user: Authenticated user (buyer)
        db: Database session
        
    Returns:
        Created transaction details
        
    Raises:
        HTTPException: 404 if listing not found, 400 if invalid data
    """
    # Verify listing exists and get seller info
    listing_result = await db.execute(
        select(Listing).where(Listing.id == transaction_data.listing_id)
    )
    listing = listing_result.scalar_one_or_none()
    
    if not listing:
        raise HTTPException(
            status_code=404,
            detail="Listing not found"
        )
    
    # Check if user is trying to buy their own listing
    if listing.seller_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="Cannot purchase your own listing"
        )
    
    # Create payment intent with Stripe
    try:
        client_secret = await stripe_integration.create_payment_intent(
            listing_id=transaction_data.listing_id,
            buyer_id=str(current_user.id),
            amount_cents=transaction_data.amount_cents,
            seller_connect_id=transaction_data.seller_connect_id
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create payment intent: {str(e)}"
        )
    
    # Create transaction record
    transaction = Transaction(
        id=str(uuid.uuid4()),
        listing_id=transaction_data.listing_id,
        buyer_id=current_user.id,
        seller_id=listing.seller_id,
        amount_cents=transaction_data.amount_cents,
        status="pending",
        payment_intent_id=None,  # Will be updated when payment is confirmed
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(transaction)
    await db.commit()
    await db.refresh(transaction)
    
    return TransactionPublic(
        id=transaction.id,
        listing_id=transaction.listing_id,
        buyer_id=str(transaction.buyer_id),
        seller_id=str(transaction.seller_id),
        amount_cents=transaction.amount_cents,
        status=transaction.status,
        payment_intent_id=transaction.payment_intent_id,
        created_at=transaction.created_at,
        updated_at=transaction.updated_at
    )


@router.get("/", response_model=List[TransactionPublic])
async def get_user_transactions(
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get transactions for the current user (both as buyer and seller).
    
    Args:
        limit: Maximum number of transactions to return
        offset: Number of transactions to skip
        current_user: Authenticated user
        db: Database session
        
    Returns:
        List of user's transactions
    """
    # Get transactions where user is buyer or seller
    result = await db.execute(
        select(Transaction)
        .where(
            (Transaction.buyer_id == current_user.id) |
            (Transaction.seller_id == current_user.id)
        )
        .order_by(Transaction.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    
    transactions = result.scalars().all()
    
    return [
        TransactionPublic(
            id=transaction.id,
            listing_id=transaction.listing_id,
            buyer_id=str(transaction.buyer_id),
            seller_id=str(transaction.seller_id),
            amount_cents=transaction.amount_cents,
            status=transaction.status,
            payment_intent_id=transaction.payment_intent_id,
            created_at=transaction.created_at,
            updated_at=transaction.updated_at
        )
        for transaction in transactions
    ]


@router.get("/{transaction_id}", response_model=TransactionPublic)
async def get_transaction(
    transaction_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific transaction by ID.
    
    Args:
        transaction_id: Transaction ID
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Transaction details
        
    Raises:
        HTTPException: 404 if transaction not found or user not authorized
    """
    result = await db.execute(
        select(Transaction).where(Transaction.id == transaction_id)
    )
    transaction = result.scalar_one_or_none()
    
    if not transaction:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found"
        )
    
    # Check if user is authorized to view this transaction
    if (transaction.buyer_id != current_user.id and 
        transaction.seller_id != current_user.id):
        raise HTTPException(
            status_code=403,
            detail="Not authorized to view this transaction"
        )
    
    return TransactionPublic(
        id=transaction.id,
        listing_id=transaction.listing_id,
        buyer_id=str(transaction.buyer_id),
        seller_id=str(transaction.seller_id),
        amount_cents=transaction.amount_cents,
        status=transaction.status,
        payment_intent_id=transaction.payment_intent_id,
        created_at=transaction.created_at,
        updated_at=transaction.updated_at
    )


@router.patch("/{transaction_id}/confirm")
async def confirm_transaction(
    transaction_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Confirm a transaction (mark as completed).
    
    Args:
        transaction_id: Transaction ID
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Success message
        
    Raises:
        HTTPException: 404 if transaction not found, 403 if not authorized
    """
    result = await db.execute(
        select(Transaction).where(Transaction.id == transaction_id)
    )
    transaction = result.scalar_one_or_none()
    
    if not transaction:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found"
        )
    
    # Only seller can confirm transaction
    if transaction.seller_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Only the seller can confirm this transaction"
        )
    
    # Update transaction status
    await db.execute(
        update(Transaction)
        .where(Transaction.id == transaction_id)
        .values(status="completed", updated_at=datetime.utcnow())
    )
    
    await db.commit()
    
    return {"message": "Transaction confirmed successfully"}


@router.patch("/{transaction_id}/cancel")
async def cancel_transaction(
    transaction_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Cancel a transaction.
    
    Args:
        transaction_id: Transaction ID
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Success message
        
    Raises:
        HTTPException: 404 if transaction not found, 403 if not authorized
    """
    result = await db.execute(
        select(Transaction).where(Transaction.id == transaction_id)
    )
    transaction = result.scalar_one_or_none()
    
    if not transaction:
        raise HTTPException(
            status_code=404,
            detail="Transaction not found"
        )
    
    # Check if user is authorized to cancel
    if (transaction.buyer_id != current_user.id and 
        transaction.seller_id != current_user.id):
        raise HTTPException(
            status_code=403,
            detail="Not authorized to cancel this transaction"
        )
    
    # Update transaction status
    await db.execute(
        update(Transaction)
        .where(Transaction.id == transaction_id)
        .values(status="cancelled", updated_at=datetime.utcnow())
    )
    
    await db.commit()
    
    return {"message": "Transaction cancelled successfully"}


@router.post("/payout/onboard")
async def onboard_seller(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a Stripe Connect onboarding link for the current user to become a seller.
    
    Args:
        current_user: Authenticated user
        db: Database session
        
    Returns:
        Onboarding URL for Stripe Connect
        
    Raises:
        HTTPException: 500 if onboarding link creation fails
    """
    try:
        onboarding_url = await stripe_integration.create_connect_onboarding_link(
            user_id=str(current_user.id)
        )
        
        return {
            "onboarding_url": onboarding_url,
            "message": "Onboarding link created successfully"
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create onboarding link: {str(e)}"
        )


@router.post("/intent")
async def create_payment_intent(
    intent_data: PaymentIntentCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a payment intent for a listing purchase.
    
    Args:
        intent_data: Payment intent creation data
        current_user: Authenticated user (buyer)
        db: Database session
        
    Returns:
        Client secret for payment confirmation
        
    Raises:
        HTTPException: 404 if listing not found, 400 if invalid data
    """
    # Fetch the listing to get price and seller info
    listing_result = await db.execute(
        select(Listing).where(Listing.id == intent_data.listing_id)
    )
    listing = listing_result.scalar_one_or_none()
    
    if not listing:
        raise HTTPException(
            status_code=404,
            detail="Listing not found"
        )
    
    # Check if user is trying to buy their own listing
    if listing.seller_id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="Cannot purchase your own listing"
        )
    
    # Fetch the seller's user record to get Stripe Connect ID
    seller_result = await db.execute(
        select(User).where(User.id == listing.seller_id)
    )
    seller = seller_result.scalar_one_or_none()
    
    if not seller:
        raise HTTPException(
            status_code=404,
            detail="Seller not found"
        )
    
    # Check if seller has Stripe Connect ID (assuming it's stored in a field)
    # Note: You'll need to add this field to your User model
    if not hasattr(seller, 'stripe_connect_id') or not seller.stripe_connect_id:
        raise HTTPException(
            status_code=400,
            detail="Seller has not completed Stripe Connect onboarding"
        )
    
    # Create transaction record
    transaction = Transaction(
        id=str(uuid.uuid4()),
        listing_id=str(intent_data.listing_id),
        buyer_id=current_user.id,
        seller_id=listing.seller_id,
        amount_cents=listing.price_cents,
        status="pending",
        payment_intent_id=None,  # Will be updated when payment is confirmed
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    
    db.add(transaction)
    await db.commit()
    await db.refresh(transaction)
    
    # Create payment intent with Stripe
    try:
        client_secret = await stripe_integration.create_payment_intent(
            listing_id=str(intent_data.listing_id),
            buyer_id=str(current_user.id),
            amount_cents=listing.price_cents,
            seller_connect_id=seller.stripe_connect_id
        )
    except Exception as e:
        # If Stripe fails, update transaction status
        await db.execute(
            update(Transaction)
            .where(Transaction.id == transaction.id)
            .values(status="failed", updated_at=datetime.utcnow())
        )
        await db.commit()
        
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create payment intent: {str(e)}"
        )
    
    return {
        "client_secret": client_secret,
        "transaction_id": transaction.id,
        "amount_cents": listing.price_cents,
        "message": "Payment intent created successfully"
    }
