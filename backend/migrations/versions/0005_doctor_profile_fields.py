"""Add education and experience details to doctor profiles."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "doctors",
        sa.Column(
            "education",
            postgresql.ARRAY(sa.String(length=250)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
    )
    op.add_column("doctors", sa.Column("experience_years", sa.SmallInteger(), nullable=True))
    op.create_check_constraint(
        "doctor_experience_range", "doctors", "experience_years IS NULL OR experience_years BETWEEN 0 AND 80"
    )


def downgrade() -> None:
    op.drop_constraint("doctor_experience_range", "doctors", type_="check")
    op.drop_column("doctors", "experience_years")
    op.drop_column("doctors", "education")