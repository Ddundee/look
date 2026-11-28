"""recurrence rule skipped dates

Revision ID: 0012_recurrence_skipped_dates
Revises: 0011_unique_recurring_occurrence
Create Date: 2026-11-28

Deleting one occurrence of a recurring task removed its row, and the next
Today load materialized it again. The rule now remembers the deleted days
(ISO date strings) and skips them.

Additive; downgrade drops the column (deleted occurrences would reappear).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0012_recurrence_skipped_dates'
down_revision: Union[str, Sequence[str], None] = '0011_unique_recurring_occurrence'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('recurrence_rules') as batch:
        batch.add_column(sa.Column('skipped_dates', sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('recurrence_rules') as batch:
        batch.drop_column('skipped_dates')
