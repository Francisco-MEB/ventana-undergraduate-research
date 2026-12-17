"""Use cases for the RAG API application."""

from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4
from datetime import datetime

from ..domain.entities import ChatSession, Message, Question, ChatResponse
from ..domain.ports import (
    ChatSessionRepository, 
    VectorDatabase, 
    EmbeddingService, 
    LLMService, 
    RAGContextBuilder,
    TimestampService
)
from ..infrastructure.retrieval_logger import log_retrieval, passage_record


class ChatSessionUseCase:
    """Use case for managing chat sessions."""
    
    def __init__(
        self, 
        chat_repository: ChatSessionRepository,
        timestamp_service: TimestampService
    ):
        self._chat_repository = chat_repository
        self._timestamp_service = timestamp_service
    
    async def create_chat_session(self, title: str, session_id: Optional[str] = None) -> ChatSession:
        """Create a new chat session."""
        chat_id = uuid4()
        current_time = datetime.fromisoformat(self._timestamp_service.get_current_timestamp())
        
        chat_session = ChatSession(
            id=chat_id,
            title=title,
            session_id=session_id,
            messages=[],
            created_at=current_time,
            updated_at=current_time
        )
        
        return await self._chat_repository.save(chat_session)
    
    async def get_chat_session(self, chat_id: UUID) -> Optional[ChatSession]:
        """Get a chat session by ID."""
        return await self._chat_repository.find_by_id(chat_id)
    
    async def list_chat_sessions(self, session_id: Optional[str] = None) -> List[ChatSession]:
        """List all chat sessions, optionally filtered by session ID."""
        if session_id:
            return await self._chat_repository.find_by_session_id(session_id)
        return await self._chat_repository.find_all()
    
    async def delete_chat_session(self, chat_id: UUID) -> bool:
        """Delete a chat session."""
        return await self._chat_repository.delete(chat_id)


class QuestionAnsweringUseCase:
    """Use case for processing questions and generating answers."""
    
    def __init__(
        self,
        chat_repository: ChatSessionRepository,
        vector_db: VectorDatabase,
        embedding_service: EmbeddingService,
        llm_service: LLMService,
        context_builder: RAGContextBuilder,
        timestamp_service: TimestampService
    ):
        self._chat_repository = chat_repository
        self._vector_db = vector_db
        self._embedding_service = embedding_service
        self._llm_service = llm_service
        self._context_builder = context_builder
        self._timestamp_service = timestamp_service
    
    async def process_question(
        self, 
        question: Question, 
        use_tools: bool = True,
        top_k: int = 5
    ) -> Message:
        """Process a question and generate an answer."""
        # Get the chat session
        chat_session = await self._chat_repository.find_by_id(question.chat_id)
        if not chat_session:
            raise ValueError(f"Chat session {question.chat_id} not found")
        
        # Check if this is the first message to update the title
        is_first_message = len(chat_session.messages) == 0
        
        # Add user message to chat
        current_time = datetime.fromisoformat(self._timestamp_service.get_current_timestamp())
        user_message = Message(
            content=question.text,
            is_bot=False,
            timestamp=current_time
        )
        chat_session.messages.append(user_message)
        
        # Update chat title with the first question if it's a generic title
        if is_first_message and (chat_session.title == "Nuevo Chat" or chat_session.title == "New conversation"):
            # Truncate question if too long for title
            new_title = question.text[:50] + "..." if len(question.text) > 50 else question.text
            chat_session.title = new_title
        
        try:
            # Prepare chat history
            chat_history = [
                {"content": msg.content, "is_bot": msg.is_bot}
                for msg in chat_session.messages[-10:]  # Last 10 messages
            ]
            
            result = await self._generate(question.text, chat_history, use_tools, top_k)

            # Create response message
            bot_message = Message(
                content=result["content"],
                is_bot=True,
                timestamp=current_time,
                references=result["references"]
            )
            retrieved_passages = result["passages"]
            log_error = result["error"]

            # Add bot message to chat
            chat_session.messages.append(bot_message)
            chat_session.updated_at = current_time
            
            # Save updated chat session
            await self._chat_repository.save(chat_session)

            log_retrieval(
                chat_id=question.chat_id,
                question=question.text,
                use_tools=use_tools,
                answer=bot_message.content,
                references=bot_message.references,
                passages=retrieved_passages,
                error=log_error,
            )
            
            return bot_message
            
        except Exception as e:
            # Handle errors gracefully
            error_message = f"Error processing question: {str(e)}"
            print(error_message)
            
            # Create error response
            error_response = Message(
                content="I apologize, but I couldn't process your question. Please try again.",
                is_bot=True,
                timestamp=current_time
            )
            
            chat_session.messages.append(error_response)
            await self._chat_repository.save(chat_session)

            raise Exception(error_message)

    async def answer_question(
        self,
        question_text: str,
        use_tools: bool = False,
        top_k: int = 5
    ) -> Dict[str, Any]:
        """Answer a single question without creating or storing a chat session."""
        result = await self._generate(question_text, [], use_tools, top_k)

        log_retrieval(
            chat_id="ask",
            question=question_text,
            use_tools=use_tools,
            answer=result["content"],
            references=result["references"],
            passages=result["passages"],
            error=result["error"],
        )

        return result

    async def _generate(
        self,
        question_text: str,
        chat_history: List[Dict[str, Any]],
        use_tools: bool,
        top_k: int
    ) -> Dict[str, Any]:
        """Retrieve passages and generate an answer.

        Returns the answer content, its references, every passage given to the model,
        and an error marker (None when the answer was generated normally).
        """
        if use_tools:
            # Use tool-based approach
            tool_response = await self._llm_service.generate_answer_with_tools(
                question_text, chat_history
            )

            # Evaluation logging: every passage returned to the model, per retrieval round
            retrieved_passages = [
                passage_record(
                    text=(doc.get("original_fields") or {}).get("text", ""),
                    title=doc.get("title"),
                    page=doc.get("page"),
                    score=doc.get("score"),
                    source_id=doc.get("source_id"),
                    link=(doc.get("metadata") or {}).get("link"),
                    retrieval_round=round_number,
                    retrieval_query=context_data.get("question"),
                    figure_id=(doc.get("metadata") or {}).get("figure_id"),
                )
                for round_number, context_data in enumerate(tool_response.get("contexts", []), start=1)
                for doc in context_data.get("documents", [])
            ]
            return {
                "content": tool_response["content"],
                "references": tool_response.get("references", []),
                "passages": retrieved_passages,
                "error": "tool_path_error" if tool_response.get("error") else None,
            }

        # Use traditional RAG approach
        # Generate embedding for the question
        embedding = await self._embedding_service.generate_embedding(question_text)

        # Search for similar documents
        documents = await self._vector_db.search_similar_documents(embedding, top_k, query_text=question_text)

        # Build context
        rag_context = await self._context_builder.build_context(documents, question_text)

        # Generate answer
        answer = await self._llm_service.generate_answer(
            question_text,
            rag_context.context_text,
            chat_history
        )

        # Evaluation logging: every passage placed in the prompt context
        retrieved_passages = [
            passage_record(
                text=doc.content,
                title=doc.metadata.get("title"),
                page=doc.metadata.get("page"),
                score=doc.score,
                source_id=doc.metadata.get("source_id"),
                link=doc.metadata.get("link"),
                retrieval_round=1,
                retrieval_query=question_text,
            )
            for doc in documents
        ]
        return {
            "content": answer,
            "references": [ref.__dict__ for ref in rag_context.references],
            "passages": retrieved_passages,
            "error": None,
        }
