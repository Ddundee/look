"""recurrence occurrence claims

Revision ID: 0012_recurrence_occurrences
Revises: 0011_unique_recurring_occurrence
Create Date: 2026-11-28

Deleting one occurrence of a recurring task removed its row, and the next
Today load materialized it again. Now every materialized occurrence also
gets a recurrence_occurrences row keyed on (rule_id, occurrence_date) that
is never removed; deleting the task only sets `deleted`. Materializing
skips claimed days, and a request racing on stale state hits the primary
key and rolls back.

Upgrade backfills a claim for every existing occurrence. Downgrade drops
the table (deleted occurrences would reappear).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


revision: str = '0012_recurrence_occurrences'
down_revision: Union[str, Sequence[str], None] = '0011_unique_recurring_occurrence'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('recurrence_occurrences',
    sa.Column('rule_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('occurrence_date', sa.Date(), nullable=False),
    sa.Column('deleted', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['rule_id'], ['recurrence_rules.id'], ),
    sa.PrimaryKeyConstraint('rule_id', 'occurrence_date')
    )
    # 0011 left at most one task per (rule, day), so this can't collide.
    op.execute(
        "INSERT INTO recurrence_occurrences (rule_id, occurrence_date, deleted, created_at) "
        "SELECT recurrence_rule_id, occurrence_date, false, created_at FROM tasks "
        "WHERE recurrence_rule_id IS NOT NULL AND occurrence_date IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_table('recurrence_occurrences')
