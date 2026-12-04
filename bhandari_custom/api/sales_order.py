# -*- coding: utf-8 -*-
import frappe
from frappe.utils import cint, flt
from bhandari_custom.api.utils import (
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

DOCTYPE = "Sales Order"

SO_TO_DN_ITEM_CUSTOM_FIELDS = (
    "custom_size",
    "custom_length",
    "custom_width",
    "custom_nos",
    "custom_item_narration",
)

DN_HEADER_OVERRIDE_FIELDS = (
    "posting_date",
    "posting_time",
    "set_warehouse",
    "custom_dc_no",
    "custom_dispatch_by",
    "custom_dispatch_time",
    "custom_verified_by",
    "custom_packed_by",
    "custom_referred_by",
    "custom_bill_no",
    "custom_narration",
)


@frappe.whitelist()
def list_sales_order(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Sales Orders with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_sales_order(name):
    """Get a single Sales Order with items, taxes, custom fields, linked DNs, and action flags."""
    res = get_doc_detail(DOCTYPE, name)
    if res.get("status") == "success":
        doc_data = res["data"]
        linked_dn_names = frappe.get_all(
            "Delivery Note Item",
            filters={"against_sales_order": name, "docstatus": ["!=", 2]},
            distinct=True,
            pluck="parent",
        )
        linked_dns = []
        if linked_dn_names:
            linked_dns = frappe.get_list(
                "Delivery Note",
                filters={"name": ["in", linked_dn_names]},
                fields=["name", "docstatus", "status", "posting_date", "grand_total", "custom_dc_no"],
                order_by="modified desc",
            )
        doc_data["linked_delivery_notes"] = linked_dns
        doc_data["can_create_delivery_note"] = (
            doc_data.get("docstatus") == 1
            and flt(doc_data.get("per_delivered")) < 100
            and doc_data.get("status") not in ("Closed", "On Hold", "Cancelled")
            and bool(frappe.has_permission("Delivery Note", "create"))
        )
    return res


@frappe.whitelist()
def create_sales_order(data=None):
    """Create a Draft Sales Order."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_sales_order(name, data=None):
    """Update a Draft Sales Order."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_sales_order(name):
    """Delete a Draft Sales Order."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_sales_order(name):
    """Submit a Draft Sales Order."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_sales_order(name):
    """Cancel a Submitted Sales Order."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def create_delivery_note_from_sales_order(sales_order=None, data=None, submit=0):
    """Create a Delivery Note (Draft by default, or Submitted when submit=1) mapped from a Submitted Sales Order."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    raw_body = parse_payload() if data is None else {}
    overrides = parse_payload(data) if data is not None else raw_body
    so_name = sales_order or raw_body.get("sales_order") or raw_body.get("name") or overrides.get("sales_order")
    should_submit = cint(submit or raw_body.get("submit") or overrides.get("submit"))

    if not so_name or not frappe.db.exists(DOCTYPE, so_name):
        return error_response(f"Sales Order '{so_name}' not found.", status_code=404)

    if not frappe.has_permission(DOCTYPE, "read", so_name):
        return error_response(f"Not permitted to view Sales Order '{so_name}'.", status_code=403)
    if not frappe.has_permission("Delivery Note", "create"):
        return error_response("Not permitted to create Delivery Note.", status_code=403)

    so_doc = frappe.get_doc(DOCTYPE, so_name)
    if so_doc.docstatus == 0:
        return error_response(
            f"Sales Order '{so_name}' is Draft. Submit it before creating a Delivery Note.",
            status_code=400,
        )
    if so_doc.docstatus == 2:
        return error_response(
            f"Cancelled Sales Order '{so_name}' cannot be converted to a Delivery Note.",
            status_code=400,
        )
    if so_doc.status in ("Closed", "On Hold"):
        return error_response(
            f"Sales Order '{so_name}' is {so_doc.status}. Re-open it before creating a Delivery Note.",
            status_code=400,
        )

    try:
        from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

        dn_doc = make_delivery_note(so_name)
        if not dn_doc.get("items"):
            return error_response(
                f"No pending items left to deliver for Sales Order '{so_name}'.",
                status_code=400,
            )

        # Ensure Bhandari custom item fields copy from SO Item -> DN Item
        so_item_map = {row.name: row for row in so_doc.items}
        item_overrides = {}
        if isinstance(overrides.get("items"), list):
            for ov in overrides["items"]:
                if ov.get("so_detail"):
                    item_overrides[ov["so_detail"]] = ov

        filtered_items = []
        for dn_item in dn_doc.items:
            so_item = so_item_map.get(dn_item.so_detail)
            if so_item:
                for cf in SO_TO_DN_ITEM_CUSTOM_FIELDS:
                    if dn_item.get(cf) in (None, "", 0) and so_item.get(cf) not in (None, ""):
                        dn_item.set(cf, so_item.get(cf))

            ov = item_overrides.get(dn_item.so_detail)
            if ov:
                if ov.get("qty") is not None:
                    new_qty = flt(ov["qty"])
                    if new_qty <= 0:
                        continue
                    dn_item.qty = new_qty
                if ov.get("warehouse"):
                    dn_item.warehouse = ov["warehouse"]
                for cf in SO_TO_DN_ITEM_CUSTOM_FIELDS:
                    if cf in ov and ov[cf] is not None:
                        dn_item.set(cf, ov[cf])
            filtered_items.append(dn_item)

        if not filtered_items:
            return error_response("At least one item with qty > 0 is required.", status_code=400)
        dn_doc.set("items", filtered_items)

        # Carry over helpful logistics hints from SO unless explicitly overridden
        if not overrides.get("custom_dispatch_by") and not dn_doc.get("custom_dispatch_by"):
            if so_doc.get("custom_dispatched_through"):
                dn_doc.custom_dispatch_by = so_doc.custom_dispatched_through

        if not overrides.get("custom_narration") and not dn_doc.get("custom_narration"):
            notes = []
            if so_doc.get("custom_destination"):
                notes.append(f"Destination: {so_doc.custom_destination}")
            if so_doc.get("custom_motor_vehicle_no"):
                notes.append(f"Vehicle: {so_doc.custom_motor_vehicle_no}")
            if so_doc.get("custom_terms_of_delivery"):
                notes.append(f"Terms: {so_doc.custom_terms_of_delivery}")
            if notes:
                dn_doc.custom_narration = " | ".join(notes)

        for field in DN_HEADER_OVERRIDE_FIELDS:
            if field in overrides and overrides[field] is not None:
                dn_doc.set(field, overrides[field])
        if overrides.get("posting_date") or overrides.get("posting_time"):
            dn_doc.set_posting_time = 1

        dn_doc.insert()
        if should_submit:
            if not frappe.has_permission("Delivery Note", "submit", dn_doc):
                frappe.db.rollback()
                return error_response("Not permitted to submit Delivery Note.", status_code=403)
            dn_doc.submit()

        frappe.db.commit()
        dn_doc.reload()
        return {"status": "success", "data": serialize_doc(dn_doc)}

    except frappe.PermissionError as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
