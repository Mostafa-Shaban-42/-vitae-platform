"""Add discovery metadata to doctors."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("doctors", sa.Column("gender", sa.String(length=10), nullable=True))
    op.add_column("doctors", sa.Column("rating", sa.Numeric(2, 1), nullable=True))
    op.add_column("doctors", sa.Column("review_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column(
        "doctors",
        sa.Column(
            "insurance_companies",
            postgresql.ARRAY(sa.String(length=64)),
            server_default=sa.text("'{}'::varchar[]"),
            nullable=False,
        ),
    )
    op.create_check_constraint("doctor_gender_valid", "doctors", "gender IS NULL OR gender IN ('male', 'female')")
    op.create_check_constraint("doctor_rating_range", "doctors", "rating IS NULL OR rating BETWEEN 0 AND 5")
    op.create_check_constraint("doctor_review_count_nonnegative", "doctors", "review_count >= 0")


def downgrade() -> None:
    op.drop_constraint("doctor_review_count_nonnegative", "doctors", type_="check")
    op.drop_constraint("doctor_rating_range", "doctors", type_="check")
    op.drop_constraint("doctor_gender_valid", "doctors", type_="check")
    op.drop_column("doctors", "insurance_companies")
    op.drop_column("doctors", "review_count")
    op.drop_column("doctors", "rating")
    op.drop_column("doctors", "gender")