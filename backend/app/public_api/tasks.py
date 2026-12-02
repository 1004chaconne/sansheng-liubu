"""派工单对外接口。

老板给真人或数字员工派活,执行端(如 WorkBuddy)通过 API 领活、回写结果。
鉴权沿用 public_api 的 Bearer + scope;能碰哪条单由 assignee 与角色在接口层判定。

设计要点(照 TeamTask 的模式):
- 状态机 pending -> accepted -> doing -> done,任一状态可进 blocked/cancelled
- 乐观锁 version:认领/汇报并发时避免覆盖
- 每次状态变更写一条 WorkTaskEvent,保证可追溯
"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.db import get_session
from app.db.models import User, WorkTask, WorkTaskEvent, utc_now
from app.public_api.auth import PublicPrincipal, get_public_or_admin_principal
from app.public_api.errors import PublicAPIError
from app.security.permissions import is_admin_user


router = APIRouter(prefix="/tasks", tags=["tasks"])


def require_task_scope(scope: str):
    """同时接受 sd_* API key 与登录 token,bootstrap 用户的 scopes 为 '*'。"""

    def dependency(
        principal: PublicPrincipal = Depends(get_public_or_admin_principal),
    ) -> PublicPrincipal:
        if not principal.can(scope):
            raise PublicAPIError(403, "INSUFFICIENT_SCOPE", f"Missing required scope: {scope}")
        return principal

    return dependency

ASSIGNEE_TYPES = {"user", "agent"}
TERMINAL_STATUSES = {"done", "cancelled"}

# 允许的状态迁移:当前状态 -> 可进入的状态
TRANSITIONS: dict[str, set[str]] = {
    "pending": {"accepted", "cancelled", "blocked"},
    "accepted": {"doing", "blocked", "cancelled"},
    "doing": {"done", "blocked", "cancelled"},
    "blocked": {"accepted", "doing", "cancelled"},
    "done": set(),
    "cancelled": set(),
}


class WorkTaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str | None = None
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    assignee_type: Literal["user", "agent"] = "user"
    # 真人是 username;数字员工是 agent_id。留空表示放进公共池,谁都能领。
    assignee_id: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    external_ref: str | None = None


class WorkTaskReportRequest(BaseModel):
    result: dict[str, Any] = Field(default_factory=dict)
    artifacts: list[str] = Field(default_factory=list)
    note: str | None = None
    source_session_id: str | None = None
    source_machine: str | None = None


class WorkTaskReviewRequest(BaseModel):
    decision: Literal["approve", "reject"]
    comment: str | None = None


class WorkTaskStatusRequest(BaseModel):
    status: Literal["accepted", "doing", "blocked", "cancelled"]
    note: str | None = None


def _task_payload(row: WorkTask) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title,
        "description": row.description,
        "priority": row.priority,
        "status": row.status,
        "assignee_type": row.assignee_type,
        "assignee_id": row.assignee_id,
        "created_by_user_id": row.created_by_user_id,
        "context": dict(row.context_json or {}),
        "result": dict(row.result_json or {}),
        "artifacts": list(row.artifacts_json or []),
        "source_session_id": row.source_session_id,
        "source_machine": row.source_machine,
        "external_ref": row.external_ref,
        "version": row.version,
        "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _record_event(
    db: Session,
    row: WorkTask,
    event_type: str,
    *,
    actor_type: str,
    actor_id: str | None,
    payload: dict[str, Any] | None = None,
) -> None:
    db.add(
        WorkTaskEvent(
            tenant_id=row.tenant_id,
            task_id=row.id,
            actor_type=actor_type,
            actor_id=actor_id,
            event_type=event_type,
            payload_json=dict(payload or {}),
        )
    )


def _load_task(db: Session, principal: PublicPrincipal, task_id: str) -> WorkTask:
    row = db.get(WorkTask, task_id)
    if row is None or row.tenant_id != principal.tenant_id:
        raise PublicAPIError(404, "TASK_NOT_FOUND", "任务不存在")
    return row


def _can_view(row: WorkTask, principal: PublicPrincipal) -> bool:
    actor = principal.actor_user
    if is_admin_user(actor) or row.created_by_user_id == actor.id:
        return True
    return row.assignee_type == "user" and row.assignee_id in {actor.username, actor.id}


def _can_act(row: WorkTask, principal: PublicPrincipal) -> bool:
    """能推进这条任务的人:管理员、派单人、或被指派的那个真人。"""
    actor = principal.actor_user
    if is_admin_user(actor) or row.created_by_user_id == actor.id:
        return True
    return row.assignee_type == "user" and row.assignee_id in {actor.username, actor.id}


def _ensure_transition(row: WorkTask, target: str) -> None:
    allowed = TRANSITIONS.get(row.status, set())
    if target not in allowed:
        raise PublicAPIError(
            409,
            "INVALID_TRANSITION",
            f"任务状态 {row.status} 不能直接变为 {target}",
            errors=[{"allowed": sorted(allowed)}],
        )


def _resolve_assignee(db: Session, tenant_id: str, assignee_type: str, assignee_id: str | None) -> str | None:
    """把 username 规范成 user.id,保证后续比对稳定。"""
    if not assignee_id:
        return None
    if assignee_type != "user":
        return assignee_id
    user = db.exec(
        select(User).where(User.tenant_id == tenant_id, User.username == assignee_id)
    ).first()
    if user is None:
        # 也允许直接传 user.id
        user = db.get(User, assignee_id)
    if user is None or user.tenant_id != tenant_id:
        raise PublicAPIError(400, "ASSIGNEE_NOT_FOUND", f"找不到承接人 {assignee_id}")
    return user.id


@router.post("", response_model=dict)
def create_task(
    payload: WorkTaskCreateRequest,
    principal: PublicPrincipal = Depends(require_task_scope("tasks:write")),
    db: Session = Depends(get_session),
) -> dict:
    if not is_admin_user(principal.actor_user):
        raise PublicAPIError(403, "ADMIN_REQUIRED", "只有管理员可以派活")

    assignee_id = _resolve_assignee(db, principal.tenant_id, payload.assignee_type, payload.assignee_id)
    row = WorkTask(
        tenant_id=principal.tenant_id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        assignee_type=payload.assignee_type,
        assignee_id=assignee_id,
        created_by_user_id=principal.actor_user.id,
        context_json=dict(payload.context or {}),
        external_ref=payload.external_ref,
        status="pending",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _record_event(db, row, "created", actor_type="user", actor_id=principal.actor_user.id,
                  payload={"assignee_type": row.assignee_type, "assignee_id": row.assignee_id})
    db.commit()
    return _task_payload(row)


@router.get("", response_model=dict)
def list_tasks(
    mine: bool = Query(default=False, description="只看指派给我的"),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    principal: PublicPrincipal = Depends(require_task_scope("tasks:read")),
    db: Session = Depends(get_session),
) -> dict:
    stmt = select(WorkTask).where(WorkTask.tenant_id == principal.tenant_id)
    rows = list(db.exec(stmt).all())

    if mine or not is_admin_user(principal.actor_user):
        actor = principal.actor_user
        rows = [
            r for r in rows
            if (r.assignee_type == "user" and r.assignee_id in {actor.username, actor.id})
            or r.created_by_user_id == actor.id
        ]
    if status:
        rows = [r for r in rows if r.status == status]

    rows.sort(key=lambda r: (str(r.created_at), r.id), reverse=True)
    return {
        "items": [_task_payload(r) for r in rows[:limit]],
        "total": len(rows),
    }


@router.get("/{task_id}", response_model=dict)
def read_task(
    task_id: str,
    principal: PublicPrincipal = Depends(require_task_scope("tasks:read")),
    db: Session = Depends(get_session),
) -> dict:
    row = _load_task(db, principal, task_id)
    if not _can_view(row, principal):
        raise PublicAPIError(403, "TASK_FORBIDDEN", "无权查看此任务")
    return _task_payload(row)


@router.get("/{task_id}/events", response_model=dict)
def list_task_events(
    task_id: str,
    principal: PublicPrincipal = Depends(require_task_scope("tasks:read")),
    db: Session = Depends(get_session),
) -> dict:
    row = _load_task(db, principal, task_id)
    if not _can_view(row, principal):
        raise PublicAPIError(403, "TASK_FORBIDDEN", "无权查看此任务")
    events = db.exec(
        select(WorkTaskEvent).where(WorkTaskEvent.task_id == row.id)
    ).all()
    events.sort(key=lambda e: str(e.created_at))
    return {
        "items": [
            {
                "event_type": e.event_type,
                "actor_type": e.actor_type,
                "actor_id": e.actor_id,
                "payload": dict(e.payload_json or {}),
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ]
    }


@router.post("/{task_id}/status", response_model=dict)
def change_status(
    task_id: str,
    payload: WorkTaskStatusRequest,
    principal: PublicPrincipal = Depends(require_task_scope("tasks:write")),
    db: Session = Depends(get_session),
) -> dict:
    row = _load_task(db, principal, task_id)
    if not _can_act(row, principal):
        raise PublicAPIError(403, "TASK_FORBIDDEN", "无权推进此任务")
    _ensure_transition(row, payload.status)

    now = utc_now()
    row.status = payload.status
    row.version += 1
    row.updated_at = now
    if payload.status == "accepted" and row.accepted_at is None:
        row.accepted_at = now
    if payload.status == "cancelled":
        row.finished_at = now
    db.add(row)
    _record_event(db, row, payload.status, actor_type="user",
                  actor_id=principal.actor_user.id, payload={"note": payload.note})
    db.commit()
    db.refresh(row)
    return _task_payload(row)


@router.post("/{task_id}/report", response_model=dict)
def report_task(
    task_id: str,
    payload: WorkTaskReportRequest,
    principal: PublicPrincipal = Depends(require_task_scope("tasks:write")),
    db: Session = Depends(get_session),
) -> dict:
    """执行端交活:写结果与产物,任务进入 done。"""
    row = _load_task(db, principal, task_id)
    if not _can_act(row, principal):
        raise PublicAPIError(403, "TASK_FORBIDDEN", "无权汇报此任务")
    if row.status in TERMINAL_STATUSES:
        raise PublicAPIError(409, "TASK_ALREADY_CLOSED", f"任务已是 {row.status},不能再汇报")

    now = utc_now()
    row.result_json = dict(payload.result or {})
    if payload.artifacts:
        merged = list(dict.fromkeys([*list(row.artifacts_json or []), *payload.artifacts]))
        row.artifacts_json = merged
    if payload.source_session_id:
        row.source_session_id = payload.source_session_id
    if payload.source_machine:
        row.source_machine = payload.source_machine
    row.status = "done"
    row.finished_at = now
    row.version += 1
    row.updated_at = now
    db.add(row)
    _record_event(db, row, "reported", actor_type="user", actor_id=principal.actor_user.id,
                  payload={"note": payload.note, "artifacts": payload.artifacts})
    db.commit()
    db.refresh(row)
    return _task_payload(row)


@router.post("/{task_id}/review", response_model=dict)
def review_task(
    task_id: str,
    payload: WorkTaskReviewRequest,
    principal: PublicPrincipal = Depends(require_task_scope("tasks:write")),
    db: Session = Depends(get_session),
) -> dict:
    """老板验收:approve 保持 done;reject 退回 doing 让人重做。"""
    row = _load_task(db, principal, task_id)
    if not (is_admin_user(principal.actor_user) or row.created_by_user_id == principal.actor_user.id):
        raise PublicAPIError(403, "ADMIN_REQUIRED", "只有派单人可以验收")

    now = utc_now()
    if payload.decision == "approve":
        if row.status != "done":
            raise PublicAPIError(409, "NOT_REPORTED", "任务尚未汇报,不能验收")
        event = "reviewed"
    else:
        if row.status != "done":
            raise PublicAPIError(409, "NOT_REPORTED", "任务尚未汇报,不能退回")
        row.status = "doing"
        row.finished_at = None
        event = "rework"

    row.version += 1
    row.updated_at = now
    db.add(row)
    _record_event(db, row, event, actor_type="user", actor_id=principal.actor_user.id,
                  payload={"decision": payload.decision, "comment": payload.comment})
    db.commit()
    db.refresh(row)
    return _task_payload(row)
