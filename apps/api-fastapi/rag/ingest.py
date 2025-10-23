"""
RAG (Retrieval-Augmented Generation) document ingestion script.

This script handles the ingestion of university documents for the RAG system:
- Fetches web pages using httpx
- Parses HTML content using BeautifulSoup
- Splits text into chunks using RecursiveCharacterTextSplitter
- Generates embeddings using OpenAIEmbeddings
- Stores documents and embeddings in the database
"""

import asyncio
import httpx
from bs4 import BeautifulSoup
from langchain_openai import OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import create_async_engine
from sqlalchemy.orm import sessionmaker
import os
from typing import List, Dict, Any
import logging

# Import your models and database configuration
from app.models import UniDoc
from app.database import get_db

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DocumentIngester:
    """Document ingestion class for RAG system."""
    
    def __init__(self):
        """Initialize the document ingester."""
        self.embeddings = OpenAIEmbeddings()
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
            separators=["\n\n", "\n", " ", ""]
        )
        self.http_client = httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True
        )
    
    async def fetch_webpage(self, url: str) -> str:
        """
        Fetch and parse a webpage.
        
        Args:
            url: URL to fetch
            
        Returns:
            Cleaned text content from the webpage
            
        Raises:
            httpx.HTTPError: If the request fails
        """
        try:
            response = await self.http_client.get(url)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text content
            text = soup.get_text()
            
            # Clean up whitespace
            lines = (line.strip() for line in text.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text = ' '.join(chunk for chunk in chunks if chunk)
            
            return text
            
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch {url}: {e}")
            raise e
    
    async def process_document(
        self, 
        url: str, 
        doc_type: str, 
        university_id: str,
        db_session: AsyncSession
    ) -> None:
        """
        Process a single document: fetch, chunk, embed, and store.
        
        Args:
            url: Document URL
            doc_type: Type of document (e.g., 'about_page', 'academic_calendar')
            university_id: University ID
            db_session: Database session
        """
        try:
            logger.info(f"Processing document: {url}")
            
            # Fetch webpage content
            text_content = await self.fetch_webpage(url)
            
            if not text_content.strip():
                logger.warning(f"No content found for {url}")
                return
            
            # Split text into chunks
            chunks = self.text_splitter.split_text(text_content)
            
            logger.info(f"Created {len(chunks)} chunks for {url}")
            
            # Process each chunk
            for i, chunk in enumerate(chunks):
                if not chunk.strip():
                    continue
                
                try:
                    # Generate embedding
                    embedding = await self.embeddings.aembed_query(chunk)
                    
                    # Create UniDoc record
                    uni_doc = UniDoc(
                        university_id=university_id,
                        doc_type=doc_type,
                        chunk=chunk,
                        embedding=embedding,
                        source_url=url,
                        chunk_index=i
                    )
                    
                    db_session.add(uni_doc)
                    
                except Exception as e:
                    logger.error(f"Error processing chunk {i} from {url}: {e}")
                    continue
            
            # Commit all chunks for this document
            await db_session.commit()
            logger.info(f"Successfully processed {url}")
            
        except Exception as e:
            logger.error(f"Error processing document {url}: {e}")
            await db_session.rollback()
            raise e
    
    async def ingest_documents(
        self, 
        source_urls: List[Dict[str, str]], 
        university_id: str,
        db_session: AsyncSession
    ) -> None:
        """
        Ingest multiple documents.
        
        Args:
            source_urls: List of dictionaries with 'url' and 'doc_type' keys
            university_id: University ID
            db_session: Database session
        """
        logger.info(f"Starting ingestion of {len(source_urls)} documents")
        
        for source in source_urls:
            url = source['url']
            doc_type = source['doc_type']
            
            try:
                await self.process_document(url, doc_type, university_id, db_session)
            except Exception as e:
                logger.error(f"Failed to process {url}: {e}")
                continue
        
        logger.info("Document ingestion completed")
    
    async def close(self):
        """Close the HTTP client."""
        await self.http_client.aclose()


async def main():
    """Main function to run document ingestion."""
    # Define source URLs for document ingestion
    source_urls = [
        {
            "url": "https://www.rutgers.edu/about",
            "doc_type": "about_page"
        },
        {
            "url": "https://www.rutgers.edu/academics",
            "doc_type": "academics_page"
        },
        {
            "url": "https://www.rutgers.edu/admissions",
            "doc_type": "admissions_page"
        },
        {
            "url": "https://www.rutgers.edu/student-life",
            "doc_type": "student_life_page"
        }
    ]
    
    # University ID (you may want to make this configurable)
    university_id = "550e8400-e29b-41d4-a716-446655440000"  # Example UUID
    
    # Initialize ingester
    ingester = DocumentIngester()
    
    try:
        # Get database session
        async for db_session in get_db():
            await ingester.ingest_documents(source_urls, university_id, db_session)
            break  # Only need one session for this script
    
    except Exception as e:
        logger.error(f"Error during ingestion: {e}")
        raise e
    
    finally:
        await ingester.close()


if __name__ == "__main__":
    asyncio.run(main())
