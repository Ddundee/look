"""recurrence skips

Revision ID: 0012_recurrence_skipped_dates
Revises: 0011_unique_recurring_occurrence
Create Date: 2026-11-28

Deleting one occurrence of a recurring task removed its row, and the next
Today load materialized it again. A recurrence_skips row per (rule, day)
now records deleted occurrences, and materializing skips them. Rows rather
than a list on the rule, so concurrent deletions can't overwrite each other.

Additive; downgrade drops the table (deleted occurrences would reappear).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


revision: str = '0012_recurrence_skipped_dates'
down_revision: Union[str, Sequence[str], None] = '0011_unique_recurring_occurrence'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('recurrence_skips',
    sa.Column('rule_id', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
    sa.Column('skip_date', sa.Date(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.ForeignKeyConstraint(['rule_id'], ['recurrence_rules.id'], ),
    sa.PrimaryKeyConstraint('rule_id', 'skip_date')
    )


def downgrade() -> None:
    op.drop_table('recurrence_skips')
