"""WebSocket-based chat API for conversational agent."""

import asyncio
import json
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.responses import JSONResponse

from clinical_import_agent.services.conversation_agent import (
    ConversationalAgent,
    MessageRole,
)
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])

# Global agent instance
_agent = ConversationalAgent()


# ═══════════════════════════════════════════════════════════
# REST endpoints for session management
# ═══════════════════════════════════════════════════════════

@router.post("/sessions")
async def create_chat_session() -> JSONResponse:
    """Create a new chat session."""
    session = await _agent.create_session()
    return JSONResponse({
        "session_id": str(session.session_id),
        "created_at": session.created_at.isoformat(),
        "initial_message": session.messages[0].content if session.messages else None,
    })


@router.get("/sessions/{session_id}")
async def get_chat_session(session_id: UUID) -> JSONResponse:
    """Get session info and message history."""
    session = await _agent.get_or_load_session(session_id)
    if not session:
        return JSONResponse({"error": "Session not found"}, status_code=404)

    return JSONResponse({
        "session_id": str(session.session_id),
        "task_id": str(session.task_id) if session.task_id else None,
        "message_count": len(session.messages),
        "messages": [
            {
                "id": msg.id,
                "role": msg.role.value,
                "content": msg.content,
                "timestamp": msg.timestamp.isoformat(),
                "metadata": msg.metadata,
            }
            for msg in session.messages
        ],
        "context": session.context,
        "created_at": session.created_at.isoformat(),
        "updated_at": session.updated_at.isoformat(),
    })


# ═══════════════════════════════════════════════════════════
# WebSocket endpoint for streaming chat
# ═══════════════════════════════════════════════════════════

@router.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: UUID):
    """WebSocket endpoint for real-time streaming chat.

    Protocol:
        Client -> Server: JSON messages with:
            {
                "type": "message",
                "content": "user message text",
                "files": [{"name": "file.xlsx", "data": "base64..."}]  // optional
            }

        Server -> Client: JSON messages with:
            {
                "type": "message",
                "role": "assistant" | "thinking" | "tool_call" | "error",
                "content": "message content",
                "metadata": {...}
            }
    """
    await websocket.accept()
    logger.info(f"WebSocket connection established for session {session_id}")

    session = await _agent.get_or_load_session(session_id)
    if not session:
        await websocket.send_json({
            "type": "error",
            "content": f"Session {session_id} not found. Please create a new session first."
        })
        await websocket.close()
        return

    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()

            if data.get("type") != "message":
                await websocket.send_json({
                    "type": "error",
                    "content": f"Unknown message type: {data.get('type')}"
                })
                continue

            user_message = data.get("content", "")
            files_data = data.get("files", [])

            # Parse file data (base64 encoded)
            files: Optional[list[tuple[str, bytes]]] = None
            if files_data:
                files = []
                for f in files_data:
                    import base64
                    name = f.get("name", "unknown")
                    b64_data = f.get("data", "")
                    try:
                        content = base64.b64decode(b64_data)
                        files.append((name, content))
                    except Exception as exc:
                        logger.error(f"Failed to decode file {name}: {exc}")

            # Process message and stream responses
            async for msg in _agent.chat(session_id, user_message, files):
                # Send each message chunk to client
                await websocket.send_json({
                    "type": "message",
                    "id": msg.id,
                    "role": msg.role.value,
                    "content": msg.content,
                    "metadata": msg.metadata,
                    "timestamp": msg.timestamp.isoformat(),
                })

            # Send completion marker
            await websocket.send_json({
                "type": "complete",
            })

    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for session {session_id}")
    except Exception as exc:
        logger.error(f"WebSocket error for session {session_id}: {exc}", exc_info=True)
        try:
            await websocket.send_json({
                "type": "error",
                "content": f"Server error: {type(exc).__name__}: {exc}"
            })
        except:
            pass
        await websocket.close()


# ═══════════════════════════════════════════════════════════
# Alternative HTTP endpoint for simple message exchange
# ═══════════════════════════════════════════════════════════

@router.post(
    "/sessions/{session_id}/messages",
    openapi_extra={
        "requestBody": {
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["message"],
                        "properties": {
                            "message": {"type": "string", "description": "消息内容"},
                            "files": {"type": "array", "items": {"type": "string", "format": "binary"}, "description": "附件文件"},
                        },
                    },
                }
            }
        },
    },
)
async def send_message(
    session_id: UUID,
    message: str = Form(...),
    files: Optional[list[UploadFile]] = File(None),
) -> JSONResponse:
    """Send a message in a chat session (non-streaming).

    This is an alternative to WebSocket for simpler clients.
    Returns all response messages at once.
    """
    session = await _agent.get_or_load_session(session_id)
    if not session:
        return JSONResponse({"error": "Session not found"}, status_code=404)

    # Read uploaded files
    file_contents: Optional[list[tuple[str, bytes]]] = None
    if files:
        file_contents = []
        for f in files:
            content = await f.read()
            file_contents.append((f.filename or "unknown", content))

    # Collect all response messages
    responses = []
    async for msg in _agent.chat(session_id, message, file_contents):
        responses.append({
            "id": msg.id,
            "role": msg.role.value,
            "content": msg.content,
            "metadata": msg.metadata,
            "timestamp": msg.timestamp.isoformat(),
        })

    return JSONResponse({
        "session_id": str(session_id),
        "responses": responses,
    })
