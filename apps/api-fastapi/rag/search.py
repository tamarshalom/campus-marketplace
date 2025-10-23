"""
RAG (Retrieval-Augmented Generation) search functionality.

This module provides semantic search capabilities for university documents:
- Vector similarity search
- Document retrieval based on queries
- Ranking and scoring of results
- Integration with AI embeddings
"""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.sql import text
from typing import List, Dict, Any, Optional
from uuid import UUID
import numpy as np
from langchain_openai import OpenAIEmbeddings
import logging

# Import your models
from app.models import UniDoc

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DocumentSearcher:
    """Document search class for RAG system."""
    
    def __init__(self):
        """Initialize the document searcher."""
        self.embeddings = OpenAIEmbeddings()
    
    async def search_documents(
        self,
        query: str,
        university_id: UUID,
        db_session: AsyncSession,
        limit: int = 10,
        similarity_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """
        Search for documents using semantic similarity.
        
        Args:
            query: Search query text
            university_id: University ID to search within
            db_session: Database session
            limit: Maximum number of results to return
            similarity_threshold: Minimum similarity score threshold
            
        Returns:
            List of search results with similarity scores
        """
        try:
            # Generate embedding for the query
            query_embedding = await self.embeddings.aembed_query(query)
            
            # Convert to numpy array for similarity calculation
            query_vector = np.array(query_embedding)
            
            # Get all documents for the university
            result = await db_session.execute(
                select(UniDoc).where(UniDoc.university_id == university_id)
            )
            documents = result.scalars().all()
            
            # Calculate similarity scores
            results = []
            for doc in documents:
                if doc.embedding:
                    # Convert embedding to numpy array
                    doc_vector = np.array(doc.embedding)
                    
                    # Calculate cosine similarity
                    similarity = np.dot(query_vector, doc_vector) / (
                        np.linalg.norm(query_vector) * np.linalg.norm(doc_vector)
                    )
                    
                    # Filter by similarity threshold
                    if similarity >= similarity_threshold:
                        results.append({
                            "id": str(doc.id),
                            "chunk": doc.chunk,
                            "doc_type": doc.doc_type,
                            "source_url": doc.source_url,
                            "chunk_index": doc.chunk_index,
                            "similarity_score": float(similarity),
                            "university_id": str(doc.university_id)
                        })
            
            # Sort by similarity score (descending)
            results.sort(key=lambda x: x["similarity_score"], reverse=True)
            
            # Return limited results
            return results[:limit]
            
        except Exception as e:
            logger.error(f"Error searching documents: {e}")
            raise e
    
    async def search_with_filters(
        self,
        query: str,
        university_id: UUID,
        db_session: AsyncSession,
        doc_types: Optional[List[str]] = None,
        limit: int = 10,
        similarity_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """
        Search documents with additional filters.
        
        Args:
            query: Search query text
            university_id: University ID to search within
            db_session: Database session
            doc_types: List of document types to filter by
            limit: Maximum number of results to return
            similarity_threshold: Minimum similarity score threshold
            
        Returns:
            List of filtered search results
        """
        try:
            # Generate embedding for the query
            query_embedding = await self.embeddings.aembed_query(query)
            query_vector = np.array(query_embedding)
            
            # Build query with filters
            query_builder = select(UniDoc).where(UniDoc.university_id == university_id)
            
            if doc_types:
                query_builder = query_builder.where(UniDoc.doc_type.in_(doc_types))
            
            result = await db_session.execute(query_builder)
            documents = result.scalars().all()
            
            # Calculate similarity scores
            results = []
            for doc in documents:
                if doc.embedding:
                    doc_vector = np.array(doc.embedding)
                    similarity = np.dot(query_vector, doc_vector) / (
                        np.linalg.norm(query_vector) * np.linalg.norm(doc_vector)
                    )
                    
                    if similarity >= similarity_threshold:
                        results.append({
                            "id": str(doc.id),
                            "chunk": doc.chunk,
                            "doc_type": doc.doc_type,
                            "source_url": doc.source_url,
                            "chunk_index": doc.chunk_index,
                            "similarity_score": float(similarity),
                            "university_id": str(doc.university_id)
                        })
            
            # Sort by similarity score
            results.sort(key=lambda x: x["similarity_score"], reverse=True)
            
            return results[:limit]
            
        except Exception as e:
            logger.error(f"Error searching documents with filters: {e}")
            raise e
    
    async def get_document_context(
        self,
        document_id: UUID,
        db_session: AsyncSession,
        context_window: int = 2
    ) -> Dict[str, Any]:
        """
        Get document context including surrounding chunks.
        
        Args:
            document_id: ID of the document chunk
            db_session: Database session
            context_window: Number of chunks before and after to include
            
        Returns:
            Document context with surrounding chunks
        """
        try:
            # Get the target document
            result = await db_session.execute(
                select(UniDoc).where(UniDoc.id == document_id)
            )
            target_doc = result.scalar_one_or_none()
            
            if not target_doc:
                raise ValueError(f"Document {document_id} not found")
            
            # Get surrounding chunks from the same source
            context_result = await db_session.execute(
                select(UniDoc)
                .where(UniDoc.source_url == target_doc.source_url)
                .where(UniDoc.university_id == target_doc.university_id)
                .order_by(UniDoc.chunk_index)
            )
            all_chunks = context_result.scalars().all()
            
            # Find the target chunk index
            target_index = None
            for i, chunk in enumerate(all_chunks):
                if chunk.id == document_id:
                    target_index = i
                    break
            
            if target_index is None:
                raise ValueError(f"Target document not found in source chunks")
            
            # Get context window
            start_index = max(0, target_index - context_window)
            end_index = min(len(all_chunks), target_index + context_window + 1)
            
            context_chunks = all_chunks[start_index:end_index]
            
            return {
                "target_chunk": {
                    "id": str(target_doc.id),
                    "chunk": target_doc.chunk,
                    "chunk_index": target_doc.chunk_index,
                    "similarity_score": None  # Will be set by caller
                },
                "context_chunks": [
                    {
                        "id": str(chunk.id),
                        "chunk": chunk.chunk,
                        "chunk_index": chunk.chunk_index,
                        "is_target": chunk.id == document_id
                    }
                    for chunk in context_chunks
                ],
                "source_url": target_doc.source_url,
                "doc_type": target_doc.doc_type,
                "university_id": str(target_doc.university_id)
            }
            
        except Exception as e:
            logger.error(f"Error getting document context: {e}")
            raise e


async def vector_search(
    db: AsyncSession,
    university_id: UUID,
    query_embedding: List[float],
    k: int = 5,
    similarity_threshold: float = 0.5
) -> List[Dict[str, Any]]:
    """
    Perform vector similarity search using PostgreSQL's native vector operations.
    
    Args:
        db: Database session
        university_id: University ID to search within
        query_embedding: Query embedding vector
        k: Number of top results to return
        similarity_threshold: Minimum similarity score threshold
        
    Returns:
        List of search results with similarity scores
    """
    try:
        # Convert query embedding to PostgreSQL vector format
        query_vector_str = "[" + ",".join(map(str, query_embedding)) + "]"
        
        # Raw SQL query using pgvector operators
        query = text("""
            SELECT
                chunk,
                source_url,
                (embedding <-> :query_vec) AS distance
            FROM uni_docs
            WHERE
                university_id = :uni_id AND (embedding <-> :query_vec) < :threshold
            ORDER BY
                distance
            LIMIT :k
        """)
        
        # Execute the query
        result = await db.execute(
            query,
            {
                "query_vec": query_vector_str,
                "uni_id": str(university_id),
                "threshold": 1.0 - similarity_threshold,  # Convert similarity to distance
                "k": k
            }
        )
        
        # Process results
        rows = result.fetchall()
        results = []
        
        for row in rows:
            # Convert distance back to similarity score
            similarity_score = 1.0 - float(row.distance)
            results.append({
                "chunk": row.chunk,
                "source_url": row.source_url,
                "distance": float(row.distance),
                "similarity_score": similarity_score
            })
        
        logger.info(f"Vector search returned {len(results)} results for university {university_id}")
        return results
        
    except Exception as e:
        logger.error(f"Error in vector search: {e}")
        raise e


# Create global searcher instance
document_searcher = DocumentSearcher()
