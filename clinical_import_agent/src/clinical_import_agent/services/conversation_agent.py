"""Conversational Agent for interactive data import workflow.

Provides a Claude Code-like conversational interface where users can:
- Upload files through dialogue
- Ask questions about their data
- Get automatic error fixing with visible reasoning
- Interact naturally with the import pipeline
"""

from __future__ import annotations

import asyncio
import json
import traceback
from datetime import datetime, timezone
from enum import Enum
from typing import Any, AsyncIterator, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field
from sqlalchemy import select

from clinical_import_agent.config import get_settings
from clinical_import_agent.models.schemas import (
    TaskSummary,
    InventoryResult,
    MappingPlan,
    QualityReview,
)
from clinical_import_agent.services.llm_service import LLMService
from clinical_import_agent.utils.logging import get_logger

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# Models
# ═══════════════════════════════════════════════════════════

class MessageRole(str, Enum):
    """Message role in conversation."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    THINKING = "thinking"  # Agent's internal reasoning
    TOOL_CALL = "tool_call"  # Tool execution
    ERROR = "error"  # Error messages


class ConversationMessage(BaseModel):
    """A single message in the conversation."""
    id: str = Field(default_factory=lambda: str(uuid4()))
    role: MessageRole
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationSession(BaseModel):
    """A conversation session tracking state across multiple interactions."""
    session_id: UUID = Field(default_factory=uuid4)
    task_id: Optional[UUID] = None
    messages: list[ConversationMessage] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AgentAction(BaseModel):
    """An action the agent plans to take."""
    action_type: str  # parse_files, generate_mapping, fix_error, etc.
    description: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentThought(BaseModel):
    """Agent's reasoning process."""
    thought: str
    reasoning: str
    next_actions: list[AgentAction] = Field(default_factory=list)


# ═══════════════════════════════════════════════════════════
# Conversational Agent
# ═══════════════════════════════════════════════════════════

class ConversationalAgent:
    """Main conversational agent for interactive data import."""

    def __init__(self):
        self.llm_service = LLMService()
        self.sessions: dict[UUID, ConversationSession] = {}

    async def create_session(self, task_id: Optional[UUID] = None) -> ConversationSession:
        """Create a new conversation session."""
        session = ConversationSession(task_id=task_id)
        self.sessions[session.session_id] = session

        # Add system message
        system_msg = ConversationMessage(
            role=MessageRole.SYSTEM,
            content=(
                "你好！我是临床数据导入助手。\n\n"
                "我可以帮助你：\n"
                "1. 上传和分析医院临床数据文件\n"
                "2. 自动识别数据结构并生成映射方案\n"
                "3. 转换数据到标准格式\n"
                "4. 遇到问题时自动修复并展示思考过程\n\n"
                "请告诉我你想做什么，或者上传你的数据文件。"
            )
        )
        session.messages.append(system_msg)
        await self._persist_message(session, system_msg)
        logger.info(f"Created conversation session {session.session_id}")
        return session

    def get_session(self, session_id: UUID) -> Optional[ConversationSession]:
        """Retrieve an existing session."""
        return self.sessions.get(session_id)

    async def get_or_load_session(self, session_id: UUID) -> Optional[ConversationSession]:
        """Load a session and its message history from PostgreSQL after restart."""
        cached = self.sessions.get(session_id)
        if cached is not None:
            return cached
        try:
            from clinical_import_agent.db.models import ConversationRecord
            from clinical_import_agent.db.session import async_session_factory

            async with async_session_factory() as db_session:
                result = await db_session.execute(
                    select(ConversationRecord)
                    .where(ConversationRecord.session_id == session_id)
                    .order_by(ConversationRecord.created_at, ConversationRecord.id)
                )
                records = list(result.scalars())
            if not records:
                return None

            task_id = next((record.task_id for record in reversed(records) if record.task_id), None)
            session = ConversationSession(
                session_id=session_id,
                task_id=task_id,
                messages=[
                    ConversationMessage(
                        id=str(record.id),
                        role=MessageRole(record.role),
                        content=record.content,
                        metadata=record.metadata_json or {},
                        timestamp=record.created_at or datetime.now(timezone.utc),
                    )
                    for record in records
                ],
                created_at=records[0].created_at or datetime.now(timezone.utc),
                updated_at=records[-1].created_at or datetime.now(timezone.utc),
            )
            self.sessions[session_id] = session
            return session
        except Exception as exc:
            logger.warning("Unable to restore conversation session %s: %s", session_id, exc)
            return None

    async def _persist_message(
        self, session: ConversationSession, message: ConversationMessage
    ) -> None:
        """Persist each emitted message; memory remains a hot cache only."""
        try:
            from clinical_import_agent.db.models import ConversationRecord
            from clinical_import_agent.db.session import async_session_factory

            async with async_session_factory() as db_session:
                async with db_session.begin():
                    db_session.add(ConversationRecord(
                        session_id=session.session_id,
                        task_id=session.task_id,
                        role=message.role.value,
                        content=message.content,
                        metadata_json={**message.metadata, "message_id": message.id},
                        created_at=message.timestamp,
                    ))
        except Exception as exc:
            logger.warning("Conversation message was not persisted: %s", exc)

    async def chat(
        self,
        session_id: UUID,
        user_message: str,
        files: Optional[list[tuple[str, bytes]]] = None,
    ) -> AsyncIterator[ConversationMessage]:
        """Process user message and yield response messages in streaming fashion.

        Args:
            session_id: The conversation session ID
            user_message: User's text input
            files: Optional list of (filename, content) tuples

        Yields:
            ConversationMessage objects representing the agent's response stream
        """
        session = await self.get_or_load_session(session_id)
        if not session:
            raise ValueError(f"Session {session_id} not found")

        # Add user message
        user_msg = ConversationMessage(
            role=MessageRole.USER,
            content=user_message,
            metadata={"file_count": len(files) if files else 0}
        )
        session.messages.append(user_msg)
        session.updated_at = datetime.now(timezone.utc)
        await self._persist_message(session, user_msg)

        try:
            # Analyze intent and generate response
            async for msg in self._process_message(session, user_message, files):
                session.messages.append(msg)
                session.updated_at = datetime.now(timezone.utc)
                await self._persist_message(session, msg)
                yield msg

        except Exception as exc:
            error_msg = ConversationMessage(
                role=MessageRole.ERROR,
                content=f"处理过程中发生错误：{type(exc).__name__}: {exc}",
                metadata={"traceback": traceback.format_exc()}
            )
            session.messages.append(error_msg)
            await self._persist_message(session, error_msg)
            yield error_msg

    async def _process_message(
        self,
        session: ConversationSession,
        user_message: str,
        files: Optional[list[tuple[str, bytes]]],
    ) -> AsyncIterator[ConversationMessage]:
        """Core message processing logic.

        Yields an immediate placeholder so the UI shows feedback instantly,
        then calls the LLM (non-streaming for reliability) and displays
        the full thinking + response.
        """

        # Step 0: Immediate placeholder — UI shows this instantly
        yield ConversationMessage(
            role=MessageRole.THINKING,
            content="收到，正在分析中，请稍候...",
            metadata={"stage": "received"}
        )

        # Step 1: Call LLM (non-streaming — most reliable)
        context = self._build_context(session)
        system_prompt = self._get_agent_system_prompt()
        user_prompt = self._build_analysis_prompt(user_message, files, context)
        thinking_text = await self._call_llm_for_thinking(system_prompt, user_prompt)

        # Display the thinking result
        yield ConversationMessage(
            role=MessageRole.THINKING,
            content=thinking_text,
            metadata={"user_message": user_message}
        )

        # Parse the thinking to extract actions
        thought = self._parse_thinking(thinking_text)

        # Step 2: Execute actions
        for action in thought.next_actions:
            yield ConversationMessage(
                role=MessageRole.TOOL_CALL,
                content=f"执行操作：{action.description}",
                metadata={"action": action.model_dump()}
            )

            try:
                result = await self._execute_action(session, action, files)
                yield ConversationMessage(
                    role=MessageRole.ASSISTANT,
                    content=result
                )
            except Exception as exc:
                yield ConversationMessage(
                    role=MessageRole.ERROR,
                    content=f"操作失败：{exc}"
                )
                async for fix_msg in self._auto_fix(session, action, exc):
                    yield fix_msg

    def _parse_thinking(self, thinking_text: str) -> AgentThought:
        """Parse LLM's thinking output into structured actions."""
        # Extract JSON from thinking if present
        try:
            # Look for JSON block in thinking
            if "```json" in thinking_text:
                json_start = thinking_text.find("```json") + 7
                json_end = thinking_text.find("```", json_start)
                json_text = thinking_text[json_start:json_end].strip()
                data = json.loads(json_text)
            else:
                # Try to parse the whole thing as JSON
                data = json.loads(thinking_text)

            actions = [AgentAction(**a) for a in data.get("next_actions", [])]
            return AgentThought(
                thought=data.get("thought", thinking_text),
                reasoning=data.get("reasoning", ""),
                next_actions=actions
            )
        except (json.JSONDecodeError, KeyError) as exc:
            # Fallback: create a generic action
            logger.warning(f"Could not parse thinking as JSON: {exc}")
            return AgentThought(
                thought=thinking_text,
                reasoning="",
                next_actions=[
                    AgentAction(
                        action_type="respond",
                        description="生成回复",
                        parameters={}
                    )
                ]
            )

    async def _execute_action(
        self,
        session: ConversationSession,
        action: AgentAction,
        files: Optional[list[tuple[str, bytes]]],
    ) -> str:
        """Execute a single agent action."""

        if action.action_type == "upload_and_analyze":
            return await self._action_upload_files(session, action, files)

        elif action.action_type == "check_status":
            return await self._action_check_status(session, action)

        elif action.action_type == "fix_mapping":
            return await self._action_fix_mapping(session, action)

        elif action.action_type == "explain_data":
            return await self._action_explain_data(session, action)

        elif action.action_type == "respond":
            return action.parameters.get("message", "操作完成。")

        else:
            return f"未知操作类型：{action.action_type}"

    async def _auto_fix(
        self,
        session: ConversationSession,
        failed_action: AgentAction,
        error: Exception,
    ) -> AsyncIterator[ConversationMessage]:
        """Attempt to automatically fix an error."""

        yield ConversationMessage(
            role=MessageRole.THINKING,
            content=f"🤔 分析错误原因...\n错误：{type(error).__name__}: {error}"
        )

        # Generate fix thinking
        fix_prompt = self._build_fix_prompt(session, failed_action, error)
        system_prompt = self._get_agent_system_prompt()

        thinking = await self._call_llm_for_thinking(system_prompt, fix_prompt)

        yield ConversationMessage(
            role=MessageRole.THINKING,
            content=f"💡 修复思路：\n{thinking}"
        )

        # Parse and execute fix
        thought = self._parse_thinking(thinking)
        for action in thought.next_actions:
            yield ConversationMessage(
                role=MessageRole.TOOL_CALL,
                content=f"🔧 执行修复：{action.description}"
            )

            try:
                result = await self._execute_action(session, action, None)
                yield ConversationMessage(
                    role=MessageRole.ASSISTANT,
                    content=f"✅ 修复成功：{result}"
                )
                return  # Success, stop here
            except Exception as retry_exc:
                yield ConversationMessage(
                    role=MessageRole.ERROR,
                    content=f"❌ 修复失败：{retry_exc}"
                )

        # If all fixes failed
        yield ConversationMessage(
            role=MessageRole.ASSISTANT,
            content="抱歉，自动修复未能解决问题。请检查错误信息或尝试其他方法。"
        )

    # ── Action implementations ────────────────────────────────

    async def _action_upload_files(
        self,
        session: ConversationSession,
        action: AgentAction,
        files: Optional[list[tuple[str, bytes]]],
    ) -> str:
        """Upload files and start the import pipeline."""
        if not files:
            return "错误：没有提供文件。"

        # Import pipeline services
        from clinical_import_agent.api.upload import (
            _new_task,
            _persist_task_to_pg,
            _run_pipeline,
        )

        # Extract parameters
        hospital_name = action.parameters.get("hospital_name", "未知医院")
        hospital_code = action.parameters.get("hospital_code", "UNKNOWN")
        description = action.parameters.get("description", "")

        # Create task
        task_id = uuid4()
        _new_task(task_id, hospital_name, hospital_code, len(files))
        await _persist_task_to_pg(task_id)
        session.task_id = task_id
        session.context["task_id"] = str(task_id)
        session.context["hospital_name"] = hospital_name
        session.context["hospital_code"] = hospital_code

        # Start pipeline in background
        asyncio.create_task(_run_pipeline(
            task_id, hospital_name, hospital_code, description, files
        ))

        return (
            f"✅ 已开始处理 {len(files)} 个文件。\n"
            f"任务ID：{task_id}\n"
            f"医院：{hospital_name} ({hospital_code})\n\n"
            f"我会在后台处理这些数据，你可以随时询问进度。"
        )

    async def _action_check_status(
        self,
        session: ConversationSession,
        action: AgentAction,
    ) -> str:
        """Check the status of the import task."""
        if not session.task_id:
            return "当前没有正在进行的任务。"

        from clinical_import_agent.api.upload import _get_task_or_load
        from fastapi import HTTPException

        try:
            task = await _get_task_or_load(session.task_id)
        except HTTPException:
            task = None
        if not task:
            return f"任务 {session.task_id} 未找到。"

        status = task["status"]
        progress = task.get("progress_pct", 0)
        step = task.get("current_step", "")

        return (
            f"📊 任务状态：{status}\n"
            f"进度：{progress:.1f}%\n"
            f"当前步骤：{step}"
        )

    async def _action_fix_mapping(
        self,
        session: ConversationSession,
        action: AgentAction,
    ) -> str:
        """Fix mapping errors."""
        # This would involve regenerating the mapping with LLM
        return "映射修复功能正在实现中..."

    async def _action_explain_data(
        self,
        session: ConversationSession,
        action: AgentAction,
    ) -> str:
        """Explain data structure or field meanings."""
        if not session.task_id:
            return "请先上传数据文件。"

        # Get inventory from task
        from clinical_import_agent.api.upload import _get_task_or_load
        from fastapi import HTTPException

        try:
            task = await _get_task_or_load(session.task_id)
        except HTTPException:
            task = None
        if not task:
            return "任务未找到。"

        inventory = task.get("inventory")
        if not inventory:
            return "数据分析尚未完成，请稍候。"

        # Use LLM to explain
        explanation = await self._generate_data_explanation(inventory, action.parameters)
        return explanation

    # ── LLM interaction helpers ───────────────────────────────

    async def _call_llm_for_thinking(self, system: str, user: str) -> str:
        """Call LLM for generating thinking/reasoning, using the configured provider.

        Returns a demo-mode response when no LLM API key is available (so the
        chat interface still works even without a configured LLM).
        """
        from clinical_import_agent.utils.token_counter import count_tokens

        llm = self.llm_service

        # ── Guard: check if LLM is actually configured ──────────
        if not llm._api_key:
            logger.warning("No LLM API key configured (provider=%s) — using demo fallback", llm._provider)
            return self._demo_thinking_response(user)

        input_tokens = count_tokens(system + user)
        logger.debug("Calling LLM for thinking (~%d input tokens, provider=%s, model=%s)",
                      input_tokens, llm._provider, llm._model)

        try:
            if llm._provider == "anthropic":
                import anthropic
                client = anthropic.AsyncAnthropic(api_key=llm._api_key)
                response = await asyncio.wait_for(
                    client.messages.create(
                        model=llm._model,
                        max_tokens=4096,
                        system=system,
                        messages=[{"role": "user", "content": user}],
                        temperature=0.7,
                    ),
                    timeout=60,
                )
                content = response.content
                if isinstance(content, list):
                    return "".join(block.text for block in content if hasattr(block, "text"))
                return str(content)

            elif llm._provider in ("openai", "deepseek", "qwen", "local"):
                from openai import AsyncOpenAI
                settings = get_settings()
                if llm._provider == "openai":
                    base_url = settings.openai_base_url
                elif llm._provider == "deepseek":
                    base_url = settings.deepseek_base_url
                elif llm._provider == "qwen":
                    base_url = settings.qwen_base_url
                else:
                    base_url = settings.local_llm_base_url
                client = AsyncOpenAI(
                    api_key=llm._api_key or "not-needed",
                    base_url=base_url,
                    timeout=60.0,
                )
                response = await asyncio.wait_for(
                    client.chat.completions.create(
                        model=llm._model,
                        messages=[
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                        max_tokens=4096,
                        temperature=0.7,
                    ),
                    timeout=60,
                )
                return response.choices[0].message.content or ""

            else:
                logger.warning("Unknown LLM provider '%s' — using demo fallback", llm._provider)
                return self._demo_thinking_response(user)

        except asyncio.TimeoutError:
            logger.error("LLM call timed out after 60s (provider=%s)", llm._provider)
            return self._demo_thinking_response(user, "LLM 调用超时。")
        except Exception as exc:
            logger.warning("LLM call failed (provider=%s): %s — using demo fallback", llm._provider, exc)
            return self._demo_thinking_response(user, f"LLM 调用失败 ({type(exc).__name__})。")

    @staticmethod
    def _demo_thinking_response(user_message: str, note: str = "") -> str:
        """Return a helpful demo-mode thinking response when no LLM is available."""
        import json as _json
        prefix = f"[演示模式] {note}\n\n" if note else ""
        return prefix + _json.dumps({
            "thought": "在演示模式下，我可以帮你解数据结构、展示上传流程，但自动生成映射方案需要配置 LLM。",
            "reasoning": f"用户问：「{user_message[:80]}」。演示模式下提供基本帮助。",
            "next_actions": [
                {
                    "action_type": "respond",
                    "description": "演示模式回复",
                    "parameters": {
                        "message": (
                            "你好！我目前在**演示模式**下运行（未配置 LLM API Key）。\n\n"
                            "我依然可以帮你：\n"
                            "- 查看已上传的任务状态\n"
                            "- 使用「表单上传」标签上传数据文件\n"
                            "- 浏览 API 文档\n\n"
                            "要启用 AI 对话功能，请在 `.env` 文件中配置：\n"
                            "```\nLLM_PROVIDER=anthropic   # 或 openai / local\nANTHROPIC_API_KEY=sk-ant-...\nANTHROPIC_MODEL=claude-sonnet-5-20251001\n```\n\n"
                            "配置后重启服务即可。有什么其他问题我可以帮你？"
                        )
                    }
                }
            ]
        }, ensure_ascii=False)

    def _get_agent_system_prompt(self) -> str:
        """Get the system prompt for the conversational agent."""
        return """你是一个智能的临床数据导入助手，专门帮助用户处理多中心医院的临床数据。

你的能力：
1. 理解用户的自然语言描述和数据文件
2. 自动分析数据结构并生成映射方案
3. 遇到错误时能够自我诊断和修复
4. 清晰地展示你的思考过程

当用户向你提问或上传文件时，你需要：
1. 首先分析用户的意图
2. 制定行动计划
3. 执行必要的操作
4. 遇到问题时主动寻找解决方案

请以 JSON 格式输出你的思考过程：
```json
{
  "thought": "我理解用户想要...",
  "reasoning": "基于以下原因...",
  "next_actions": [
    {
      "action_type": "upload_and_analyze",
      "description": "上传并分析数据文件",
      "parameters": {
        "hospital_name": "医院名称",
        "hospital_code": "医院编码",
        "description": "数据描述"
      }
    }
  ]
}
```

可用的 action_type：
- upload_and_analyze: 上传和分析文件
- check_status: 检查任务状态
- fix_mapping: 修复映射错误
- explain_data: 解释数据结构
- respond: 直接回复用户

当遇到错误时，分析错误原因并提出修复方案。始终保持友好和专业。"""

    def _build_context(self, session: ConversationSession) -> str:
        """Build context from conversation history with token-aware truncation.

        Strategy:
        1. Take the last `context_window_messages` messages
        2. Count tokens; if over budget, drop oldest non-system messages
        3. If still over budget, trigger summarization of oldest segments
        """
        from clinical_import_agent.utils.token_counter import count_message_tokens, count_tokens

        settings = get_settings()
        max_tokens = settings.max_context_tokens
        trigger_tokens = settings.summarization_trigger_tokens
        window = settings.context_window_messages

        # Take the last N messages
        recent_messages = session.messages[-window:]

        # Filter to USER and ASSISTANT
        filtered = [
            {"role": m.role.value, "content": m.content}
            for m in recent_messages
            if m.role in (MessageRole.USER, MessageRole.ASSISTANT)
        ]

        # Check token count and truncate if needed
        token_count = count_message_tokens(filtered)

        if token_count > max_tokens:
            logger.info(
                "Context exceeds token budget (%d > %d), applying truncation",
                token_count, max_tokens,
            )
            # Keep system-like messages (first few if they appear after truncation)
            while filtered and count_message_tokens(filtered) > max_tokens and len(filtered) > 2:
                # If over the trigger threshold, summarize the first segment
                if count_message_tokens(filtered) > trigger_tokens and len(filtered) >= 6:
                    oldest = filtered[:4]
                    # Mark for summarization (next call to manage_context)
                    filtered = filtered[4:]
                else:
                    filtered.pop(0)

        context_parts = [f"{m['role']}: {m['content']}" for m in filtered]

        # Inject summary if available
        if session.context.get("summary"):
            context_parts.insert(0, f"[Previous conversation summary: {session.context['summary']}]")

        result = "\n".join(context_parts)
        logger.debug("Context built: %d messages, ~%d tokens", len(filtered), count_tokens(result))
        return result

    def _build_analysis_prompt(
        self,
        user_message: str,
        files: Optional[list[tuple[str, bytes]]],
        context: str,
    ) -> str:
        """Build the analysis prompt for the LLM."""
        file_info = ""
        if files:
            file_info = f"\n用户上传了 {len(files)} 个文件：\n"
            for fname, content in files:
                file_info += f"  - {fname} ({len(content)} bytes)\n"

        return f"""对话历史：
{context}

用户最新消息：
{user_message}
{file_info}

请分析用户的意图并制定行动计划。"""

    def _build_fix_prompt(
        self,
        session: ConversationSession,
        failed_action: AgentAction,
        error: Exception,
    ) -> str:
        """Build a prompt for error fixing."""
        return f"""之前的操作失败了：

操作类型：{failed_action.action_type}
操作描述：{failed_action.description}
错误类型：{type(error).__name__}
错误信息：{str(error)}

任务上下文：
{json.dumps(session.context, ensure_ascii=False, indent=2)}

请分析错误原因并提出修复方案。"""

    async def _generate_data_explanation(
        self,
        inventory: Any,
        parameters: dict[str, Any],
    ) -> str:
        """Generate explanation of data structure using LLM."""
        # Simplified for now
        return "数据解释功能正在实现中..."
