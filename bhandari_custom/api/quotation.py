# -*- coding: utf-8 -*-
import frappe
from frappe.utils import cint, flt, getdate, nowdate
from bhandari_custom.api.utils import (
    DOCTYPE_CONFIG,
    amend_doc,
    build_allowed_actions,
    cancel_doc,
    create_doc,
    delete_doc,
    error_response,
    get_default_warehouse,
    get_doc_detail,
    list_docs,
    parse_payload,
    require_login,
    serialize_doc,
    submit_doc,
    update_doc,
)

DOCTYPE = "Quotation"

QTN_TO_SO_HEADER_CUSTOM_FIELDS = tuple(DOCTYPE_CONFIG["Quotation"]["header_custom_fields"])
QTN_TO_SO_ITEM_CUSTOM_FIELDS = tuple(DOCTYPE_CONFIG["Quotation"]["item_custom_fields"])

SO_OVERRIDE_FIELDS = (
    "transaction_date",
    "delivery_date",
    "set_warehouse",
    "po_no",
    "po_date",
    "tc_name",
    "terms",
    "payment_terms_template",
) + QTN_TO_SO_HEADER_CUSTOM_FIELDS


@frappe.whitelist()
def list_quotation(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Quotations with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_quotation(name):
    """Get a single Quotation with items, taxes, custom fields, linked SOs, and action flags."""
    res = get_doc_detail(DOCTYPE, name)
    if res.get("status") == "success":
        doc_data = res["data"]
        linked_so_names = frappe.get_all(
            "Sales Order Item",
            filters={"prevdoc_docname": name, "docstatus": ["!=", 2]},
            distinct=True,
            pluck="parent",
        )
        linked_sos = []
        if linked_so_names:
            linked_sos = frappe.get_list(
                "Sales Order",
                filters={"name": ["in", linked_so_names]},
                fields=["name", "docstatus", "status", "transaction_date", "delivery_date", "grand_total"],
                order_by="modified desc",
            )
        doc_data["linked_sales_orders"] = linked_sos
        doc_data["can_create_sales_order"] = (
            doc_data.get("docstatus") == 1
            and doc_data.get("status") not in ("Ordered", "Lost", "Cancelled", "Expired")
            and bool(frappe.has_permission("Sales Order", "create"))
        )
        doc_data["allowed_actions"] = build_allowed_actions(doc_data)
    return res


@frappe.whitelist()
def create_quotation(data=None):
    """Create a Draft Quotation."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_quotation(name, data=None):
    """Update a Draft Quotation."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_quotation(name):
    """Delete a Draft Quotation."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_quotation(name):
    """Submit a Draft Quotation."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_quotation(name):
    """Cancel a Submitted Quotation."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def amend_quotation(name, data=None):
    """Amend a Cancelled Quotation into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)


@frappe.whitelist()
def create_sales_order_from_quotation(quotation=None, data=None, submit=0):
    """Create a Sales Order (Draft by default, or Submitted when submit=1) mapped from a Submitted Quotation."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    raw_body = parse_payload() if data is None else {}
    overrides = parse_payload(data) if data is not None else raw_body
    qtn_name = quotation or raw_body.get("quotation") or raw_body.get("name") or overrides.get("quotation")
    should_submit = cint(submit or raw_body.get("submit") or overrides.get("submit"))

    if not qtn_name or not frappe.db.exists(DOCTYPE, qtn_name):
        return error_response(f"Quotation '{qtn_name}' not found.", status_code=404)

    if not frappe.has_permission(DOCTYPE, "read", qtn_name):
        return error_response(f"Not permitted to view Quotation '{qtn_name}'.", status_code=403)
    if not frappe.has_permission("Sales Order", "create"):
        return error_response("Not permitted to create Sales Order.", status_code=403)

    qtn_doc = frappe.get_doc(DOCTYPE, qtn_name)
    if qtn_doc.docstatus == 0:
        return error_response(
            f"Quotation '{qtn_name}' is Draft. Submit it before creating a Sales Order.",
            status_code=400,
        )
    if qtn_doc.docstatus == 2:
        return error_response(
            f"Cancelled Quotation '{qtn_name}' cannot be converted to a Sales Order.",
            status_code=400,
        )
    if qtn_doc.status in ("Lost", "Ordered"):
        return error_response(
            f"Quotation '{qtn_name}' is already {qtn_doc.status}.",
            status_code=400,
        )

    try:
        from erpnext.selling.doctype.quotation.quotation import make_sales_order

        so_doc = make_sales_order(qtn_name)
        if not so_doc.get("items"):
            return error_response(
                f"No pending items left to order for Quotation '{qtn_name}'.",
                status_code=400,
            )

        # Ensure Bhandari header custom fields copy from Quotation -> Sales Order
        for cf in QTN_TO_SO_HEADER_CUSTOM_FIELDS:
            if so_doc.get(cf) in (None, "") and qtn_doc.get(cf) not in (None, ""):
                so_doc.set(cf, qtn_doc.get(cf))

        for field in SO_OVERRIDE_FIELDS:
            if field in overrides and overrides[field] is not None:
                so_doc.set(field, overrides[field])

        tx_date = str(so_doc.transaction_date or nowdate())
        del_date = str(so_doc.delivery_date or overrides.get("delivery_date") or tx_date)
        if getdate(del_date) < getdate(tx_date):
            del_date = tx_date
        so_doc.delivery_date = del_date

        default_wh = overrides.get("set_warehouse") or so_doc.get("set_warehouse") or get_default_warehouse(so_doc.company)
        if default_wh and not so_doc.get("set_warehouse"):
            so_doc.set_warehouse = default_wh

        # Copy custom item fields & handle optional per-row overrides (quotation_item -> qty/delivery_date/warehouse)
        qtn_item_map = {row.name: row for row in qtn_doc.items}
        item_overrides = {}
        if isinstance(overrides.get("items"), list):
            for ov in overrides["items"]:
                key = ov.get("quotation_item") or ov.get("prevdoc_detail_docname")
                if key:
                    item_overrides[key] = ov

        filtered_items = []
        for so_item in so_doc.items:
            src_key = so_item.get("quotation_item")
            qtn_item = qtn_item_map.get(src_key)
            if qtn_item:
                for cf in QTN_TO_SO_ITEM_CUSTOM_FIELDS:
                    if so_item.get(cf) in (None, "", 0) and qtn_item.get(cf) not in (None, ""):
                        so_item.set(cf, qtn_item.get(cf))

            if not so_item.get("delivery_date") or getdate(so_item.get("delivery_date")) < getdate(tx_date):
                so_item.delivery_date = del_date
            if not so_item.get("warehouse") and default_wh:
                so_item.warehouse = default_wh

            ov = item_overrides.get(src_key)
            if ov:
                if ov.get("qty") is not None:
                    new_qty = flt(ov["qty"])
                    if new_qty <= 0:
                        continue
                    so_item.qty = new_qty
                if ov.get("delivery_date"):
                    so_item.delivery_date = ov["delivery_date"]
                if ov.get("warehouse"):
                    so_item.warehouse = ov["warehouse"]
                for cf in QTN_TO_SO_ITEM_CUSTOM_FIELDS:
                    if cf in ov and ov[cf] is not None:
                        so_item.set(cf, ov[cf])

            filtered_items.append(so_item)

        if not filtered_items:
            return error_response("At least one item with qty > 0 is required.", status_code=400)
        so_doc.set("items", filtered_items)

        so_doc.insert()
        if should_submit:
            if not frappe.has_permission("Sales Order", "submit", so_doc):
                frappe.db.rollback()
                return error_response("Not permitted to submit Sales Order.", status_code=403)
            so_doc.submit()

        frappe.db.commit()
        so_doc.reload()
        return {"status": "success", "data": serialize_doc(so_doc)}

    except frappe.PermissionError as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
