# -*- coding: utf-8 -*-
import frappe
from frappe.utils import cint, flt
from bhandari_custom.api.utils import error_response, require_login

DASHBOARD_MODULES = [
    {"doctype": "Sales Order", "label": "Sales Orders", "route": "sales_order", "amount_field": "grand_total", "party_field": "customer_name", "date_field": "transaction_date"},
    {"doctype": "Quotation", "label": "Quotations", "route": "quotation", "amount_field": "grand_total", "party_field": "customer_name", "date_field": "transaction_date"},
    {"doctype": "Sales Invoice", "label": "Sales Invoices", "route": "sales_invoice", "amount_field": "grand_total", "party_field": "customer_name", "date_field": "posting_date"},
    {"doctype": "Delivery Note", "label": "Delivery Notes", "route": "delivery_note", "amount_field": "grand_total", "party_field": "customer_name", "date_field": "posting_date"},
    {"doctype": "Material Request", "label": "Material Requests", "route": "material_request", "amount_field": None, "party_field": "material_request_type", "date_field": "transaction_date"},
    {"doctype": "Purchase Order", "label": "Purchase Orders", "route": "purchase_order", "amount_field": "grand_total", "party_field": "supplier_name", "date_field": "transaction_date"},
    {"doctype": "Payment Entry", "label": "Payment Entries", "route": "payment_entry", "amount_field": "paid_amount", "party_field": "party_name", "date_field": "posting_date"},
    {"doctype": "Journal Entry", "label": "Journal Entries", "route": "journal_entry", "amount_field": "total_debit", "party_field": "voucher_type", "date_field": "posting_date"},
    {"doctype": "Timesheet", "label": "Timesheets", "route": "timesheet", "amount_field": "total_hours", "party_field": "employee_name", "date_field": "start_date"},
    {"doctype": "Employee Checkin", "label": "Check-In / Out", "route": "checkin", "amount_field": None, "party_field": "log_type", "date_field": "time"},
]


@frappe.whitelist()
def get_module_dashboard():
    """Return module-wise dashboard cards, counts, and recent items strictly filtered by Role & User Permissions."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    user = frappe.session.user
    roles = [r for r in frappe.get_roles(user) if r not in ("All", "Guest")]
    emp = frappe.db.get_value("Employee", {"user_id": user}, ["name", "employee_name"], as_dict=True)

    modules_out = []
    for cfg in DASHBOARD_MODULES:
        dt = cfg["doctype"]
        if not frappe.has_permission(dt, "read"):
            continue

        can_create = bool(frappe.has_permission(dt, "create"))
        meta = frappe.get_meta(dt)
        is_submittable = bool(meta.is_submittable)

        total_count = len(frappe.get_list(dt, pluck="name", page_length=2000))
        draft_count = 0
        submitted_count = 0
        if is_submittable:
            draft_count = len(frappe.get_list(dt, filters={"docstatus": 0}, pluck="name", page_length=2000))
            submitted_count = len(frappe.get_list(dt, filters={"docstatus": 1}, pluck="name", page_length=2000))

        fields = ["name", cfg["date_field"]]
        if is_submittable:
            fields.append("docstatus")
        if meta.has_field("status"):
            fields.append("status")
        if cfg["party_field"] and meta.has_field(cfg["party_field"]):
            fields.append(cfg["party_field"])
        if cfg["amount_field"] and meta.has_field(cfg["amount_field"]):
            fields.append(cfg["amount_field"])

        recent = frappe.get_list(dt, fields=fields, order_by="modified desc", page_length=3)

        modules_out.append({
            "doctype": dt,
            "label": cfg["label"],
            "route": cfg["route"],
            "can_create": can_create,
            "is_submittable": is_submittable,
            "total_count": total_count,
            "draft_count": draft_count,
            "submitted_count": submitted_count,
            "recent_items": recent,
        })

    return {
        "status": "success",
        "data": {
            "user": user,
            "full_name": frappe.db.get_value("User", user, "full_name") or user,
            "roles": roles,
            "employee": emp,
            "modules_count": len(modules_out),
            "modules": modules_out,
        },
    }


@frappe.whitelist()
def search_permitted_documents(query="", doctype=None, limit=20):
    """Search across all permitted modules (or a specific DocType) respecting Role & User Permissions."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    q = (query or "").strip()
    limit = min(max(cint(limit) or 20, 1), 100)
    targets = [c for c in DASHBOARD_MODULES if not doctype or c["doctype"] == doctype]

    results = []
    for cfg in targets:
        dt = cfg["doctype"]
        if not frappe.has_permission(dt, "read"):
            continue

        meta = frappe.get_meta(dt)
        or_filters = None
        if q:
            term = f"%{q}%"
            or_filters = [[dt, "name", "like", term]]
            if cfg["party_field"] and meta.has_field(cfg["party_field"]):
                or_filters.append([dt, cfg["party_field"], "like", term])

        fields = ["name", cfg["date_field"]]
        if meta.has_field("status"):
            fields.append("status")
        if cfg["party_field"] and meta.has_field(cfg["party_field"]):
            fields.append(cfg["party_field"])
        if cfg["amount_field"] and meta.has_field(cfg["amount_field"]):
            fields.append(cfg["amount_field"])

        rows = frappe.get_list(dt, or_filters=or_filters, fields=fields, order_by="modified desc", page_length=limit)
        for r in rows:
            results.append({
                "doctype": dt,
                "route": cfg["route"],
                "name": r.name,
                "subtitle": r.get(cfg["party_field"]) if cfg["party_field"] else None,
                "date": r.get(cfg["date_field"]),
                "status": r.get("status"),
                "amount": flt(r.get(cfg["amount_field"])) if cfg["amount_field"] and r.get(cfg["amount_field"]) is not None else None,
            })

    return {"status": "success", "data": results[:limit], "total": len(results)}
