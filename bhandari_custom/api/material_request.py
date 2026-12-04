# -*- coding: utf-8 -*-
import frappe
from frappe.utils import add_days, cint, getdate, nowdate
from bhandari_custom.api.utils import (
    DOCTYPE_CONFIG,
    amend_doc,
    apply_status_filter,
    build_allowed_actions,
    cancel_doc,
    create_doc,
    delete_doc,
    error_response,
    get_doc_detail,
    get_doctype_permissions,
    parse_payload,
    require_login,
    serialize_doc,
    submit_doc,
    update_doc,
    _build_search_filters,
    _filter_names_by_warehouse,
)

DOCTYPE = "Material Request"


@frappe.whitelist()
def list_material_request(
    status=None,
    material_request_type=None,
    search=None,
    warehouse=None,
    urgent_only=0,
    limit=30,
    offset=0,
):
    """List Material Requests with urgent indicator, multi-item preview, and safe role filtering."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}
    if not frappe.has_permission(DOCTYPE, "read"):
        return error_response(f"Not permitted to view {DOCTYPE}.", status_code=403)

    cfg = DOCTYPE_CONFIG[DOCTYPE]
    limit = min(max(cint(limit) or 30, 1), 200)
    offset = max(cint(offset) or 0, 0)

    filters = {}
    apply_status_filter(filters, status)
    if material_request_type and str(material_request_type).strip().lower() not in ("", "all"):
        filters["material_request_type"] = str(material_request_type).strip()

    urgent_cutoff = add_days(nowdate(), 2)
    if cint(urgent_only):
        filters["schedule_date"] = ["<=", urgent_cutoff]
        filters["docstatus"] = ["!=", 2]

    if warehouse and str(warehouse).strip():
        wh_names = _filter_names_by_warehouse(DOCTYPE, str(warehouse).strip())
        if not wh_names:
            return {
                "status": "success",
                "data": [],
                "total": 0,
                "limit": limit,
                "offset": offset,
                "permissions": get_doctype_permissions(DOCTYPE),
            }
        filters["name"] = ["in", wh_names]

    or_filters = _build_search_filters(DOCTYPE, search)
    rows = frappe.get_list(
        DOCTYPE,
        filters=filters,
        or_filters=or_filters,
        fields=cfg["list_fields"],
        order_by="modified desc",
        start=offset,
        page_length=limit,
    )
    count_res = frappe.get_list(
        DOCTYPE,
        filters=filters,
        or_filters=or_filters,
        fields=[{"COUNT": "*", "as": "total"}],
    )
    total = cint(count_res[0].get("total")) if count_res else len(rows)

    names = [r.name for r in rows]
    items_by_parent = {}
    if names:
        child_items = frappe.get_all(
            "Material Request Item",
            filters={"parent": ["in", names]},
            fields=["parent", "item_code", "item_name", "qty", "uom", "schedule_date", "warehouse"],
            order_by="idx asc",
        )
        for item in child_items:
            items_by_parent.setdefault(item.parent, []).append(item)

    cutoff_date = getdate(urgent_cutoff)
    for row in rows:
        item_list = items_by_parent.get(row.name, [])
        row["items_count"] = len(item_list)
        row["items_preview"] = item_list[:3]
        sched = row.get("schedule_date")
        row["is_urgent"] = bool(
            sched and getdate(sched) <= cutoff_date and row.get("docstatus") != 2 and row.get("status") not in ("Ordered", "Issued", "Transferred", "Received", "Stopped", "Cancelled")
        )

    return {
        "status": "success",
        "data": rows,
        "total": total,
        "limit": limit,
        "offset": offset,
        "permissions": get_doctype_permissions(DOCTYPE),
    }


@frappe.whitelist()
def get_material_request(name):
    """Get Material Request detail with items, permissions, and workflow action flags."""
    res = get_doc_detail(DOCTYPE, name)
    if res.get("status") == "success":
        doc = res["data"]
        can_write = doc.get("permissions", {}).get("write", False)
        doc["can_stop"] = doc.get("docstatus") == 1 and doc.get("status") != "Stopped" and can_write
        doc["can_reopen"] = doc.get("docstatus") == 1 and doc.get("status") == "Stopped" and can_write
        doc["allowed_actions"] = build_allowed_actions(doc)
    return res


@frappe.whitelist()
def create_material_request(data=None):
    """Create a Draft Material Request."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_material_request(name, data=None):
    """Update a Draft Material Request."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_material_request(name):
    """Delete a Draft Material Request."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_material_request(name):
    """Submit/Approve a Draft Material Request."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_material_request(name):
    """Cancel a Submitted Material Request."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def amend_material_request(name, data=None):
    """Amend a Cancelled Material Request into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)


@frappe.whitelist()
def update_material_request_status(name=None, status=None):
    """Stop or Re-open a Submitted Material Request ('Stopped' or 'Submitted')."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    doc_name = name or payload.get("name")
    target_status = (status or payload.get("status") or "").strip()

    if not doc_name or not frappe.db.exists(DOCTYPE, doc_name):
        return error_response(f"{DOCTYPE} '{doc_name}' not found.", status_code=404)
    if target_status not in ("Stopped", "Submitted"):
        return error_response("Status must be 'Stopped' or 'Submitted'.", status_code=400)

    try:
        doc = frappe.get_doc(DOCTYPE, doc_name)
        if not frappe.has_permission(DOCTYPE, "write", doc):
            return error_response(f"Not permitted to update status for {DOCTYPE} '{doc_name}'.", status_code=403)
        if doc.docstatus != 1:
            return error_response("Only Submitted Material Requests can change status.", status_code=400)

        doc.update_status(target_status)
        frappe.db.commit()
        doc.reload()
        data = serialize_doc(doc)
        data["can_stop"] = doc.status != "Stopped"
        data["can_reopen"] = doc.status == "Stopped"
        return {"status": "success", "data": data}
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
