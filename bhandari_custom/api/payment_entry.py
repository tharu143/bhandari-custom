# -*- coding: utf-8 -*-
import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate
from bhandari_custom.api.utils import (
    DEFAULT_COMPANY,
    amend_doc,
    cancel_doc,
    delete_doc,
    error_response,
    get_doc_detail,
    list_docs,
    parse_payload,
    require_login,
    serialize_doc,
    submit_doc,
)

DOCTYPE = "Payment Entry"


def _resolve_mop_account(mode_of_payment, company):
    """Resolve Mode of Payment default account for company, falling back to Cash/Bank default."""
    if mode_of_payment:
        acc = frappe.db.get_value(
            "Mode of Payment Account",
            {"parent": mode_of_payment, "company": company},
            "default_account",
        )
        if acc:
            return acc
    comp = frappe.get_cached_value(
        "Company",
        company,
        ["default_bank_account", "default_cash_account"],
        as_dict=True,
    ) or {}
    return comp.get("default_bank_account") or comp.get("default_cash_account")


def _resolve_party_account(party_type, company):
    """Resolve default Receivable/Payable account for the company."""
    comp = frappe.get_cached_value(
        "Company",
        company,
        ["default_receivable_account", "default_payable_account"],
        as_dict=True,
    ) or {}
    if party_type == "Customer":
        return comp.get("default_receivable_account")
    if party_type == "Supplier":
        return comp.get("default_payable_account")
    return None


def _apply_payment_fields(doc, payload, is_create=False):
    """Normalize Payment Entry accounts, amounts, currencies, and references."""
    if is_create:
        doc.company = payload.get("company") or DEFAULT_COMPANY
        doc.posting_date = payload.get("posting_date") or nowdate()
        doc.payment_type = payload.get("payment_type") or "Receive"
    else:
        for field in (
            "payment_type", "mode_of_payment", "posting_date",
            "party_type", "party", "reference_no", "reference_date", "remarks",
            "paid_from", "paid_to", "cost_center", "project",
        ):
            if field in payload:
                doc.set(field, payload[field])

    company = doc.company or DEFAULT_COMPANY
    if is_create:
        if payload.get("mode_of_payment"):
            doc.mode_of_payment = payload["mode_of_payment"]
        if payload.get("party_type"):
            doc.party_type = payload["party_type"]
        elif doc.payment_type == "Receive":
            doc.party_type = "Customer"
        elif doc.payment_type == "Pay":
            doc.party_type = "Supplier"

        if payload.get("party"):
            doc.party = payload["party"]
        if payload.get("reference_no") is not None:
            doc.reference_no = payload["reference_no"]
        if payload.get("reference_date"):
            doc.reference_date = payload["reference_date"]
        if payload.get("remarks") is not None:
            doc.remarks = payload["remarks"]
        if payload.get("cost_center"):
            doc.cost_center = payload["cost_center"]
        if payload.get("project"):
            doc.project = payload["project"]

    if doc.payment_type == "Receive":
        doc.paid_from = payload.get("paid_from") or doc.get("paid_from") or _resolve_party_account(doc.party_type or "Customer", company)
        doc.paid_to = payload.get("paid_to") or doc.get("paid_to") or _resolve_mop_account(doc.mode_of_payment, company)
    elif doc.payment_type == "Pay":
        doc.paid_from = payload.get("paid_from") or doc.get("paid_from") or _resolve_mop_account(doc.mode_of_payment, company)
        doc.paid_to = payload.get("paid_to") or doc.get("paid_to") or _resolve_party_account(doc.party_type or "Supplier", company)
    else:
        if payload.get("paid_from"):
            doc.paid_from = payload["paid_from"]
        if payload.get("paid_to"):
            doc.paid_to = payload["paid_to"]

    if doc.paid_from:
        doc.paid_from_account_currency = frappe.db.get_value("Account", doc.paid_from, "account_currency") or "INR"
    if doc.paid_to:
        doc.paid_to_account_currency = frappe.db.get_value("Account", doc.paid_to, "account_currency") or "INR"

    paid_amt = flt(payload.get("paid_amount") if "paid_amount" in payload else doc.paid_amount)
    if paid_amt <= 0:
        frappe.throw(_("paid_amount must be greater than 0."))

    doc.paid_amount = paid_amt
    doc.received_amount = flt(payload.get("received_amount")) or paid_amt
    doc.source_exchange_rate = flt(payload.get("source_exchange_rate")) or 1.0
    doc.target_exchange_rate = flt(payload.get("target_exchange_rate")) or 1.0

    if "references" in payload and isinstance(payload["references"], list):
        refs = []
        remaining_to_allocate = paid_amt
        for row in payload["references"]:
            ref_name = row.get("reference_name") or row.get("name")
            ref_dt = row.get("reference_doctype")
            if not ref_name:
                continue
            if not ref_dt or not frappe.db.exists(ref_dt, ref_name):
                for candidate in ("Sales Invoice", "Sales Order", "Purchase Invoice", "Purchase Order", "Journal Entry"):
                    if frappe.db.exists(candidate, ref_name):
                        ref_dt = candidate
                        break
            if not ref_dt:
                continue

            requested_alloc = flt(row.get("allocated_amount"))
            if requested_alloc > 0 and not payload.get("allow_excess_allocation"):
                capped_alloc = round(min(requested_alloc, max(remaining_to_allocate, 0.0)), 2)
                remaining_to_allocate = round(remaining_to_allocate - capped_alloc, 2)
            else:
                capped_alloc = requested_alloc

            ref_row = {
                "reference_doctype": ref_dt,
                "reference_name": ref_name,
                "allocated_amount": capped_alloc,
            }
            for opt_ref in ("due_date", "total_amount", "outstanding_amount", "exchange_rate", "payment_term"):
                if row.get(opt_ref) is not None:
                    ref_row[opt_ref] = row[opt_ref]
            refs.append(ref_row)
        doc.set("references", refs)
    elif cint(payload.get("auto_allocate")) and doc.party_type and doc.party:
        account = doc.paid_from if doc.payment_type == "Receive" else doc.paid_to
        fetched = _fetch_outstanding_refs(
            party_type=doc.party_type,
            party=doc.party,
            company=company,
            party_account=account,
            posting_date=doc.posting_date,
            get_invoices=True,
            get_orders=True,
            paid_amount=doc.paid_amount,
            auto_allocate=True,
        )
        doc.set("references", [
            {
                "reference_doctype": r["reference_doctype"],
                "reference_name": r["reference_name"],
                "total_amount": r["total_amount"],
                "outstanding_amount": r["outstanding_amount"],
                "allocated_amount": r["allocated_amount"],
                "exchange_rate": r["exchange_rate"],
            }
            for r in fetched["references"] if flt(r["allocated_amount"]) > 0
        ])


def _fetch_outstanding_refs(
    party_type,
    party,
    company=DEFAULT_COMPANY,
    party_account=None,
    posting_date=None,
    get_invoices=True,
    get_orders=False,
    paid_amount=0.0,
    auto_allocate=False,
):
    """Fetch ERPNext outstanding Invoices and/or Orders with optional FIFO allocation."""
    from erpnext.accounts.doctype.payment_entry.payment_entry import get_outstanding_reference_documents

    company = company or DEFAULT_COMPANY
    resolved_account = party_account or _resolve_party_account(party_type, company)
    if not resolved_account or not party_type or not party:
        return {
            "references": [],
            "total_outstanding": 0.0,
            "total_allocated_amount": 0.0,
            "unallocated_amount": flt(paid_amount),
        }

    args = {
        "posting_date": posting_date or nowdate(),
        "company": company,
        "party_type": party_type,
        "party": party,
        "party_account": resolved_account,
        "get_outstanding_invoices": bool(get_invoices),
        "get_orders_to_be_billed": bool(get_orders),
    }
    raw_rows = get_outstanding_reference_documents(args, validate=True) or []

    remaining = flt(paid_amount)
    total_outstanding = 0.0
    total_allocated = 0.0
    refs = []

    for r in raw_rows:
        outstanding = flt(r.get("outstanding_amount"))
        total_amt = flt(r.get("invoice_amount"))
        alloc = 0.0
        if auto_allocate and remaining > 0 and outstanding > 0:
            alloc = round(min(remaining, outstanding), 2)
            remaining = round(remaining - alloc, 2)
            total_allocated = round(total_allocated + alloc, 2)

        total_outstanding = round(total_outstanding + outstanding, 2)
        v_type = r.get("voucher_type")
        v_no = r.get("voucher_no")
        due_dt = r.get("due_date") or r.get("posting_date")
        if not r.get("due_date") and v_type in ("Sales Order", "Purchase Order") and v_no:
            date_col = "delivery_date" if v_type == "Sales Order" else "schedule_date"
            due_dt = frappe.db.get_value(v_type, v_no, date_col) or due_dt

        refs.append({
            "name": v_no,
            "reference_doctype": v_type,
            "reference_name": v_no,
            "posting_date": r.get("posting_date"),
            "due_date": due_dt,
            "total_amount": total_amt,
            "grand_total": total_amt,
            "outstanding_amount": outstanding,
            "allocated_amount": alloc,
            "exchange_rate": flt(r.get("exchange_rate")) or 1.0,
            "currency": r.get("currency") or "INR",
            "payment_term": r.get("payment_term"),
        })

    return {
        "references": refs,
        "total_outstanding": total_outstanding,
        "total_allocated_amount": total_allocated,
        "unallocated_amount": round(max(flt(paid_amount) - total_allocated, 0.0), 2) if flt(paid_amount) > 0 else 0.0,
    }


@frappe.whitelist()
def list_payment_entry(
    status=None,
    payment_type=None,
    mode_of_payment=None,
    party_type=None,
    party=None,
    search=None,
    limit=30,
    offset=0,
):
    """List Payment Entries with inward/outward payment_type and mode_of_payment filters."""
    extra_filters = {}
    if payment_type and str(payment_type).strip().lower() not in ("", "all"):
        extra_filters["payment_type"] = str(payment_type).strip()
    if mode_of_payment and str(mode_of_payment).strip().lower() not in ("", "all"):
        extra_filters["mode_of_payment"] = str(mode_of_payment).strip()
    if party_type and str(party_type).strip():
        extra_filters["party_type"] = str(party_type).strip()
    if party and str(party).strip():
        extra_filters["party"] = str(party).strip()

    return list_docs(
        DOCTYPE,
        status=status,
        search=search,
        limit=limit,
        offset=offset,
        extra_filters=extra_filters,
    )


@frappe.whitelist()
def get_payment_entry(name):
    """Get Payment Entry detail with references and permissions."""
    return get_doc_detail(DOCTYPE, name)


@frappe.whitelist()
def get_outstanding_references(
    party_type,
    party,
    payment_type="Receive",
    company=DEFAULT_COMPANY,
    get_invoices=1,
    get_orders=0,
    paid_amount=0,
    auto_allocate=None,
    party_account=None,
    posting_date=None,
):
    """Fetch outstanding Invoices and/or Orders for Payment References table with optional FIFO allocation."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    try:
        paid_val = flt(paid_amount)
        should_allocate = bool(cint(auto_allocate)) if auto_allocate is not None else (paid_val > 0)
        result = _fetch_outstanding_refs(
            party_type=party_type,
            party=party,
            company=company or DEFAULT_COMPANY,
            party_account=party_account,
            posting_date=posting_date,
            get_invoices=bool(cint(get_invoices)),
            get_orders=bool(cint(get_orders)),
            paid_amount=paid_val,
            auto_allocate=should_allocate,
        )
        return {"status": "success", "data": result}
    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        return error_response(str(e), status_code=400)


@frappe.whitelist()
def get_outstanding_invoices(
    party_type,
    party,
    company=DEFAULT_COMPANY,
    paid_amount=0,
    auto_allocate=None,
    party_account=None,
    posting_date=None,
):
    """Fetch unpaid Sales/Purchase Invoices for allocating Payment Entry references."""
    return get_outstanding_references(
        party_type=party_type,
        party=party,
        company=company,
        get_invoices=1,
        get_orders=0,
        paid_amount=paid_amount,
        auto_allocate=auto_allocate,
        party_account=party_account,
        posting_date=posting_date,
    )


@frappe.whitelist()
def get_outstanding_orders(
    party_type,
    party,
    company=DEFAULT_COMPANY,
    paid_amount=0,
    auto_allocate=None,
    party_account=None,
    posting_date=None,
):
    """Fetch unbilled Sales/Purchase Orders for advance allocation in Payment Entry references."""
    return get_outstanding_references(
        party_type=party_type,
        party=party,
        company=company,
        get_invoices=0,
        get_orders=1,
        paid_amount=paid_amount,
        auto_allocate=auto_allocate,
        party_account=party_account,
        posting_date=posting_date,
    )


@frappe.whitelist()
def create_payment_entry(data=None):
    """Create a Draft Payment Entry (Receive, Pay, or Internal Transfer)."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    try:
        payload = parse_payload(data)
        if not payload:
            return error_response("Request payload is empty.", status_code=400)
        if not frappe.has_permission(DOCTYPE, "create"):
            return error_response(f"Not permitted to create {DOCTYPE}.", status_code=403)

        doc = frappe.new_doc(DOCTYPE)
        _apply_payment_fields(doc, payload, is_create=True)
        doc.insert()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}
    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


@frappe.whitelist()
def update_payment_entry(name, data=None):
    """Update a Draft Payment Entry."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(DOCTYPE, name):
        return error_response(f"{DOCTYPE} '{name}' not found.", status_code=404)

    try:
        payload = parse_payload(data)
        doc = frappe.get_doc(DOCTYPE, name)
        if not frappe.has_permission(DOCTYPE, "write", doc):
            return error_response(f"Not permitted to edit {DOCTYPE} '{name}'.", status_code=403)
        if doc.docstatus != 0:
            state = "Submitted" if doc.docstatus == 1 else "Cancelled"
            return error_response(f"Only Draft documents can be edited. {DOCTYPE} '{name}' is {state}.", status_code=400)

        _apply_payment_fields(doc, payload, is_create=False)
        doc.save()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}
    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


@frappe.whitelist()
def delete_payment_entry(name):
    """Delete a Draft Payment Entry."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_payment_entry(name):
    """Submit a Draft Payment Entry."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_payment_entry(name):
    """Cancel a Submitted Payment Entry."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def amend_payment_entry(name, data=None):
    """Amend a Cancelled Payment Entry into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)
