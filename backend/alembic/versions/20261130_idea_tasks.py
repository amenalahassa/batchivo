"""Task backlog on an idea (feature 017).

Creates ``idea_tasks`` (tenant-scoped, forced row-level security) and turns every
non-archived idea entry whose text starts with « À faire » into an open task of its
idea. The entries are not changed. A task remembers the entry it came from
(``source_entry_id``, unique), so running the data step again creates nothing new.

Under forced RLS the migration role sees no tenant rows, so the data step sets
``app.current_tenant_id`` for each tenant in turn (PostgreSQL only).

Revision ID: idea_tasks_v1
Revises: preflight_review_carry_over_v1
Create Date: 2026-11-30
"""

import re
import uuid
from datetime import datetime, timezone
from typing import Optional

import sqlalchemy as sa
from alembic import op

revision = "idea_tasks_v1"
down_revision = "preflight_review_carry_over_v1"
branch_labels = None
depends_on = None

TABLE = "idea_tasks"
TENANT_MATCHES = "tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"
STATUSES = ("open", "in_progress", "done", "dropped")
# Copied from app.models.idea.IDEA_TASK_STEPS on purpose: a migration must not move
# when the application's list does.
STEPS = (
    "intent",
    "adopt",
    "clarify",
    "risk",
    "plan",
    "sketch",
    "animate",
    "concept",
    "design",
    "check",
    "slice",
    "simulate",
    "print",
    "test",
    "learn",
    "render",
    "ship",
)
TITLE_MAX = 200

_TODO = re.compile(
    r"^\s*[àa]\s+faire\b\s*(?:\((?P<tags>[^)]*)\))?\s*[:\-–—]?\s*(?P<rest>.*)\Z",
    re.IGNORECASE | re.DOTALL,
)


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


def parse_todo(body: Optional[str]) -> Optional[tuple[str, Optional[str]]]:
    """``(title, step)`` of a « À faire (step, …) : title » note, or None if it is not one.

    The step is the first comma-separated word in the parenthesis when it is a known
    Preflight step. The title is the first sentence of the first non-empty line after
    the prefix, whitespace collapsed, first letter capitalised, at most 200 characters
    (cut on a word, with "…"); "À faire" when there is none. The whole note stays the
    task's body.
    """
    if not body:
        return None
    match = _TODO.match(body)
    if match is None:
        return None
    step = None
    tags = match.group("tags")
    if tags:
        first = tags.split(",", 1)[0].strip().lower()
        if first in STEPS:
            step = first
    title = ""
    for line in match.group("rest").splitlines():
        line = " ".join(line.split())
        if line:
            title = line
            break
    return _short_title(title) or "À faire", step


_SENTENCE_END = re.compile(r"[.;!?](?=\s)")


def _short_title(line: str) -> str:
    """First sentence of ``line``, capitalised, at most 200 characters."""
    end = _SENTENCE_END.search(line)
    if end is not None:
        line = line[: end.start()]
    line = line.strip()
    if len(line) > TITLE_MAX:
        cut = line[: TITLE_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,;:—–-")
        line = cut + "…"
    return line[:1].upper() + line[1:]


def migrate_todo_entries(bind) -> int:
    """Create an open task for each « À faire » entry that has none yet; returns the count."""
    is_pg = bind.dialect.name == "postgresql"
    created = 0
    tenant_ids = [row[0] for row in bind.execute(sa.text("SELECT id FROM tenants"))]
    for tenant_id in tenant_ids:
        if is_pg:
            bind.execute(
                sa.text("SELECT set_config('app.current_tenant_id', :t, true)"),
                {"t": str(tenant_id)},
            )
        rows = bind.execute(
            sa.text(
                "SELECT e.id, e.idea_id, e.body, e.author_user_id, e.created_at"
                " FROM idea_entries e"
                " WHERE e.tenant_id = :t AND e.archived_at IS NULL AND e.body IS NOT NULL"
                " AND NOT EXISTS (SELECT 1 FROM idea_tasks t WHERE t.source_entry_id = e.id)"
                " ORDER BY e.created_at, e.id"
            ),
            {"t": tenant_id},
        ).all()
        now = datetime.now(timezone.utc)
        for entry_id, idea_id, body, author_id, created_at in rows:
            parsed = parse_todo(body)
            if parsed is None:
                continue
            title, step = parsed
            bind.execute(
                sa.text(
                    "INSERT INTO idea_tasks (id, tenant_id, idea_id, title, body, status, step,"
                    " source_entry_id, created_by_user_id, created_at, updated_at)"
                    " VALUES (:id, :tenant_id, :idea_id, :title, :body, 'open', :step,"
                    " :entry_id, :author_id, :created_at, :updated_at)"
                ),
                {
                    "id": uuid.uuid4(),
                    "tenant_id": tenant_id,
                    "idea_id": idea_id,
                    "title": title,
                    "body": body,
                    "step": step,
                    "entry_id": entry_id,
                    "author_id": author_id,
                    "created_at": created_at or now,
                    "updated_at": now,
                },
            )
            created += 1
    if is_pg:
        bind.execute(sa.text("SELECT set_config('app.current_tenant_id', '', true)"))
    return created


def upgrade() -> None:
    is_pg = op.get_bind().dialect.name == "postgresql"
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "idea_id",
            sa.Uuid(),
            sa.ForeignKey("ideas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(TITLE_MAX), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("status", sa.String(12), nullable=False, server_default="open"),
        sa.Column("step", sa.String(12), nullable=True),
        sa.Column(
            "review_item_id",
            sa.Uuid(),
            sa.ForeignKey("preflight_review_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "source_entry_id",
            sa.Uuid(),
            sa.ForeignKey("idea_entries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_by_user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("length(trim(title)) BETWEEN 1 AND 200", name="ck_idea_tasks_title"),
        sa.CheckConstraint(f"status IN ({_in(STATUSES)})", name="ck_idea_tasks_status"),
        sa.CheckConstraint(f"step IS NULL OR step IN ({_in(STEPS)})", name="ck_idea_tasks_step"),
    )
    op.create_index("ix_idea_tasks_tenant_id", TABLE, ["tenant_id"])
    op.create_index("ix_idea_tasks_idea_status", TABLE, ["idea_id", "status"])
    op.create_index("ix_idea_tasks_review_item_id", TABLE, ["review_item_id"])
    op.create_index("uq_idea_tasks_source_entry", TABLE, ["source_entry_id"], unique=True)
    if is_pg:
        op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {TABLE}_tenant_isolation ON {TABLE} "
            f"USING ({TENANT_MATCHES}) WITH CHECK ({TENANT_MATCHES})"
        )
    migrate_todo_entries(op.get_bind())


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(f"DROP POLICY IF EXISTS {TABLE}_tenant_isolation ON {TABLE}")
    op.drop_table(TABLE)
