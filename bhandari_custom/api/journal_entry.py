# -*- coding: utf-8 -*-
import base64
import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate
from frappe.utils.file_manager import save_file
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

DOCTYPE = "Journal Entry"


def _prepare_accounts(raw_accounts):
    """Normalize Journal Entry Account debit/credit rows."""
    if not raw_accounts or not isinstance(raw_accounts, list):
        frappe.throw(_("At least two accounting rows (accounts) are required."))

    rows = []
    for idx, r in enumerate(raw_accounts, 1):
        account = r.get("account")
        if not account:
            frappe.throw(_("Row {0}: account is required.").format(idx))

        acc_currency = r.get("account_currency") or frappe.db.get_value("Account", account, "account_currency") or "INR"
        ex_rate = flt(r.get("exchange_rate")) or 1.0
        debit_curr = flt(r.get("debit_in_account_currency") if r.get("debit_in_account_currency") is not None else r.get("debit"))
        credit_curr = flt(r.get("credit_in_account_currency") if r.get("credit_in_account_currency") is not None else r.get("credit"))

        row = {
            "account": account,
            "account_currency": acc_currency,
            "exchange_rate": ex_rate,
            "debit_in_account_currency": debit_curr,
            "credit_in_account_currency": credit_curr,
        }
        for opt in ("party_type", "party", "cost_center", "project", "user_remark", "reference_type", "reference_name"):
            if r.get(opt):
                row[opt] = r[opt]
        rows.append(row)
    return rows


@frappe.whitelist()
def list_journal_entry(status=None, voucher_type=None, multi_currency=None, search=None, limit=30, offset=0):
    """List Journal Entries with voucher_type, multi_currency, and attachment counts."""
    extra_filters = {}
    if voucher_type and str(voucher_type).strip().lower() not in ("", "all"):
        extra_filters["voucher_type"] = str(voucher_type).strip()
    if multi_currency is not None and str(multi_currency).strip() != "":
        extra_filters["multi_currency"] = cint(multi_currency)

    res = list_docs(
        DOCTYPE,
        status=status,
        search=search,
        limit=limit,
        offset=offset,
        extra_filters=extra_filters,
    )
    if res.get("status") == "success" and res.get("data"):
        names = [r.name for r in res["data"]]
        files = frappe.get_all(
            "File",
            filters={"attached_to_doctype": DOCTYPE, "attached_to_name": ["in", names]},
            fields=["attached_to_name", {"COUNT": "*", "as": "cnt"}],
            group_by="attached_to_name",
        )
        file_map = {f.attached_to_name: f.cnt for f in files}
        for row in res["data"]:
            row["attachments_count"] = file_map.get(row.name, 0)
    return res


@frappe.whitelist()
def get_journal_entry(name):
    """Get Journal Entry detail including debit/credit accounts and attached verification files."""
    res = get_doc_detail(DOCTYPE, name)
    if res.get("status") == "success":
        attachments = frappe.get_all(
            "File",
            filters={"attached_to_doctype": DOCTYPE, "attached_to_name": name},
            fields=["name", "file_name", "file_url", "is_private", "creation"],
            order_by="creation desc",
        )
        res["data"]["attachments"] = attachments
        res["data"]["has_attachments"] = len(attachments) > 0
    return res


@frappe.whitelist()
def create_journal_entry(data=None):
    """Create a Draft Journal Entry with multi-currency debit/credit rows."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    try:
        payload = parse_payload(data)
        if not payload:
            return error_response("Request payload is empty.", status_code=400)
        if not frappe.has_permission(DOCTYPE, "create"):
            return error_response(f"Not permitted to create {DOCTYPE}.", status_code=403)

        doc = frappe.new_doc(DOCTYPE)
        doc.company = payload.get("company") or DEFAULT_COMPANY
        doc.voucher_type = payload.get("voucher_type") or "Journal Entry"
        doc.posting_date = payload.get("posting_date") or nowdate()
        doc.multi_currency = cint(payload.get("multi_currency"))
        for field in ("cheque_no", "cheque_date", "user_remark", "bill_no", "bill_date", "due_date", "mode_of_payment"):
            if payload.get(field) is not None:
                doc.set(field, payload[field])

        doc.set("accounts", _prepare_accounts(payload.get("accounts")))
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
def update_journal_entry(name, data=None):
    """Update a Draft Journal Entry."""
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

        for field in ("voucher_type", "posting_date", "multi_currency", "cheque_no", "cheque_date", "user_remark", "bill_no", "bill_date", "due_date", "mode_of_payment"):
            if field in payload:
                doc.set(field, cint(payload[field]) if field == "multi_currency" else payload[field])

        if "accounts" in payload:
            doc.set("accounts", _prepare_accounts(payload.get("accounts")))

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
def delete_journal_entry(name):
    """Delete a Draft Journal Entry."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_journal_entry(name):
    """Submit a Draft Journal Entry."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_journal_entry(name):
    """Cancel a Submitted Journal Entry."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def upload_journal_attachment(journal_entry=None, file_name=None, file_base64=None):
    """Attach a supporting document/image to a Journal Entry for verification."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    je_name = journal_entry or payload.get("journal_entry")
    fname = (file_name or payload.get("file_name") or "").strip()
    fb64 = file_base64 or payload.get("file_base64") or ""

    if not je_name or not fname or not fb64:
        return error_response("journal_entry, file_name, and file_base64 are required.", status_code=400)
    if not frappe.db.exists(DOCTYPE, je_name):
        return error_response(f"{DOCTYPE} '{je_name}' not found.", status_code=404)

    doc = frappe.get_doc(DOCTYPE, je_name)
    if not frappe.has_permission(DOCTYPE, "read", doc):
        return error_response(f"Not permitted to attach files to {DOCTYPE} '{je_name}'.", status_code=403)

    try:
        text = str(fb64).strip()
        if "," in text and text.startswith("data:"):
            text = text.split(",", 1)[1]
        saved = save_file(fname, base64.b64decode(text), DOCTYPE, je_name, is_private=0)
        doc.add_comment("Attachment", f"Voucher attachment uploaded: {fname} ({saved.file_url})")
        frappe.db.commit()
        return {
            "status": "success",
            "data": {
                "journal_entry": je_name,
                "file_id": saved.name,
                "file_name": saved.file_name,
                "file_url": saved.file_url,
            },
        }
    except Exception as e:
        frappe.db.rollback()
        return error_response(f"Failed to upload attachment: {e}", status_code=400)
