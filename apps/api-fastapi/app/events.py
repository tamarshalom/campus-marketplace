"""
Event handling module for Campus Market API.

This module provides event-driven functionality for tracking user actions,
system events, and audit logging across the application.
"""

import json
from typing import Dict, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
import redis

from app.deps import get_current_active_user
from app.models import User


class UserEventCreate(BaseModel):
    """Pydantic model for creating user events."""
    event_type: str
    event_jsonb: Dict[str, Any]


# Create FastAPI router
router = APIRouter(prefix="/events", tags=["events"])

# Redis connection
redis_client = redis.Redis(host='localhost', port=6379, decode_responses=True)


@router.post("/", status_code=status.HTTP_202_ACCEPTED)
async def create_user_event(
    event_data: UserEventCreate,
    current_user: User = Depends(get_current_active_user)
):
    """
    Create a new user event and queue it for processing.
    
    Args:
        event_data: Event data to be tracked
        current_user: Current authenticated user
        
    Returns:
        202 ACCEPTED status indicating event was queued
    """
    try:
        # Combine event data with user_id
        event_payload = {
            "user_id": str(current_user.id),
            "event_type": event_data.event_type,
            "event_jsonb": event_data.event_jsonb
        }
        
        # Serialize to JSON string
        event_json = json.dumps(event_payload)
        
        # Push to Redis queue
        redis_client.lpush("user_events_queue", event_json)
        
        return {"message": "Event queued successfully", "status": "accepted"}
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to queue event: {str(e)}"
        )
