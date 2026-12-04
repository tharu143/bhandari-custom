# -*- coding: utf-8 -*-
import frappe
from frappe.utils import cint, flt, nowdate
from bhandari_custom.api.payment_entry import _resolve_mop_account
from bhandari_custom.api.utils import (
    amend_doc,
    build_allowed_actions,
    cancel_doc,
    create_doc,
    delete_doc,
    error_response,
    get_doc_detail,
    list_docs,
    parse_payload,
    require_login,
    serialize_doc,
    submit_doc,
    update_doc,
)

DOCTYPE = "Sales Invoice"

PE_OVERRIDE_FIELDS = (
    "mode_of_payment",
    "posting_date",
    "reference_no",
    "reference_date",
    "remarks",
    "paid_to",
    "cost_center",
    "project",
)


@frappe.whitelist()
def list_sales_invoice(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Sales Invoices with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_sales_invoice(name):
    """Get a single Sales Invoice with items, taxes, custom fields, linked PEs, and action flags."""
    res = get_doc_detail(DOCTYPE, name)
    if res.get("status") == "success":
        doc_data = res["data"]
        linked_pe_names = frappe.get_all(
            "Payment Entry Reference",
            filters={"reference_doctype": DOCTYPE, "reference_name": name, "docstatus": ["!=", 2]},
            distinct=True,
            pluck="parent",
        )
        linked_pes = []
        if linked_pe_names:
            linked_pes = frappe.get_list(
                "Payment Entry",
                filters={"name": ["in", linked_pe_names]},
                fields=["name", "docstatus", "status", "posting_date", "mode_of_payment", "paid_amount", "total_allocated_amount"],
                order_by="modified desc",
            )
        doc_data["linked_payment_entries"] = linked_pes
        doc_data["can_create_payment_entry"] = (
            doc_data.get("docstatus") == 1
            and flt(doc_data.get("outstanding_amount")) > 0
            and bool(frappe.has_permission("Payment Entry", "create"))
        )
        doc_data["allowed_actions"] = build_allowed_actions(doc_data)
    return res


@frappe.whitelist()
def create_sales_invoice(data=None):
    """Create a Draft Sales Invoice."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_sales_invoice(name, data=None):
    """Update a Draft Sales Invoice."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_sales_invoice(name):
    """Delete a Draft Sales Invoice."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_sales_invoice(name):
    """Submit a Draft Sales Invoice."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_sales_invoice(name):
    """Cancel a Submitted Sales Invoice."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def amend_sales_invoice(name, data=None):
    """Amend a Cancelled Sales Invoice into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)


@frappe.whitelist()
def create_payment_entry_from_sales_invoice(sales_invoice=None, data=None, submit=0):
    """Create a Payment Entry (Draft by default, or Submitted when submit=1) against a Submitted Sales Invoice."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    raw_body = parse_payload() if data is None else {}
    overrides = parse_payload(data) if data is not None else raw_body
    si_name = sales_invoice or raw_body.get("sales_invoice") or raw_body.get("name") or overrides.get("sales_invoice")
    should_submit = cint(submit or raw_body.get("submit") or overrides.get("submit"))

    if not si_name or not frappe.db.exists(DOCTYPE, si_name):
        return error_response(f"Sales Invoice '{si_name}' not found.", status_code=404)

    if not frappe.has_permission(DOCTYPE, "read", si_name):
        return error_response(f"Not permitted to view Sales Invoice '{si_name}'.", status_code=403)
    if not frappe.has_permission("Payment Entry", "create"):
        return error_response("Not permitted to create Payment Entry.", status_code=403)

    si_doc = frappe.get_doc(DOCTYPE, si_name)
    if si_doc.docstatus == 0:
        return error_response(
            f"Sales Invoice '{si_name}' is Draft. Submit it before creating a Payment Entry.",
            status_code=400,
        )
    if si_doc.docstatus == 2:
        return error_response(
            f"Cancelled Sales Invoice '{si_name}' cannot receive payments.",
            status_code=400,
        )
    if flt(si_doc.outstanding_amount) <= 0:
        return error_response(
            f"Sales Invoice '{si_name}' is already fully paid.",
            status_code=400,
        )

    try:
        from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

        requested_amount = overrides.get("paid_amount") or overrides.get("party_amount")
        party_amt = flt(requested_amount) if requested_amount is not None else None
        if party_amt is not None and party_amt <= 0:
            return error_response("paid_amount must be greater than 0.", status_code=400)
        if party_amt is not None and party_amt > flt(si_doc.outstanding_amount):
            party_amt = flt(si_doc.outstanding_amount)

        pe_doc = get_payment_entry(DOCTYPE, si_name, party_amount=party_amt)

        for field in PE_OVERRIDE_FIELDS:
            if field in overrides and overrides[field] is not None:
                pe_doc.set(field, overrides[field])

        if overrides.get("mode_of_payment") and not overrides.get("paid_to"):
            resolved_to = _resolve_mop_account(overrides["mode_of_payment"], pe_doc.company)
            if resolved_to:
                pe_doc.paid_to = resolved_to
                pe_doc.paid_to_account_currency = frappe.db.get_value("Account", resolved_to, "account_currency") or "INR"

        if not pe_doc.get("posting_date"):
            pe_doc.posting_date = nowdate()
        if pe_doc.get("reference_no") and not pe_doc.get("reference_date"):
            pe_doc.reference_date = pe_doc.posting_date

        # Cap reference allocated_amount to paid_amount
        if pe_doc.references and party_amt is not None:
            pe_doc.references[0].allocated_amount = round(min(party_amt, flt(si_doc.outstanding_amount)), 2)

        pe_doc.insert()
        if should_submit:
            if not frappe.has_permission("Payment Entry", "submit", pe_doc):
                frappe.db.rollback()
                return error_response("Not permitted to submit Payment Entry.", status_code=403)
            pe_doc.submit()

        frappe.db.commit()
        pe_doc.reload()
        return {"status": "success", "data": serialize_doc(pe_doc)}

    except frappe.PermissionError as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
