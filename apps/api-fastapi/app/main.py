"""
Campus Market FastAPI Application

Main application entry point with API routes and configuration.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

# Import routers
from app.routers import auth, media
from app import listings, events, feed, social, transactions, librarian

app = FastAPI(
    title="Campus Market API",
    description="A marketplace platform for university students to buy and sell items",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# Configure CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3001"],  # Add your frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Health check endpoint
@app.get("/api/health")
async def health_check():
    """Health check endpoint to verify API is running."""
    return JSONResponse(content={"status": "ok"})

# Include API routers with /api prefix
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(media.router, prefix="/api", tags=["Media"])
app.include_router(listings.router, prefix="/api/listings", tags=["Listings"])
app.include_router(events.router, prefix="/api/events", tags=["Events"])
app.include_router(feed.router, prefix="/api/feed", tags=["Feed"])
app.include_router(social.router, prefix="/api", tags=["Social"])
app.include_router(transactions.router, prefix="/api", tags=["Transactions"])
app.include_router(librarian.router, prefix="/api", tags=["Librarian"])
# app.include_router(users.router, prefix="/api/users", tags=["Users"])
# app.include_router(universities.router, prefix="/api/universities", tags=["Universities"])
# app.include_router(reviews.router, prefix="/api/reviews", tags=["Reviews"])
# app.include_router(reports.router, prefix="/api/reports", tags=["Reports"])

# Root endpoint
@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Campus Market API",
        "version": "1.0.0",
        "docs": "/api/docs",
        "health": "/api/health"
    }

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler for unhandled errors."""
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "status": "error"}
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
