"""Add tenant RLS isolation to audit_logs."""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON audit_logs
        USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
               OR current_setting('app.bypass_rls', true) = 'on')
        WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid
                    OR current_setting('app.bypass_rls', true) = 'on')
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON audit_logs")
    op.execute("ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY")
