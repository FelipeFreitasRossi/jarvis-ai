"""Persistência de conversas (memória de curto prazo) e auditoria.

A memória de longo prazo (preferências, projetos, rotinas) é a Etapa 6.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import desc, select

from app.database.db import session_scope
from app.models.entities import ActionLog, Conversation, Message
from app.security.redact import redact, redact_text


def create_conversation(title: str = "Nova conversa") -> int:
    with session_scope() as s:
        conv = Conversation(title=title[:200])
        s.add(conv)
        s.flush()
        return conv.id


def ensure_conversation(conversation_id: int | None, first_text: str) -> int:
    if conversation_id is not None:
        with session_scope() as s:
            if s.get(Conversation, conversation_id) is not None:
                return conversation_id
    title = first_text.strip().replace("\n", " ")[:60] or "Nova conversa"
    return create_conversation(title)


def add_message(conversation_id: int, role: str, content: str, source: str = "text", meta: dict | None = None) -> dict[str, Any]:
    # Segredos nunca entram no histórico persistido.
    clean = redact_text(content)
    with session_scope() as s:
        msg = Message(conversation_id=conversation_id, role=role, content=clean, source=source, meta=redact(meta) if meta else None)
        s.add(msg)
        conv = s.get(Conversation, conversation_id)
        if conv is not None:
            conv.updated_at = msg.created_at if msg.created_at else conv.updated_at
        s.flush()
        return _msg_dict(msg)


def recent_messages(conversation_id: int, limit: int) -> list[dict[str, Any]]:
    with session_scope() as s:
        rows = s.execute(
            select(Message).where(Message.conversation_id == conversation_id).order_by(desc(Message.id)).limit(limit)
        ).scalars().all()
        return [_msg_dict(m) for m in reversed(rows)]


def list_conversations(limit: int = 50) -> list[dict[str, Any]]:
    with session_scope() as s:
        rows = s.execute(select(Conversation).order_by(desc(Conversation.updated_at)).limit(limit)).scalars().all()
        return [
            {"id": c.id, "title": c.title, "created_at": c.created_at.isoformat(), "updated_at": c.updated_at.isoformat()}
            for c in rows
        ]


def delete_conversation(conversation_id: int) -> bool:
    with session_scope() as s:
        conv = s.get(Conversation, conversation_id)
        if conv is None:
            return False
        s.delete(conv)
        return True


def write_audit(entry: dict[str, Any]) -> None:
    with session_scope() as s:
        s.add(ActionLog(**entry))


def list_audit(limit: int = 100) -> list[dict[str, Any]]:
    with session_scope() as s:
        rows = s.execute(select(ActionLog).order_by(desc(ActionLog.id)).limit(limit)).scalars().all()
        return [
            {
                "id": r.id, "tool": r.tool, "agent": r.agent, "level": r.level, "arguments": r.arguments,
                "status": r.status, "result_summary": r.result_summary, "duration_ms": r.duration_ms,
                "conversation_id": r.conversation_id, "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]


def _msg_dict(m: Message) -> dict[str, Any]:
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "role": m.role,
        "content": m.content,
        "source": m.source,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }
