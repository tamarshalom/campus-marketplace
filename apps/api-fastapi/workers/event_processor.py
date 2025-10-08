#!/usr/bin/env python3
"""
Event Processor Worker

This standalone process continuously polls the Redis queue for user events
and processes them. It runs independently of the main FastAPI application.
"""

import asyncio
import json
import logging
import os
import time
from typing import Dict, Any

import redis
from sqlalchemy import select, update, insert
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.models import Listing, Memory

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Database configuration
DATABASE_URL = os.getenv(
    "DATABASE_URL", 
    "postgresql+asyncpg://postgres:postgres@localhost:5432/campus_market"
)

# Redis configuration
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))

# Queue name
QUEUE_NAME = "user_events_queue"


async def process_event(event_data: Dict[str, Any], db_session: AsyncSession) -> None:
    """
    Process a single user event.
    
    Args:
        event_data: Parsed event data from Redis queue
        db_session: Database session for queries
    """
    user_id = event_data.get("user_id")
    event_type = event_data.get("event_type")
    event_jsonb = event_data.get("event_jsonb", {})
    
    logger.info(f"Processing event for user: {user_id}")
    logger.info(f"Event type: {event_type}")
    logger.info(f"Event data: {event_jsonb}")
    
    # Handle listing_view events for personalization
    if event_type == "listing_view":
        await handle_listing_view_event(user_id, event_jsonb, db_session)


async def handle_listing_view_event(user_id: str, event_data: Dict[str, Any], db_session: AsyncSession) -> None:
    """
    Handle listing_view events to update user category preferences.
    
    Args:
        user_id: User ID who viewed the listing
        event_data: Event data containing listing_id
        db_session: Database session for queries
    """
    listing_id = event_data.get("listing_id")
    
    if not listing_id:
        logger.warning(f"No listing_id found in event data: {event_data}")
        return
    
    try:
        # Get the listing's category from the database
        result = await db_session.execute(
            select(Listing.category).where(Listing.id == int(listing_id))
        )
        category = result.scalar_one_or_none()
        
        if not category:
            logger.warning(f"Listing {listing_id} not found in database")
            return
        
        category_name = category.value
        logger.info(f"User {user_id} viewed listing {listing_id} in category: {category_name}")
        
        # Get or create user's top_categories memory
        await update_user_category_preferences(user_id, category_name, db_session)
        
    except Exception as e:
        logger.error(f"Error processing listing_view event: {e}")


async def update_user_category_preferences(user_id: str, category_name: str, db_session: AsyncSession) -> None:
    """
    Update user's category preferences in the memories table.
    
    Args:
        user_id: User ID
        category_name: Category that was viewed
        db_session: Database session for queries
    """
    try:
        # Check if user already has a top_categories memory
        result = await db_session.execute(
            select(Memory).where(
                Memory.user_id == user_id,
                Memory.memory_type == "preference",
                Memory.title == "top_categories"
            )
        )
        existing_memory = result.scalar_one_or_none()
        
        if existing_memory:
            # Update existing memory
            current_preferences = existing_memory.meta_data or {}
            current_preferences[category_name] = current_preferences.get(category_name, 0) + 1
            
            await db_session.execute(
                update(Memory)
                .where(Memory.id == existing_memory.id)
                .values(meta_data=current_preferences)
            )
            
            logger.info(f"Updated category preferences for user {user_id}: {current_preferences}")
        else:
            # Create new memory
            new_preferences = {category_name: 1}
            
            new_memory = Memory(
                user_id=user_id,
                title="top_categories",
                content="User's category viewing preferences",
                memory_type="preference",
                meta_data=new_preferences
            )
            
            db_session.add(new_memory)
            logger.info(f"Created new category preferences for user {user_id}: {new_preferences}")
        
        await db_session.commit()
        
    except Exception as e:
        logger.error(f"Error updating category preferences for user {user_id}: {e}")
        await db_session.rollback()


async def main():
    """Main worker loop."""
    logger.info("Starting Event Processor Worker...")
    
    # Set up Redis connection
    redis_client = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        db=REDIS_DB,
        decode_responses=True
    )
    
    # Test Redis connection
    try:
        redis_client.ping()
        logger.info("Connected to Redis successfully")
    except redis.ConnectionError:
        logger.error("Failed to connect to Redis")
        return
    
    # Set up database connection
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    # Test database connection
    try:
        async with engine.begin() as conn:
            await conn.execute("SELECT 1")
        logger.info("Connected to database successfully")
    except Exception as e:
        logger.error(f"Failed to connect to database: {e}")
        return
    
    logger.info("Event processor ready. Waiting for events...")
    
    # Main processing loop
    while True:
        try:
            # Wait for an event from the queue (blocks until one is available)
            result = redis_client.blpop(QUEUE_NAME, timeout=10)
            
            if result is None:
                # Timeout reached, continue to next iteration
                continue
            
            queue_name, event_json = result
            
            # Deserialize the JSON string
            try:
                event_data = json.loads(event_json)
                logger.info(f"Received event from queue: {queue_name}")
                
                # Process the event with database session
                async with async_session() as db_session:
                    await process_event(event_data, db_session)
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse event JSON: {e}")
                logger.error(f"Raw event data: {event_json}")
            except Exception as e:
                logger.error(f"Error processing event: {e}")
                logger.error(f"Event data: {event_json}")
        
        except redis.RedisError as e:
            logger.error(f"Redis error: {e}")
            time.sleep(5)  # Wait before retrying
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            time.sleep(1)  # Brief pause before continuing
        
        # Prevent aggressive looping in case of errors
        time.sleep(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Event processor stopped by user")
    except Exception as e:
        logger.error(f"Event processor crashed: {e}")
        raise
