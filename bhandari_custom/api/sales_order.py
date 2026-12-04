# -*- coding: utf-8 -*-
import frappe
from frappe.utils import cint, flt
from bhandari_custom.api.utils import (
    DOCTYPE_CONFIG,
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

DOCTYPE = "Sales Order"

SO_TO_DN_ITEM_CUSTOM_FIELDS = tuple(DOCTYPE_CONFIG["Delivery Note"]["item_custom_fields"])
SO_TO_SI_ITEM_CUSTOM_FIELDS = tuple(DOCTYPE_CONFIG["Sales Invoice"]["item_custom_fields"])
SO_TO_SI_HEADER_CUSTOM_FIELDS = (
    "custom_dispatch_doc_no",
    "custom_dispatched_through",
    "custom_destination",
    "custom_other_references",
    "custom_terms_of_delivery",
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

SI_HEADER_OVERRIDE_FIELDS = (
    "posting_date",
    "posting_time",
    "due_date",
    "set_warehouse",
    "update_stock",
    "custom_shipping_date",
    "remarks",
) + SO_TO_SI_HEADER_CUSTOM_FIELDS


def _apply_so_item_overrides_and_custom_fields(so_doc, target_doc, overrides, custom_fields):
    """Copy Bhandari custom item fields from SO Item and apply optional partial qty/warehouse overrides."""
    so_item_map = {row.name: row for row in so_doc.items}
    item_overrides = {}
    if isinstance(overrides.get("items"), list):
        for ov in overrides["items"]:
            if ov.get("so_detail"):
                item_overrides[ov["so_detail"]] = ov

    filtered_items = []
    for target_item in target_doc.items:
        so_item = so_item_map.get(target_item.so_detail)
        if so_item:
            for cf in custom_fields:
                if target_item.get(cf) in (None, "", 0) and so_item.get(cf) not in (None, ""):
                    target_item.set(cf, so_item.get(cf))

        ov = item_overrides.get(target_item.so_detail)
        if ov:
            if ov.get("qty") is not None:
                new_qty = flt(ov["qty"])
                if new_qty <= 0:
                    continue
                target_item.qty = new_qty
            if ov.get("warehouse"):
                target_item.warehouse = ov["warehouse"]
            for cf in custom_fields:
                if cf in ov and ov[cf] is not None:
                    target_item.set(cf, ov[cf])
        filtered_items.append(target_item)

    if not filtered_items:
        frappe.throw("At least one item with qty > 0 is required.")
    target_doc.set("items", filtered_items)


def _validate_so_for_conversion(so_name, target_doctype):
    """Validate SO exists, user permissions, and Submitted/open status before mapping."""
    if not so_name or not frappe.db.exists(DOCTYPE, so_name):
        return None, error_response(f"Sales Order '{so_name}' not found.", status_code=404)

    if not frappe.has_permission(DOCTYPE, "read", so_name):
        return None, error_response(f"Not permitted to view Sales Order '{so_name}'.", status_code=403)
    if not frappe.has_permission(target_doctype, "create"):
        return None, error_response(f"Not permitted to create {target_doctype}.", status_code=403)

    so_doc = frappe.get_doc(DOCTYPE, so_name)
    if so_doc.docstatus == 0:
        return None, error_response(
            f"Sales Order '{so_name}' is Draft. Submit it before creating a {target_doctype}.",
            status_code=400,
        )
    if so_doc.docstatus == 2:
        return None, error_response(
            f"Cancelled Sales Order '{so_name}' cannot be converted to a {target_doctype}.",
            status_code=400,
        )
    if so_doc.status in ("Closed", "On Hold"):
        return None, error_response(
            f"Sales Order '{so_name}' is {so_doc.status}. Re-open it before creating a {target_doctype}.",
            status_code=400,
        )
    return so_doc, None


@frappe.whitelist()
def list_sales_order(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Sales Orders with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_sales_order(name):
    """Get a single Sales Order with items, taxes, custom fields, linked DNs/SIs, and action flags."""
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

        linked_si_names = frappe.get_all(
            "Sales Invoice Item",
            filters={"sales_order": name, "docstatus": ["!=", 2]},
            distinct=True,
            pluck="parent",
        )
        linked_sis = []
        if linked_si_names:
            linked_sis = frappe.get_list(
                "Sales Invoice",
                filters={"name": ["in", linked_si_names]},
                fields=["name", "docstatus", "status", "posting_date", "grand_total", "outstanding_amount"],
                order_by="modified desc",
            )
        doc_data["linked_sales_invoices"] = linked_sis
        doc_data["can_create_sales_invoice"] = (
            doc_data.get("docstatus") == 1
            and flt(doc_data.get("per_billed")) < 100
            and doc_data.get("status") not in ("Closed", "On Hold", "Cancelled")
            and bool(frappe.has_permission("Sales Invoice", "create"))
        )
        doc_data["allowed_actions"] = build_allowed_actions(doc_data)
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
def amend_sales_order(name, data=None):
    """Amend a Cancelled Sales Order into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)


@frappe.whitelist()
def create_delivery_note_from_sales_order(sales_order=None, data=None, submit=0):
    """Create a Delivery Note (Draft by default, or Submitted when submit=1) mapped from a Submitted Sales Order."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    raw_body = parse_payload() if data is None else {}
    overrides = parse_payload(data) if data is not None else raw_body
    so_name = sales_order or raw_body.get("sales_order") or raw_body.get("name") or overrides.get("sales_order")
    should_submit = cint(submit or raw_body.get("submit") or overrides.get("submit"))

    so_doc, err = _validate_so_for_conversion(so_name, "Delivery Note")
    if err:
        return err

    try:
        from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note

        dn_doc = make_delivery_note(so_name)
        if not dn_doc.get("items"):
            return error_response(
                f"No pending items left to deliver for Sales Order '{so_name}'.",
                status_code=400,
            )

        _apply_so_item_overrides_and_custom_fields(so_doc, dn_doc, overrides, SO_TO_DN_ITEM_CUSTOM_FIELDS)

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


@frappe.whitelist()
def create_sales_invoice_from_sales_order(sales_order=None, data=None, submit=0):
    """Create a Sales Invoice (Draft by default, or Submitted when submit=1) mapped from a Submitted Sales Order."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    raw_body = parse_payload() if data is None else {}
    overrides = parse_payload(data) if data is not None else raw_body
    so_name = sales_order or raw_body.get("sales_order") or raw_body.get("name") or overrides.get("sales_order")
    should_submit = cint(submit or raw_body.get("submit") or overrides.get("submit"))

    so_doc, err = _validate_so_for_conversion(so_name, "Sales Invoice")
    if err:
        return err

    try:
        from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice

        si_doc = make_sales_invoice(so_name)
        if not si_doc.get("items"):
            return error_response(
                f"No pending items left to bill for Sales Order '{so_name}'.",
                status_code=400,
            )

        _apply_so_item_overrides_and_custom_fields(so_doc, si_doc, overrides, SO_TO_SI_ITEM_CUSTOM_FIELDS)

        for cf in SO_TO_SI_HEADER_CUSTOM_FIELDS:
            if si_doc.get(cf) in (None, "") and so_doc.get(cf) not in (None, ""):
                si_doc.set(cf, so_doc.get(cf))

        for field in SI_HEADER_OVERRIDE_FIELDS:
            if field in overrides and overrides[field] is not None:
                if field == "update_stock":
                    si_doc.set(field, cint(overrides[field]))
                else:
                    si_doc.set(field, overrides[field])
        if overrides.get("posting_date") or overrides.get("posting_time"):
            si_doc.set_posting_time = 1

        si_doc.insert()
        if should_submit:
            if not frappe.has_permission("Sales Invoice", "submit", si_doc):
                frappe.db.rollback()
                return error_response("Not permitted to submit Sales Invoice.", status_code=403)
            si_doc.submit()

        frappe.db.commit()
        si_doc.reload()
        return {"status": "success", "data": serialize_doc(si_doc)}

    except frappe.PermissionError as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
