# backend/app/modules/billing/router.py
"""Invoices, Payments, and Four-Eyes Refund approval endpoints."""
from datetime import UTC, datetime
from decimal import Decimal
import uuid

from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import ConflictError, PermissionDeniedError, ResourceNotFoundError
from app.db.enums import InvoiceStatus, PaymentMethod, PaymentStatus
from app.db.models import Invoice, Payment
from app.db.session import get_db_session

router = APIRouter(prefix="/billing", tags=["Billing"])


class RecordPaymentRequest(BaseModel):
    amount: Decimal = Field(gt=0)
    method: PaymentMethod
    external_reference: str | None = None
    notes: str | None = None


@router.post("/invoices/{invoice_id}/payments")
async def record_invoice_payment(
    invoice_id: uuid.UUID,
    body: RecordPaymentRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=16, max_length=128),
    principal: CurrentPrincipal = Depends(require_permissions("billing:payment")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")

    invoice = (
        await session.execute(
            select(Invoice)
            .where(Invoice.organization_id == principal.organization_id, Invoice.id == invoice_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if invoice is None:
        raise ResourceNotFoundError("Invoice not found.")
    if invoice.status in {InvoiceStatus.VOID, InvoiceStatus.PAID}:
        raise ConflictError(f"Cannot record payment on invoice in status {invoice.status.value}.")

    if body.amount > invoice.balance_due:
        raise ConflictError("Payment amount exceeds remaining balance_due.")

    payment = Payment(
        organization_id=principal.organization_id,
        invoice_id=invoice.id,
        amount=body.amount,
        currency=invoice.currency,
        method=body.method,
        status=PaymentStatus.COMPLETED,
        external_reference=body.external_reference,
        idempotency_key=idempotency_key,
        received_by_user_id=principal.user_id,
        notes=body.notes,
    )
    session.add(payment)

    invoice.amount_paid += body.amount
    if invoice.amount_paid >= invoice.total:
        invoice.status = InvoiceStatus.PAID
        invoice.paid_at = datetime.now(UTC)
    else:
        invoice.status = InvoiceStatus.PARTIALLY_PAID

    await session.flush()
    return {
        "payment_id": str(payment.id),
        "invoice_id": str(invoice.id),
        "invoice_status": invoice.status.value,
        "amount_paid": str(invoice.amount_paid),
    }


@router.get("/invoices")
async def list_invoices(
    status: InvoiceStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: CurrentPrincipal = Depends(require_permissions("billing:read")),
    session: AsyncSession = Depends(get_db_session),
):
    stmt = select(Invoice).where(Invoice.organization_id == principal.organization_id)
    count_stmt = select(func.count()).select_from(Invoice).where(Invoice.organization_id == principal.organization_id)
    if status:
        stmt = stmt.where(Invoice.status == status)
        count_stmt = count_stmt.where(Invoice.status == status)
    total = await session.scalar(count_stmt) or 0
    rows = (await session.execute(stmt.order_by(Invoice.created_at.desc()).limit(limit).offset(offset))).scalars().all()
    return {
        "data": [{
            "id": str(r.id), "invoice_number": r.invoice_number, "patient_id": str(r.patient_id),
            "status": r.status.value, "currency": r.currency, "subtotal": float(r.subtotal),
            "total": float(r.total), "amount_paid": float(r.amount_paid), "balance_due": float(r.balance_due),
            "issued_at": r.issued_at.isoformat() if r.issued_at else None,
        } for r in rows],
        "total": total, "limit": limit, "offset": offset,
    }