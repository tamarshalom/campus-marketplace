#!/usr/bin/env python3
"""
Document Ingestion Worker

This script scrapes university websites and processes the content
for AI-powered search and recommendations using embeddings.
"""

import asyncio
import logging
import os
from typing import List, Dict, Any

import httpx
from bs4 import BeautifulSoup
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker

from app.models import UniDoc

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

# OpenAI configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Source URLs to scrape (placeholder for now)
SOURCE_URLS = [
    {"url": "https://www.rutgers.edu/about", "doc_type": "about_page"},
    {"url": "https://www.rutgers.edu/academics", "doc_type": "academics_page"},
    {"url": "https://www.rutgers.edu/admissions", "doc_type": "admissions_page"},
    {"url": "https://www.rutgers.edu/student-life", "doc_type": "student_life_page"},
    {"url": "https://www.rutgers.edu/research", "doc_type": "research_page"},
]


async def ingest_documents() -> None:
    """
    Main function to ingest documents from source URLs.
    Fetches content, splits into chunks, generates embeddings, and stores in database.
    """
    logger.info("Starting document ingestion process...")
    
    # Check for OpenAI API key
    if not OPENAI_API_KEY:
        logger.error("OPENAI_API_KEY environment variable is required")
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
    
    # Initialize OpenAI embeddings
    try:
        embeddings = OpenAIEmbeddings(api_key=OPENAI_API_KEY)
        logger.info("OpenAI embeddings initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize OpenAI embeddings: {e}")
        return
    
    # Initialize text splitter
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n\n", "\n", " ", ""]
    )
    logger.info("Text splitter initialized")
    
    # Process each source URL
    async with async_session() as db_session:
        total_chunks = 0
        
        for source in SOURCE_URLS:
            url = source["url"]
            doc_type = source["doc_type"]
            
            logger.info(f"Processing URL: {url}")
            
            try:
                # Fetch HTML content
                async with httpx.AsyncClient(timeout=30.0) as client:
                    response = await client.get(url)
                    response.raise_for_status()
                    html_content = response.text
                
                logger.info(f"Successfully fetched content from {url}")
                
                # Parse HTML and extract main content
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Try to find main content area
                main_content = soup.find('main')
                if not main_content:
                    # Fallback to body if no main tag
                    main_content = soup.find('body')
                
                if not main_content:
                    logger.warning(f"No main content found for {url}")
                    continue
                
                # Extract text content
                text_content = main_content.get_text(separator=' ', strip=True)
                
                if not text_content or len(text_content.strip()) < 100:
                    logger.warning(f"Insufficient content found for {url}")
                    continue
                
                logger.info(f"Extracted {len(text_content)} characters from {url}")
                
                # Split text into chunks
                chunks = text_splitter.split_text(text_content)
                logger.info(f"Split content into {len(chunks)} chunks")
                
                # Process each chunk
                for i, chunk in enumerate(chunks):
                    if len(chunk.strip()) < 50:  # Skip very small chunks
                        continue
                    
                    try:
                        # Generate embedding for the chunk
                        embedding = await embeddings.aembed_query(chunk)
                        
                        # Create UniDoc object
                        uni_doc = UniDoc(
                            university_id=1,  # Hardcoded for now
                            title=f"{doc_type}_{i+1}",
                            content=chunk,
                            doc_type=doc_type,
                            file_url=url,
                            embedding=embedding,
                            meta_data={
                                "source_url": url,
                                "chunk_index": i,
                                "total_chunks": len(chunks)
                            }
                        )
                        
                        # Add to session
                        db_session.add(uni_doc)
                        total_chunks += 1
                        
                        logger.debug(f"Processed chunk {i+1}/{len(chunks)} from {url}")
                        
                    except Exception as e:
                        logger.error(f"Error processing chunk {i+1} from {url}: {e}")
                        continue
                
                logger.info(f"Successfully processed {len(chunks)} chunks from {url}")
                
            except httpx.HTTPError as e:
                logger.error(f"HTTP error fetching {url}: {e}")
                continue
            except Exception as e:
                logger.error(f"Error processing {url}: {e}")
                continue
        
        # Commit all changes to database
        try:
            await db_session.commit()
            logger.info(f"Successfully ingested {total_chunks} document chunks to database")
        except Exception as e:
            logger.error(f"Error committing to database: {e}")
            await db_session.rollback()
    
    # Close database connection
    await engine.dispose()
    logger.info("Document ingestion process completed")


async def main():
    """Main execution function."""
    try:
        await ingest_documents()
    except KeyboardInterrupt:
        logger.info("Document ingestion stopped by user")
    except Exception as e:
        logger.error(f"Document ingestion failed: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
