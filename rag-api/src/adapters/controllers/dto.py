"""DTOs (Data Transfer Objects) for API communication."""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from uuid import UUID


class MessageDTO(BaseModel):
    """DTO for chat messages."""
    content: str
    is_bot: bool = False
    timestamp: Optional[str] = None
    references: Optional[List[Dict[str, Any]]] = None


class ChatSessionDTO(BaseModel):
    """DTO for chat sessions."""
    id: str
    title: str
    session_id: Optional[str] = None
    messages: List[MessageDTO] = []
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class QuestionRequestDTO(BaseModel):
    """DTO for question requests."""
    question: str
    session_id: Optional[str] = None


class ChatRequestDTO(BaseModel):
    """DTO for chat creation requests."""
    title: str = "New conversation"
    session_id: Optional[str] = None


class ErrorResponseDTO(BaseModel):
    """DTO for error responses."""
    detail: str


class AskRequestDTO(BaseModel):
    """DTO for single-question requests (no chat session)."""
    question: str
    use_tools: bool = False
    top_k: int = Field(5, ge=1, le=20, description="Passages to retrieve (one-shot path only)")


class PassageDTO(BaseModel):
    """DTO for a passage retrieved from the archive and given to the model."""
    text: str = ""
    title: Optional[str] = None
    page: Optional[Any] = None
    score: Optional[float] = None
    source_id: Optional[Any] = None
    link: Optional[str] = None
    retrieval_round: Optional[int] = None
    retrieval_query: Optional[str] = None
    figure_id: Optional[str] = None  # deliverable-3 experiment: set when the passage is a figure


class AskMetadataDTO(BaseModel):
    """DTO for how an answer was produced."""
    use_tools: bool
    top_k: int
    completion_model: str
    embedding_model: str
    latency_s: float
    timestamp: str
    error: Optional[str] = None


class AskResponseDTO(BaseModel):
    """DTO for single-question responses: the answer and what produced it."""
    question: str
    answer: str
    references: List[Dict[str, Any]] = []
    retrieved_passages: List[PassageDTO] = []
    metadata: AskMetadataDTO
