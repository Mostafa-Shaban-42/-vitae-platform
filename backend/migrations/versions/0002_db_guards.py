"""DB-level guarantees: append-only ledgers, tamper-evident audit hash chain, tenant RLS.

Revision ID: 0002
Revises: 0001

Application contract for RLS (set per transaction, e.g. in the request dependency):
    SELECT set_config('app.current_org_id', '<uuid>', true);
Background workers/system jobs that legitimately span tenants set:
    SELECT set_config('app.bypass_rls', 'on', true);
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

APPEND_ONLY = ("audit_logs", "medical_record_access_logs", "ai_call_logs", "appointment_status_history")

TENANT_TABLES = (
    "audit_logs",
    "branches", "specialties", "branch_specialties", "patients", "patient_consents", "doctors", "doctor_schedules",
    "schedule_exceptions", "appointments", "appointment_status_history", "waitlist_entries", "waitlist_offers",
    "medical_record_access_logs", "ai_insights", "allergies", "chronic_conditions", "patient_medications", "visits",
    "diagnoses", "medical_documents", "lab_results", "prescriptions", "prescription_items", "timeline_events",
    "invoices", "invoice_items", "payments", "refunds", "daily_branch_metrics", "ai_call_logs", "notifications",
)

_TENANT_PREDICATE = (
    "(organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid "
    "OR current_setting('app.bypass_rls', true) = 'on')"
)


def upgrade() -> None:
    # ── append-only enforcement ──
    op.execute(
        """
        CREATE OR REPLACE FUNCTION vitae_forbid_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'table % is append-only (% blocked)', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END $$;
        """
    )
    for t in APPEND_ONLY:
        op.execute(f"CREATE TRIGGER trg_{t}_no_update BEFORE UPDATE OR DELETE ON {t} FOR EACH ROW EXECUTE FUNCTION vitae_forbid_mutation()")
        op.execute(f"CREATE TRIGGER trg_{t}_no_truncate BEFORE TRUNCATE ON {t} FOR EACH STATEMENT EXECUTE FUNCTION vitae_forbid_mutation()")

    # ── audit hash chain (per tenant; NULL org ⇒ platform chain) ──
    op.execute(
        """
        CREATE OR REPLACE FUNCTION vitae_audit_chain() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            v_prev text;
            v_key  uuid := COALESCE(NEW.organization_id, '00000000-0000-0000-0000-000000000000'::uuid);
        BEGIN
            -- serialise writers of the same chain so prev_hash is race-free
            PERFORM pg_advisory_xact_lock(hashtextextended('vitae_audit:' || v_key::text, 0));
            SELECT row_hash INTO v_prev FROM audit_logs WHERE chain_key = v_key ORDER BY seq DESC LIMIT 1;
            NEW.chain_key := v_key;
            NEW.prev_hash := v_prev;
            NEW.row_hash := encode(sha256(convert_to(
                concat_ws('|',
                    COALESCE(v_prev, 'GENESIS'), NEW.seq::text, NEW.id::text,
                    to_char(NEW.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
                    v_key::text, NEW.category, NEW.action, NEW.actor_type,
                    COALESCE(NEW.actor_user_id::text, ''), COALESCE(NEW.resource_type, ''),
                    COALESCE(NEW.resource_id::text, ''), COALESCE(NEW.patient_id::text, ''),
                    COALESCE(NEW.before_state::text, ''), COALESCE(NEW.after_state::text, ''),
                    NEW.success::text),
                'UTF8')), 'hex');
            RETURN NEW;
        END $$;
        """
    )
    op.execute("CREATE TRIGGER trg_audit_logs_chain BEFORE INSERT ON audit_logs FOR EACH ROW EXECUTE FUNCTION vitae_audit_chain()")

    # Verification helper: returns first seq whose hash/link no longer matches (NULL = chain intact).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION vitae_audit_verify(p_org uuid) RETURNS bigint LANGUAGE plpgsql STABLE AS $$
        DECLARE
            r record;
            v_prev text := NULL;
            v_key uuid := COALESCE(p_org, '00000000-0000-0000-0000-000000000000'::uuid);
            v_calc text;
        BEGIN
            FOR r IN SELECT * FROM audit_logs WHERE chain_key = v_key ORDER BY seq LOOP
                v_calc := encode(sha256(convert_to(
                    concat_ws('|',
                        COALESCE(v_prev, 'GENESIS'), r.seq::text, r.id::text,
                        to_char(r.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US'),
                        v_key::text, r.category, r.action, r.actor_type,
                        COALESCE(r.actor_user_id::text, ''), COALESCE(r.resource_type, ''),
                        COALESCE(r.resource_id::text, ''), COALESCE(r.patient_id::text, ''),
                        COALESCE(r.before_state::text, ''), COALESCE(r.after_state::text, ''),
                        r.success::text),
                    'UTF8')), 'hex');
                IF r.prev_hash IS DISTINCT FROM v_prev OR r.row_hash IS DISTINCT FROM v_calc THEN
                    RETURN r.seq;
                END IF;
                v_prev := r.row_hash;
            END LOOP;
            RETURN NULL;
        END $$;
        """
    )

    # ── row-level security (FORCE so the table owner / app role is bound too) ──
    for t in TENANT_TABLES:
        op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY tenant_isolation ON {t} USING {_TENANT_PREDICATE} WITH CHECK {_TENANT_PREDICATE}")


def downgrade() -> None:
    for t in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {t}")
        op.execute(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {t} DISABLE ROW LEVEL SECURITY")
    op.execute("DROP FUNCTION IF EXISTS vitae_audit_verify(uuid)")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_chain ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS vitae_audit_chain()")
    for t in APPEND_ONLY:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{t}_no_truncate ON {t}")
        op.execute(f"DROP TRIGGER IF EXISTS trg_{t}_no_update ON {t}")
    op.execute("DROP FUNCTION IF EXISTS vitae_forbid_mutation()")
