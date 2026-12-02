# -*- coding: utf-8 -*-
import frappe
from frappe import _
from frappe.utils import flt, nowdate
from bhandari_custom.api.utils import (
    DEFAULT_COMPANY,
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
        for row in payload["references"]:
            if not row.get("reference_doctype") or not row.get("reference_name"):
                continue
            refs.append({
                "reference_doctype": row["reference_doctype"],
                "reference_name": row["reference_name"],
                "allocated_amount": flt(row.get("allocated_amount")),
            })
        doc.set("references", refs)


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
def get_outstanding_invoices(party_type, party, company=DEFAULT_COMPANY):
    """Fetch unpaid Sales/Purchase Invoices for allocating Payment Entry references."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    company = company or DEFAULT_COMPANY
    if party_type == "Customer":
        rows = frappe.get_list(
            "Sales Invoice",
            filters={"customer": party, "company": company, "docstatus": 1, "outstanding_amount": [">", 0]},
            fields=["name", "posting_date", "due_date", "grand_total", "outstanding_amount", "currency"],
            order_by="posting_date asc",
            page_length=100,
        )
        for r in rows:
            r["reference_doctype"] = "Sales Invoice"
        return {"status": "success", "data": rows}

    if party_type == "Supplier":
        rows = frappe.get_list(
            "Purchase Invoice",
            filters={"supplier": party, "company": company, "docstatus": 1, "outstanding_amount": [">", 0]},
            fields=["name", "posting_date", "due_date", "grand_total", "outstanding_amount", "currency"],
            order_by="posting_date asc",
            page_length=100,
        )
        for r in rows:
            r["reference_doctype"] = "Purchase Invoice"
        return {"status": "success", "data": rows}

    return {"status": "success", "data": []}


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
