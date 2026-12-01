"""merge idea tasks and filament catalogue price

Revision ID: merge_idea_tasks_catalogue_v1
Revises: filament_catalogue_price_v1, idea_tasks_v1
Create Date: 2026-11-30 23:02:09.586119

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'merge_idea_tasks_catalogue_v1'
down_revision: Union[str, Sequence[str], None] = ('filament_catalogue_price_v1', 'idea_tasks_v1')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
