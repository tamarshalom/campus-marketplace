"""
AI Librarian service for Campus Market.

This module provides an AI-powered librarian that can answer questions about
university information using RAG (Retrieval-Augmented Generation) technology.
It combines document search with AI language models to provide accurate,
contextual answers about university policies, procedures, and information.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from typing import List, Dict, Any, Optional
from uuid import UUID
from pydantic import BaseModel
import logging

# Import dependencies and utilities
from app.deps import get_current_user
from app.database import get_db
from app.models import User
from rag.search import vector_search

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/librarian", tags=["librarian"])


class LibrarianQuestion(BaseModel):
    """Pydantic model for librarian questions."""
    question: str


class LibrarianResponse(BaseModel):
    """Pydantic model for librarian responses."""
    answer: str
    sources: List[Dict[str, Any]]
    confidence: str
    query: str
    university_id: str


class LibrarianService:
    """AI Librarian service for answering university questions."""
    
    def __init__(self):
        """Initialize the librarian service."""
        self.embeddings = OpenAIEmbeddings()
        self.chat_model = ChatOpenAI(
            model="gpt-3.5-turbo",
            temperature=0.1,
            max_tokens=1000
        )
    
    async def search_documents(
        self,
        query: str,
        university_id: UUID,
        db_session: AsyncSession,
        k: int = 5,
        similarity_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        """
        Search for relevant documents using vector similarity.
        
        Args:
            query: Search query
            university_id: University ID to search within
            db_session: Database session
            k: Number of documents to retrieve
            similarity_threshold: Minimum similarity threshold
            
        Returns:
            List of relevant documents
        """
        try:
            # Generate embedding for the query
            query_embedding = await self.embeddings.aembed_query(query)
            
            # Perform vector search
            results = await vector_search(
                db=db_session,
                university_id=university_id,
                query_embedding=query_embedding,
                k=k,
                similarity_threshold=similarity_threshold
            )
            
            return results
            
        except Exception as e:
            logger.error(f"Error searching documents: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to search documents: {str(e)}"
            )
    
    async def generate_answer(
        self,
        query: str,
        context_documents: List[Dict[str, Any]]
    ) -> str:
        """
        Generate an answer using the retrieved documents as context.
        
        Args:
            query: User's question
            context_documents: Retrieved documents for context
            
        Returns:
            Generated answer
        """
        try:
            # Prepare context from documents
            context = "\n\n".join([
                f"Source: {doc['source_url']}\nContent: {doc['chunk']}"
                for doc in context_documents
            ])
            
            # Create prompt for the AI
            prompt = f"""
            You are an AI librarian for a university. Answer the user's question using only the provided context.
            
            Context:
            {context}
            
            Question: {query}
            
            Instructions:
            - Answer based only on the provided context
            - If the context doesn't contain enough information, say so
            - Be helpful and accurate
            - Include relevant source URLs when possible
            - Keep your answer concise but informative
            
            Answer:
            """
            
            # Generate response using ChatOpenAI
            response = await self.chat_model.ainvoke(prompt)
            
            return response.content
            
        except Exception as e:
            logger.error(f"Error generating answer: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to generate answer: {str(e)}"
            )
    
    async def ask_question(
        self,
        query: str,
        university_id: UUID,
        db_session: AsyncSession,
        k: int = 5,
        similarity_threshold: float = 0.7
    ) -> Dict[str, Any]:
        """
        Answer a question using RAG (Retrieval-Augmented Generation).
        
        Args:
            query: User's question
            university_id: University ID to search within
            db_session: Database session
            k: Number of documents to retrieve
            similarity_threshold: Minimum similarity threshold
            
        Returns:
            Answer with sources and metadata
        """
        try:
            # Search for relevant documents
            documents = await self.search_documents(
                query=query,
                university_id=university_id,
                db_session=db_session,
                k=k,
                similarity_threshold=similarity_threshold
            )
            
            if not documents:
                return {
                    "answer": "I couldn't find relevant information to answer your question. Please try rephrasing your question or contact the university directly.",
                    "sources": [],
                    "confidence": "low"
                }
            
            # Generate answer using context
            answer = await self.generate_answer(query, documents)
            
            # Prepare sources
            sources = [
                {
                    "url": doc["source_url"],
                    "similarity_score": doc["similarity_score"],
                    "preview": doc["chunk"][:200] + "..." if len(doc["chunk"]) > 200 else doc["chunk"]
                }
                for doc in documents
            ]
            
            # Determine confidence based on similarity scores
            avg_similarity = sum(doc["similarity_score"] for doc in documents) / len(documents)
            confidence = "high" if avg_similarity > 0.8 else "medium" if avg_similarity > 0.6 else "low"
            
            return {
                "answer": answer,
                "sources": sources,
                "confidence": confidence,
                "query": query,
                "university_id": str(university_id)
            }
            
        except Exception as e:
            logger.error(f"Error in ask_question: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to process question: {str(e)}"
            )


# Create global librarian instance
librarian_service = LibrarianService()


@router.post("/ask", response_model=LibrarianResponse)
async def ask_librarian(
    question_data: LibrarianQuestion,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Ask the AI librarian a question about university information.
    
    Args:
        question_data: Pydantic model containing the user's question
        current_user: Authenticated user
        db: Database session
        
    Returns:
        AI librarian's answer with sources
    """
    try:
        # Get user and database session
        user = current_user
        db_session = db
        
        # Check if user is associated with a university
        if not user.university_id:
            raise HTTPException(
                status_code=400,
                detail="User must be associated with a university"
            )
        
        # Generate embedding for the user's question
        query_embedding = await librarian_service.embeddings.aembed_query(question_data.question)
        
        # Call vector_search to find relevant documents
        search_results = await vector_search(
            db=db_session,
            university_id=user.university_id,
            query_embedding=query_embedding,
            k=5
        )
        
        # Guardrail: Check if no results were found
        if not search_results:
            return LibrarianResponse(
                answer="I don't have enough information to answer your question. The available documents don't contain relevant information about this topic. Please try rephrasing your question or contact the university directly for more specific information.",
                sources=[],
                confidence="low",
                query=question_data.question,
                university_id=str(user.university_id)
            )
        
        # Build grounded prompt with context
        context_chunks = []
        for result in search_results:
            context_chunks.append(f"Source: {result['source_url']}\nContent: {result['chunk']}")
        
        context = "\n\n".join(context_chunks)
        
        prompt = f"""
        You are an AI librarian for a university. Answer the user's question using ONLY the provided context below.
        
        Context:
        {context}
        
        Question: {question_data.question}
        
        Instructions:
        - Answer the question using ONLY the information provided in the context
        - If the context doesn't contain enough information to answer the question, say so
        - Always cite your sources using the source URLs provided
        - Be helpful and accurate
        - Keep your answer concise but informative
        
        Answer:
        """
        
        # Call the chat model to get AI's answer
        ai_response = await librarian_service.chat_model.ainvoke(prompt)
        
        # Format and return the final response
        return LibrarianResponse(
            answer=ai_response.content,
            sources=search_results,
            confidence="high" if len(search_results) >= 3 else "medium",
            query=question_data.question,
            university_id=str(user.university_id)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in ask_librarian endpoint: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@router.get("/health")
async def librarian_health():
    """Health check for the librarian service."""
    return {
        "status": "healthy",
        "service": "AI Librarian",
        "capabilities": [
            "Document search",
            "Question answering",
            "Context-aware responses"
        ]
    }
