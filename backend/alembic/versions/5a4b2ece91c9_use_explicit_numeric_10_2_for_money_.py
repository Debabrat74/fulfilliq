"""use explicit Numeric(10,2) for money columns

Revision ID: 5a4b2ece91c9
Revises: 5f36dc548555
Create Date: 2026-12-13 21:56:09.542098

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5a4b2ece91c9'
down_revision: Union[str, None] = '5f36dc548555'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Intentionally empty. SQLite has no real distinction between NUMERIC
    # and NUMERIC(10, 2) at the storage level -- both end up stored as
    # floating-point REAL under SQLite's type-affinity rules, so there is
    # no actual column definition to change on disk. The fix this revision
    # records is purely in the SQLAlchemy model layer: declaring scale=2
    # tells SQLAlchemy to round a value to 2 decimal places when reading
    # it back from the database, which is what eliminates floating-point
    # noise like "4.9900000000" showing up instead of "4.99" -- not a DDL
    # change. This revision exists so the migration history still reflects
    # that the models changed at this point.
    pass


def downgrade() -> None:
    pass
