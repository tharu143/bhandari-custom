# -*- coding: utf-8 -*-
import frappe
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

DOCTYPE = "Purchase Order"


@frappe.whitelist()
def list_purchase_order(status=None, supplier=None, search=None, warehouse=None, limit=30, offset=0):
    """List Purchase Orders with supplier/status/warehouse filtering and item counts."""
    extra_filters = {}
    if supplier and str(supplier).strip():
        extra_filters["supplier"] = str(supplier).strip()

    res = list_docs(
        DOCTYPE,
        status=status,
        search=search,
        warehouse=warehouse,
        limit=limit,
        offset=offset,
        extra_filters=extra_filters,
    )
    if res.get("status") == "success" and res.get("data"):
        names = [r.name for r in res["data"]]
        counts = frappe.get_all(
            "Purchase Order Item",
            filters={"parent": ["in", names]},
            fields=["parent", {"COUNT": "*", "as": "cnt"}],
            group_by="parent",
        )
        count_map = {c.parent: c.cnt for c in counts}
        for row in res["data"]:
            row["items_count"] = count_map.get(row.name, 0)
    return res


@frappe.whitelist()
def get_purchase_order(name):
    """Get Purchase Order detail including commercial terms, items cost breakdown, taxes, and approval flags."""
    res = get_doc_detail(DOCTYPE, name)
    if res.get("status") == "success":
        doc = res["data"]
        can_write = doc.get("permissions", {}).get("write", False)
        doc["can_hold"] = doc.get("docstatus") == 1 and doc.get("status") not in ("On Hold", "Closed") and can_write
        doc["can_close"] = doc.get("docstatus") == 1 and doc.get("status") != "Closed" and can_write
        doc["can_reopen"] = doc.get("docstatus") == 1 and doc.get("status") in ("On Hold", "Closed") and can_write
        doc["allowed_actions"] = build_allowed_actions(doc)
    return res


@frappe.whitelist()
def create_purchase_order(data=None):
    """Create a Draft Purchase Order."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_purchase_order(name, data=None):
    """Update a Draft Purchase Order."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_purchase_order(name):
    """Delete a Draft Purchase Order."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_purchase_order(name):
    """Submit/Approve a Draft Purchase Order."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_purchase_order(name):
    """Cancel a Submitted Purchase Order."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def amend_purchase_order(name, data=None):
    """Amend a Cancelled Purchase Order into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)


@frappe.whitelist()
def update_purchase_order_status(name=None, status=None):
    """Put a Submitted Purchase Order On Hold, Close it, or Re-open it ('On Hold', 'Closed', 'To Receive and Bill')."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    doc_name = name or payload.get("name")
    target_status = (status or payload.get("status") or "").strip()

    if not doc_name or not frappe.db.exists(DOCTYPE, doc_name):
        return error_response(f"{DOCTYPE} '{doc_name}' not found.", status_code=404)
    if target_status not in ("On Hold", "Closed", "To Receive and Bill"):
        return error_response("Status must be 'On Hold', 'Closed', or 'To Receive and Bill'.", status_code=400)

    try:
        doc = frappe.get_doc(DOCTYPE, doc_name)
        if not frappe.has_permission(DOCTYPE, "write", doc):
            return error_response(f"Not permitted to update status for {DOCTYPE} '{doc_name}'.", status_code=403)
        if doc.docstatus != 1:
            return error_response("Only Submitted Purchase Orders can change status.", status_code=400)

        doc.update_status(target_status)
        frappe.db.commit()
        doc.reload()
        data = serialize_doc(doc)
        data["can_hold"] = doc.status not in ("On Hold", "Closed")
        data["can_close"] = doc.status != "Closed"
        data["can_reopen"] = doc.status in ("On Hold", "Closed")
        return {"status": "success", "data": data}
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
