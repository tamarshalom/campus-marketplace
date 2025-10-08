"""
Example router to demonstrate the structure for API routes.

This file shows how to create routers that will be included in the main app.
"""

from fastapi import APIRouter

# Create a router instance
router = APIRouter()

@router.get("/")
async def get_example():
    """Example endpoint to demonstrate router structure."""
    return {"message": "This is an example router endpoint"}

@router.get("/items/{item_id}")
async def get_item(item_id: int):
    """Example endpoint with path parameter."""
    return {"item_id": item_id, "message": "Item retrieved successfully"}

# You can add more endpoints here
# @router.post("/")
# @router.put("/{item_id}")
# @router.delete("/{item_id}")
