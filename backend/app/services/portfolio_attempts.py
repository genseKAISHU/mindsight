"""经历对话的尝试记录，随用户消息备份，和正式回答分开保存。"""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.llm import ChatConfig, choice_config, read_chat_config
from app.models import Conversation, Message
from app.models.portfolio import Portfolio
from app.schemas.chat import AttemptContext, AttemptOut, AttemptSource, RetryConfirmation, RetryIn, RetryOut, stored_model_choice

KEY = "portfolio_attempt_v1"
ACTIVE = {"pending", "running"}
PENDING_LIMIT = timedelta(seconds=60)
RUN_LIMIT = timedelta(minutes=10)

ERRORS = {
    "review_format": "模型返回的对照项格式无效",
    "review_reference": "对照项引用了未读来源或行段",
    "review_roles": "结论缺少主材料或对照材料的出处",
    "local_required": "会话附件仅支持本机模型，请切换设置后重试",
    "model_timeout": "模型服务响应超时",
    "model_runner_stopped": "Ollama 推理进程意外退出",
    "no_sources_selected": "模型未能选出有效来源，请检查模型工具能力后重试",
    "too_many_named_sources": "单次最多核对四份材料，请分开提问",
    "invalid_references": "回答引用缺失或超出本轮已读范围",
    "empty_answer": "模型返回空答案",
    "archive_missing": "经历档案不存在",
    "context_changed": "档案版本或模型在执行前已变化，请核对后重试",
    "model_error": "模型服务不可用，请检查模型服务或网络连接",
    "internal_error": "处理这次提问时出错，请重试",
}


def _now():
    return datetime.now(timezone.utc)


def _records(items):
    records = []
    for item in items or []:
        if isinstance(item, dict) and KEY in item:
            try:
                records.append(AttemptOut.model_validate(item[KEY]))
            except ValidationError:
                continue
    return records


def _stored(items, records):
    other = [item for item in items or [] if not isinstance(item, dict) or KEY not in item]
    return other + [{KEY: record.model_dump(mode="json")} for record in records]


def _interrupt(attempt, reason, finished_at=None):
    attempt.status = "interrupted"
    attempt.error_code = "interrupted"
    attempt.detail = reason
    attempt.finished_at = finished_at or _now()


def _expired_at(attempt):
    if attempt.status not in ACTIVE:
        return None
    started = attempt.started_at or attempt.created_at
    limit = RUN_LIMIT if attempt.status == "running" else PENDING_LIMIT
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    deadline = started + limit
    return deadline if _now() >= deadline else None


def attempts_for(message):
    """历史查询只读；过期状态在下一次写入时一并落库。"""
    records = _records(message.citations) if message.role == "user" else []
    for attempt in records:
        if expired_at := _expired_at(attempt):
            _interrupt(attempt, "执行连接已失效，可以手动重试", expired_at)
    return records


def materials_for(message):
    return next((item["chat_materials_v1"] for item in message.citations or []
                 if isinstance(item, dict) and "chat_materials_v1" in item), None)


def task_for(message):
    return next((i.get("task") for i in message.citations or [] if isinstance(i, dict) and "chat_materials_v1" in i), None)


def public_citations(message):
    if message.role != "user" or not message.citations:
        return message.citations
    return [item for item in message.citations if not isinstance(item, dict) or
            not {KEY, "chat_materials_v1", "tool_mode", "run_trace_v1", "local_model", "stdio_grants"}.intersection(item)] or None


def stop_restored_attempts(citations):
    """运行权属于原实例，恢复历史从来不恢复执行权。"""
    records = _records(citations)
    active = [attempt for attempt in records if attempt.status in ACTIVE]
    if not active:
        return citations
    for attempt in active:
        _interrupt(attempt, "备份中的执行已中断，可以手动重试")
    return _stored(citations, records)


def _latest(db, conversation_id):
    return db.scalar(select(Message).where(Message.conversation_id == conversation_id)
                     .order_by(Message.id.desc()).limit(1).with_for_update().execution_options(populate_existing=True))


def _context(doc, model):
    return AttemptContext(archive_revision=doc.revision if doc else 0, provider=model.provider, model=model.model,
                          endpoint_id=sha256(model.base_url.rstrip("/").encode()).hexdigest())


def _pending(context, number):
    return AttemptOut(id=uuid4(), number=number, context=context, status="pending",
                      stage="queued", created_at=_now())


def _message_context(doc, message):
    choice = stored_model_choice(message)
    return _context(doc, choice_config(choice) if choice else read_chat_config())


def queue_first(db: Session, conversation: Conversation, message: Message):
    """提问与首轮排队一起提交；调用方已持有会话锁。"""
    scoped = materials_for(message) is not None
    doc = db.get(Portfolio, conversation.portfolio_id) if conversation.portfolio_id and not scoped else None
    if doc is None and not scoped:
        raise HTTPException(404, "经历档案不存在")
    previous = _latest(db, conversation.id)
    if previous and previous.role == "user":
        records = attempts_for(previous)
        if records and records[-1].status in ACTIVE:
            _interrupt(records[-1], "会话已提交下一条提问")
            previous.citations = _stored(previous.citations, records)
    attempt = _pending(_message_context(doc, message), 1)
    message.citations = _stored(message.citations, [attempt])
    return attempt.id


def retry(db: Session, conversation_id: int, question_id: int, payload: RetryIn):
    conversation = db.get(Conversation, conversation_id, with_for_update=True)
    if not conversation:
        raise HTTPException(404, "经历会话不存在")
    message = db.get(Message, question_id)
    if not message or message.conversation_id != conversation_id or message.role != "user":
        raise HTTPException(404, "找不到这条经历提问")
    scoped = materials_for(message) is not None
    if not conversation.portfolio_id and not scoped:
        raise HTTPException(409, "普通提问没有材料尝试记录")
    if _latest(db, conversation_id).id != question_id:
        raise HTTPException(409, "只能重试会话最后一条未成功的提问")
    attempts = attempts_for(message)
    previous = attempts[-1] if attempts else None
    previous_id = previous.id if previous else None
    if previous_id != payload.previous_attempt_id:
        raise HTTPException(409, "已有更新的尝试，请查看最新记录")
    if previous and previous.status not in {"failed", "interrupted"}:
        raise HTTPException(409, "该提问已有进行中的尝试或已完成")
    doc = db.get(Portfolio, conversation.portfolio_id) if conversation.portfolio_id and not scoped else None
    if not doc and not scoped:
        raise HTTPException(404, "经历档案不存在")
    current = _message_context(doc, message)
    expected = payload.confirmed_context or (previous.context if previous else None)
    if expected is not None and current != expected:
        return RetryOut(confirmation=RetryConfirmation(previous=expected, current=current))
    attempt = _pending(current, len(attempts) + 1)
    message.citations = _stored(message.citations, [*attempts, attempt])
    db.commit()
    return RetryOut(attempt_id=attempt.id)


def claim(conversation_id: int, question_id: int, requested: UUID | None, model: ChatConfig):
    """只有待执行的指定尝试可进入模型，重复连接只读现有结果。"""
    with SessionLocal() as db:
        conversation = db.get(Conversation, conversation_id, with_for_update=True)
        if not conversation:
            return None, None
        message = _latest(db, conversation_id)
        if not message or message.id != question_id or message.role != "user":
            return None, None
        attempts = attempts_for(message)
        if not attempts:
            return None, None
        attempt = attempts[-1]
        if (requested is None and attempt.number != 1) or (requested is not None and requested != attempt.id):
            return None, None
        if attempt.status != "pending":
            return attempt, None
        scoped = materials_for(message) is not None
        doc = db.get(Portfolio, conversation.portfolio_id) if conversation.portfolio_id and not scoped else None
        if (doc is None and not scoped) or attempt.context != _context(doc, model):
            attempt.status = "failed"
            attempt.error_code = "archive_missing" if doc is None and not scoped else "context_changed"
            attempt.detail = ERRORS[attempt.error_code]
            attempt.finished_at = _now()
        else:
            attempt.status = "running"
            attempt.stage = "selection"
            attempt.started_at = _now()
        archive = None
        if attempt.status == "running":
            archive = ("本轮材料", materials_for(message), 0) if scoped else (doc.title, doc.entries, doc.revision)
        message.citations = _stored(message.citations, attempts)
        db.commit()
        return attempt, archive


def _running(db, conversation_id, question_id, attempt_id):
    conversation = db.get(Conversation, conversation_id, with_for_update=True)
    if not conversation:
        return None, []
    message = _latest(db, conversation_id)
    if not message or message.id != question_id:
        return None, []
    attempts = attempts_for(message)
    if not attempts or attempts[-1].id != attempt_id or attempts[-1].status != "running":
        return None, []
    return message, attempts


def stop(db, conversation_id, question_id, attempt_id):
    conversation = db.get(Conversation, conversation_id, with_for_update=True)
    message = db.get(Message, question_id)
    if not conversation or not message or message.conversation_id != conversation_id:
        raise HTTPException(404, "找不到这次提问")
    records = attempts_for(message)
    if not records or records[-1].id != attempt_id:
        raise HTTPException(409, "请查看最新尝试")
    attempt = records[-1]
    if attempt.status in ACTIVE:
        _interrupt(attempt, "用户已停止；在途模型请求可能仍在结束，后续结果不再写入")
        message.citations = _stored(message.citations, records)
        db.commit()
    return {"status": attempt.status}


def checkpoint(conversation_id, question_id, attempt_id, stage, sources, *, evidence_check=None, event=None):
    with SessionLocal() as db:
        message, attempts = _running(db, conversation_id, question_id, attempt_id)
        if not message:
            return False
        attempts[-1].stage = stage
        attempts[-1].sources = [AttemptSource.model_validate(source) for source in sources]
        if event:
            attempts[-1].events.append(event)
        if evidence_check is not None:
            attempts[-1].evidence_check = evidence_check
        message.citations = _stored(message.citations, attempts)
        db.commit()
        return True


def finish(conversation_id, question_id, attempt_id, *, answer=None, error_code=None, draft=None):
    """最终状态和有效回答一起提交，已终止或失效的执行不能再写入。"""
    with SessionLocal() as db:
        message, attempts = _running(db, conversation_id, question_id, attempt_id)
        if not message:
            return None
        attempt = attempts[-1]
        if answer is not None:
            reply = Message(conversation_id=conversation_id, role="assistant", content=answer,
                            citations=[source.model_dump(mode="json") for source in attempt.sources])
            db.add(reply)
            db.flush()
            if draft is not None:
                attempt.draft = draft
                attempt.events.append("复盘草稿已生成")
            attempt.answer_id = reply.id
            attempt.status = "succeeded"
        elif error_code is None:
            _interrupt(attempt, "回答连接已中断，可以手动重试")
        else:
            attempt.status = "failed"
            attempt.error_code = error_code if error_code in ERRORS else "model_error"
            attempt.detail = ERRORS[attempt.error_code]
        attempt.finished_at = _now()
        message.citations = _stored(message.citations, attempts)
        db.commit()
        return attempt
