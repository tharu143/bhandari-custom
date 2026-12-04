# -*- coding: utf-8 -*-
import json
import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate, nowtime, add_days, getdate, strip_html_tags

DEFAULT_COMPANY = "BHANDARI AGENCIES PRIVATE LIMITED"
DEFAULT_PRICE_LIST = "Standard Selling"
DEFAULT_BUYING_PRICE_LIST = "Standard Buying"
DEFAULT_CURRENCY = "INR"

PROTECTED_FIELDS = {
    "name", "doctype", "docstatus", "owner", "creation", "modified", "modified_by",
    "idx", "naming_series", "_user_tags", "_comments", "_assign", "_liked_by",
}

DOCTYPE_CONFIG = {
    "Sales Order": {
        "party_field": "customer",
        "party_name_field": "customer_name",
        "has_set_warehouse": True,
        "has_alt_units": True,
        "date_field": "transaction_date",
        "secondary_date_field": "delivery_date",
        "search_custom_fields": ["custom_dispatch_doc_no", "custom_other_references"],
        "header_custom_fields": [
            "custom_delivery_note_nos",
            "custom_dispatch_doc_no",
            "custom_dispatched_through",
            "custom_destination",
            "custom_carrier_name",
            "custom_bill_of_lading_no",
            "custom_bill_of_lading_date",
            "custom_motor_vehicle_no",
            "custom_other_references",
            "custom_terms_of_delivery",
        ],
        "item_custom_fields": [
            "custom_size",
            "custom_length",
            "custom_width",
            "custom_nos",
            "custom_alt_units",
            "custom_item_narration",
        ],
        "list_fields": [
            "name", "docstatus", "status", "company", "customer", "customer_name",
            "transaction_date", "delivery_date", "set_warehouse", "selling_price_list",
            "net_total", "total_taxes_and_charges", "grand_total", "currency",
            "custom_dispatch_doc_no", "custom_dispatched_through", "custom_destination",
            "custom_motor_vehicle_no", "custom_other_references", "modified", "creation",
        ],
    },
    "Quotation": {
        "party_field": "party_name",
        "party_name_field": "customer_name",
        "has_set_warehouse": False,
        "has_alt_units": True,
        "date_field": "transaction_date",
        "secondary_date_field": "valid_till",
        "search_custom_fields": ["custom_dispatch_doc_no", "custom_other_references"],
        "header_custom_fields": [
            "custom_delivery_note_nos",
            "custom_dispatch_doc_no",
            "custom_dispatched_through",
            "custom_destination",
            "custom_carrier_name",
            "custom_bill_of_lading_no",
            "custom_bill_of_lading_date",
            "custom_motor_vehicle_no",
            "custom_other_references",
            "custom_terms_of_delivery",
        ],
        "item_custom_fields": [
            "custom_size",
            "custom_length",
            "custom_width",
            "custom_nos",
            "custom_alt_units",
            "custom_item_narration",
        ],
        "list_fields": [
            "name", "docstatus", "status", "company", "quotation_to", "party_name",
            "customer_name", "transaction_date", "valid_till", "selling_price_list",
            "net_total", "total_taxes_and_charges", "grand_total", "currency",
            "custom_dispatch_doc_no", "custom_dispatched_through", "custom_destination",
            "custom_motor_vehicle_no", "custom_other_references", "modified", "creation",
        ],
    },
    "Sales Invoice": {
        "party_field": "customer",
        "party_name_field": "customer_name",
        "has_set_warehouse": True,
        "has_alt_units": True,
        "date_field": "posting_date",
        "secondary_date_field": "due_date",
        "search_custom_fields": ["custom_dispatch_doc_no", "custom_other_references"],
        "header_custom_fields": [
            "custom_dispatch_doc_no",
            "custom_dispatched_through",
            "custom_destination",
            "custom_shipping_date",
            "custom_other_references",
            "custom_terms_of_delivery",
        ],
        "item_custom_fields": [
            "custom_size",
            "custom_length",
            "custom_width",
            "custom_nos",
            "custom_alt_units",
            "custom_item_narration",
        ],
        "list_fields": [
            "name", "docstatus", "status", "company", "customer", "customer_name",
            "posting_date", "due_date", "set_warehouse", "selling_price_list",
            "update_stock", "net_total", "total_taxes_and_charges", "grand_total",
            "outstanding_amount", "currency", "custom_dispatch_doc_no",
            "custom_dispatched_through", "custom_destination", "custom_shipping_date",
            "custom_other_references", "modified", "creation",
        ],
    },
    "Delivery Note": {
        "party_field": "customer",
        "party_name_field": "customer_name",
        "has_set_warehouse": True,
        "has_alt_units": False,
        "date_field": "posting_date",
        "secondary_date_field": None,
        "search_custom_fields": ["custom_dc_no", "custom_bill_no"],
        "header_custom_fields": [
            "custom_dc_no",
            "custom_dispatch_by",
            "custom_dispatch_time",
            "custom_verified_by",
            "custom_packed_by",
            "custom_referred_by",
            "custom_bill_no",
            "custom_narration",
        ],
        "item_custom_fields": [
            "custom_size",
            "custom_length",
            "custom_width",
            "custom_nos",
            "custom_item_narration",
        ],
        "list_fields": [
            "name", "docstatus", "status", "company", "customer", "customer_name",
            "posting_date", "posting_time", "set_warehouse", "selling_price_list",
            "net_total", "total_taxes_and_charges", "grand_total", "currency",
            "custom_dc_no", "custom_dispatch_by", "custom_dispatch_time",
            "custom_verified_by", "custom_packed_by", "custom_referred_by",
            "custom_bill_no", "custom_narration", "modified", "creation",
        ],
    },
    "Material Request": {
        "party_field": None,
        "party_name_field": None,
        "has_set_warehouse": True,
        "has_alt_units": False,
        "date_field": "transaction_date",
        "secondary_date_field": "schedule_date",
        "search_fields": ["name", "material_request_type", "set_warehouse", "title"],
        "search_custom_fields": [],
        "header_custom_fields": [],
        "item_custom_fields": [],
        "list_fields": [
            "name", "docstatus", "status", "title", "material_request_type",
            "company", "transaction_date", "schedule_date", "set_warehouse",
            "set_from_warehouse", "customer", "per_ordered", "per_received",
            "transfer_status", "modified", "creation",
        ],
    },
    "Purchase Order": {
        "party_field": "supplier",
        "party_name_field": "supplier_name",
        "has_set_warehouse": True,
        "has_alt_units": False,
        "date_field": "transaction_date",
        "secondary_date_field": "schedule_date",
        "search_fields": ["name", "supplier", "supplier_name", "ref_sq"],
        "search_custom_fields": [],
        "header_custom_fields": [],
        "item_custom_fields": [],
        "list_fields": [
            "name", "docstatus", "status", "company", "supplier", "supplier_name",
            "transaction_date", "schedule_date", "set_warehouse", "buying_price_list",
            "currency", "net_total", "total_taxes_and_charges", "grand_total",
            "per_received", "per_billed", "payment_terms_template", "tc_name",
            "modified", "creation",
        ],
    },
    "Payment Entry": {
        "party_field": "party",
        "party_name_field": "party_name",
        "has_set_warehouse": False,
        "has_alt_units": False,
        "date_field": "posting_date",
        "secondary_date_field": None,
        "search_fields": ["name", "party", "party_name", "mode_of_payment", "reference_no", "remarks"],
        "search_custom_fields": [],
        "header_custom_fields": [],
        "item_custom_fields": [],
        "list_fields": [
            "name", "docstatus", "status", "company", "payment_type", "mode_of_payment",
            "party_type", "party", "party_name", "posting_date", "paid_from",
            "paid_to", "paid_from_account_currency", "paid_to_account_currency",
            "paid_amount", "received_amount", "total_allocated_amount",
            "unallocated_amount", "reference_no", "reference_date", "remarks",
            "modified", "creation",
        ],
    },
    "Journal Entry": {
        "party_field": None,
        "party_name_field": None,
        "has_set_warehouse": False,
        "has_alt_units": False,
        "date_field": "posting_date",
        "secondary_date_field": None,
        "search_fields": ["name", "voucher_type", "title", "user_remark", "cheque_no"],
        "search_custom_fields": [],
        "header_custom_fields": [],
        "item_custom_fields": [],
        "list_fields": [
            "name", "docstatus", "voucher_type", "title", "company", "posting_date",
            "multi_currency", "total_debit", "total_credit", "difference",
            "total_amount", "total_amount_currency", "cheque_no", "cheque_date",
            "user_remark", "modified", "creation",
        ],
    },
    "Timesheet": {
        "party_field": "employee",
        "party_name_field": "employee_name",
        "has_set_warehouse": False,
        "has_alt_units": False,
        "date_field": "start_date",
        "secondary_date_field": "end_date",
        "search_fields": ["name", "employee", "employee_name", "parent_project", "customer", "title"],
        "search_custom_fields": [],
        "header_custom_fields": [],
        "item_custom_fields": [],
        "list_fields": [
            "name", "docstatus", "status", "title", "company", "employee",
            "employee_name", "department", "parent_project", "customer",
            "start_date", "end_date", "total_hours", "total_billable_hours",
            "total_billable_amount", "currency", "note", "modified", "creation",
        ],
    },
}


def error_response(message, status_code=400, error_code=None):
    """Return a clean plain-text JSON error payload with an explicit HTTP status code and error_code."""
    frappe.local.response["http_status_code"] = status_code
    clean_msg = strip_html_tags(str(message)).strip()
    if not error_code:
        error_code = (
            "AUTH_REQUIRED" if status_code == 401
            else "PERMISSION_DENIED" if status_code == 403
            else "NOT_FOUND" if status_code == 404
            else "SERVICE_UNAVAILABLE" if status_code == 503
            else "VALIDATION_ERROR"
        )
    return {"status": "error", "error_code": error_code, "message": clean_msg}


def require_login():
    """Verify the request is authenticated and not running as Guest."""
    if frappe.session.user == "Guest":
        frappe.local.response["http_status_code"] = 401
        return False
    return True


def parse_payload(data=None):
    """Parse JSON string/dict from argument or raw HTTP request body."""
    if data is None:
        if frappe.request and frappe.request.data:
            try:
                body = json.loads(frappe.request.data)
                if isinstance(body, dict) and "data" in body and isinstance(body["data"], (dict, str)):
                    data = body["data"]
                else:
                    data = body
            except Exception:
                data = dict(frappe.local.form_dict or {})
        else:
            data = dict(frappe.local.form_dict or {})

    if isinstance(data, str):
        data = json.loads(data)

    if not isinstance(data, dict):
        return {}
    return dict(data)


def get_doctype_permissions(doctype, doc=None):
    """Return current user's effective Frappe role permissions for a DocType or specific Document."""
    return {
        "read": bool(frappe.has_permission(doctype, "read", doc=doc)),
        "create": bool(frappe.has_permission(doctype, "create")),
        "write": bool(frappe.has_permission(doctype, "write", doc=doc)),
        "delete": bool(frappe.has_permission(doctype, "delete", doc=doc)),
        "submit": bool(frappe.has_permission(doctype, "submit", doc=doc)),
        "cancel": bool(frappe.has_permission(doctype, "cancel", doc=doc)),
        "amend": bool(frappe.has_permission(doctype, "amend", doc=doc)),
        "print": bool(frappe.has_permission(doctype, "print", doc=doc)),
    }


def get_default_warehouse(company=DEFAULT_COMPANY):
    """Return a non-group active warehouse for the given company."""
    preferred = frappe.db.get_value(
        "Warehouse",
        {"company": company, "is_group": 0, "disabled": 0, "warehouse_name": "Stores"},
        "name",
    )
    if preferred:
        return preferred
    return frappe.db.get_value(
        "Warehouse",
        {"company": company, "is_group": 0, "disabled": 0},
        "name",
    )


def get_item_rate_map(item_codes, price_list=DEFAULT_PRICE_LIST, selling=1, buying=0):
    """Batch-resolve item rates from Item Price with Item.standard_rate/last_purchase_rate fallback."""
    if not item_codes:
        return {}

    rate_map = {}
    price_filters = {
        "item_code": ["in", list(item_codes)],
        "price_list": price_list,
    }
    if selling and not buying:
        price_filters["selling"] = 1
    elif buying and not selling:
        price_filters["buying"] = 1

    prices = frappe.get_all(
        "Item Price",
        filters=price_filters,
        fields=["item_code", "price_list_rate"],
        order_by="modified desc",
    )
    for row in prices:
        if row.item_code not in rate_map:
            rate_map[row.item_code] = flt(row.price_list_rate)

    missing = [code for code in item_codes if code not in rate_map]
    if missing:
        items = frappe.get_all(
            "Item",
            filters={"name": ["in", missing]},
            fields=["name", "standard_rate", "last_purchase_rate"],
        )
        for item in items:
            fallback = item.last_purchase_rate if buying and flt(item.last_purchase_rate) > 0 else item.standard_rate
            rate_map[item.name] = flt(fallback)

    return rate_map


def get_item_selling_rate_map(item_codes, price_list=DEFAULT_PRICE_LIST):
    """Batch-resolve selling rates from Item Price with Item.standard_rate fallback."""
    return get_item_rate_map(item_codes, price_list=price_list, selling=1, buying=0)


def get_item_buying_rate_map(item_codes, price_list=DEFAULT_BUYING_PRICE_LIST):
    """Batch-resolve buying rates from Item Price with Item fallback."""
    return get_item_rate_map(item_codes, price_list=price_list, selling=0, buying=1)


def get_item_selling_rate(item_code, price_list=DEFAULT_PRICE_LIST):
    """Resolve selling rate for a single item from Item Price or Item.standard_rate."""
    return get_item_selling_rate_map([item_code], price_list=price_list).get(item_code, 0.0)


def build_allowed_actions(doc_data):
    """Build ordered list of allowed action keys for mobile UI buttons based on docstatus & role permissions."""
    actions = []
    if doc_data.get("can_edit"):
        actions.append("edit")
    if doc_data.get("can_submit"):
        actions.append("submit")
    if doc_data.get("can_delete"):
        actions.append("delete")
    if doc_data.get("can_cancel"):
        actions.append("cancel")
    if doc_data.get("can_amend"):
        actions.append("amend")
    if doc_data.get("can_create_sales_order"):
        actions.append("create_sales_order")
    if doc_data.get("can_create_delivery_note"):
        actions.append("create_delivery_note")
    if doc_data.get("can_create_sales_invoice"):
        actions.append("create_sales_invoice")
    if doc_data.get("can_create_payment_entry"):
        actions.append("create_payment_entry")
    if doc_data.get("can_stop"):
        actions.append("stop")
    if doc_data.get("can_hold"):
        actions.append("hold")
    if doc_data.get("can_close"):
        actions.append("close")
    if doc_data.get("can_reopen"):
        actions.append("reopen")
    if doc_data.get("permissions", {}).get("print"):
        actions.append("print")
    return actions


def serialize_doc(doc):
    """Serialize a Frappe Document with capability flags, amend links, and role permissions for mobile UI actions."""
    data = doc.as_dict()
    perms = get_doctype_permissions(doc.doctype, doc=doc)
    already_amended = None
    if doc.docstatus == 2:
        already_amended = frappe.db.get_value(doc.doctype, {"amended_from": doc.name}, "name")

    data["permissions"] = perms
    data["can_edit"] = doc.docstatus == 0 and perms["write"]
    data["can_submit"] = doc.docstatus == 0 and perms["submit"]
    data["can_delete"] = doc.docstatus == 0 and perms["delete"]
    data["can_cancel"] = doc.docstatus == 1 and perms["cancel"]
    data["can_amend"] = doc.docstatus == 2 and perms["amend"] and not already_amended
    data["amended_from"] = doc.get("amended_from")
    data["amended_to"] = already_amended
    data["allowed_actions"] = build_allowed_actions(data)
    return data


def _build_search_filters(doctype, search):
    """Build or_filters across document ID, party/title fields, and configured custom fields."""
    if not search:
        return None
    cfg = DOCTYPE_CONFIG[doctype]
    term = f"%{search.strip()}%"
    fields = cfg.get("search_fields")
    if fields:
        or_filters = [[doctype, f, "like", term] for f in fields]
    else:
        or_filters = [[doctype, "name", "like", term]]
        if cfg.get("party_name_field"):
            or_filters.append([doctype, cfg["party_name_field"], "like", term])
        if cfg.get("party_field"):
            or_filters.append([doctype, cfg["party_field"], "like", term])
    for cf in cfg.get("search_custom_fields", []):
        or_filters.append([doctype, cf, "like", term])
    return or_filters


def _filter_names_by_warehouse(doctype, warehouse):
    """Return matching document names matching either header set_warehouse or child item warehouse."""
    cfg = DOCTYPE_CONFIG[doctype]
    child_doctype = f"{doctype} Item"
    child_parents = frappe.get_all(
        child_doctype,
        filters={"warehouse": warehouse},
        pluck="parent",
    )
    names = set(child_parents or [])
    if cfg.get("has_set_warehouse"):
        header_parents = frappe.get_all(
            doctype,
            filters={"set_warehouse": warehouse},
            pluck="name",
        )
        names.update(header_parents or [])
    return list(names)


def apply_status_filter(filters, status):
    """Apply Draft/Submitted/Cancelled or status string filter cleanly without workflow_state."""
    if status and str(status).strip() and str(status).strip().lower() != "all":
        st = str(status).strip()
        if st == "Draft":
            filters["docstatus"] = 0
        elif st == "Submitted":
            filters["docstatus"] = 1
        elif st == "Cancelled":
            filters["docstatus"] = 2
        else:
            filters["status"] = st


def list_docs(doctype, status=None, search=None, warehouse=None, limit=30, offset=0, extra_filters=None):
    """List documents with safe role-scoped permission filtering, status, search, and warehouse filters."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not frappe.has_permission(doctype, "read"):
        return error_response(f"Not permitted to view {doctype}.", status_code=403)

    cfg = DOCTYPE_CONFIG[doctype]
    limit = min(max(cint(limit) or 30, 1), 200)
    offset = max(cint(offset) or 0, 0)

    filters = dict(extra_filters or {})
    apply_status_filter(filters, status)

    if warehouse and str(warehouse).strip():
        wh_names = _filter_names_by_warehouse(doctype, str(warehouse).strip())
        if not wh_names:
            return {
                "status": "success",
                "data": [],
                "total": 0,
                "limit": limit,
                "offset": offset,
                "permissions": get_doctype_permissions(doctype),
            }
        filters["name"] = ["in", wh_names]

    or_filters = _build_search_filters(doctype, search)

    rows = frappe.get_list(
        doctype,
        filters=filters,
        or_filters=or_filters,
        fields=cfg["list_fields"],
        order_by="modified desc",
        start=offset,
        page_length=limit,
    )
    count_res = frappe.get_list(
        doctype,
        filters=filters,
        or_filters=or_filters,
        fields=[{"COUNT": "*", "as": "total"}],
    )
    total = cint(count_res[0].get("total")) if count_res else len(rows)

    return {
        "status": "success",
        "data": rows,
        "total": total,
        "limit": limit,
        "offset": offset,
        "permissions": get_doctype_permissions(doctype),
    }


def get_doc_detail(doctype, name):
    """Fetch full document details, child tables, custom fields, attachments, connections, and action flags."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(doctype, name):
        return error_response(f"{doctype} '{name}' not found.", status_code=404)

    doc = frappe.get_doc(doctype, name)
    if not frappe.has_permission(doctype, "read", doc):
        return error_response(f"Not permitted to view {doctype} '{name}'.", status_code=403)

    from bhandari_custom.api.actions import fetch_doc_attachments, fetch_doc_connections

    data = serialize_doc(doc)
    attachments = fetch_doc_attachments(doctype, name)
    data["attachments"] = attachments
    data["attachments_count"] = len(attachments)
    data["has_attachments"] = len(attachments) > 0
    data["connections"] = fetch_doc_connections(doc)
    return {"status": "success", "data": data}


def _prepare_items(doctype, raw_items, company, price_list, default_warehouse, header_delivery_date=None):
    """Normalize and validate child item rows including Bhandari custom fields."""
    cfg = DOCTYPE_CONFIG[doctype]
    if not raw_items or not isinstance(raw_items, list):
        frappe.throw(_("At least one item is required."))

    is_buying = doctype == "Purchase Order"
    item_codes = [row.get("item_code") for row in raw_items if row.get("item_code")]
    rate_map = (
        get_item_buying_rate_map(item_codes, price_list=price_list)
        if is_buying
        else get_item_selling_rate_map(item_codes, price_list=price_list)
    )
    item_meta_rows = frappe.get_all(
        "Item",
        filters={"name": ["in", item_codes]},
        fields=["name", "item_name", "stock_uom", "is_stock_item"],
    ) if item_codes else []
    item_meta = {r.name: r for r in item_meta_rows}

    prepared = []
    for idx, raw in enumerate(raw_items, 1):
        item_code = raw.get("item_code")
        if not item_code:
            frappe.throw(_("Row {0}: item_code is required.").format(idx))
        if item_code not in item_meta:
            frappe.throw(_("Row {0}: Item '{1}' does not exist.").format(idx, item_code))

        qty = flt(raw.get("qty"))
        if qty <= 0:
            frappe.throw(_("Row {0}: Qty must be greater than 0.").format(idx))

        meta = item_meta[item_code]
        row_data = {
            "item_code": item_code,
            "item_name": raw.get("item_name") or meta.item_name,
            "qty": qty,
            "uom": raw.get("uom") or meta.stock_uom,
            "stock_uom": meta.stock_uom,
        }

        if raw.get("description") is not None:
            row_data["description"] = raw.get("description")

        if doctype != "Material Request":
            if raw.get("rate") is not None:
                row_data["rate"] = flt(raw.get("rate"))
            else:
                row_data["rate"] = flt(rate_map.get(item_code, 0.0))

            if raw.get("price_list_rate") is not None:
                row_data["price_list_rate"] = flt(raw.get("price_list_rate"))
            elif row_data["rate"]:
                row_data["price_list_rate"] = row_data["rate"]
        elif raw.get("rate") is not None:
            row_data["rate"] = flt(raw.get("rate"))

        for num_field in ("discount_percentage", "discount_amount", "conversion_factor"):
            if raw.get(num_field) is not None:
                row_data[num_field] = flt(raw[num_field])

        wh = raw.get("warehouse") or default_warehouse
        if wh:
            row_data["warehouse"] = wh
        if raw.get("from_warehouse"):
            row_data["from_warehouse"] = raw["from_warehouse"]

        for opt_link in ("cost_center", "project", "expense_account", "material_request", "material_request_item", "sales_order"):
            if raw.get(opt_link):
                row_data[opt_link] = raw[opt_link]

        if doctype == "Sales Order":
            row_data["delivery_date"] = raw.get("delivery_date") or header_delivery_date or nowdate()
        elif doctype in ("Material Request", "Purchase Order"):
            row_data["schedule_date"] = raw.get("schedule_date") or header_delivery_date or nowdate()

        for cf in cfg.get("item_custom_fields", []):
            if cf in raw and raw[cf] is not None:
                if cf in ("custom_length", "custom_width", "custom_nos"):
                    row_data[cf] = flt(raw[cf])
                else:
                    row_data[cf] = raw[cf]

        prepared.append(row_data)

    return prepared


def _prepare_taxes(data):
    """Normalize explicit taxes child rows or convenience tax_account/tax_rate parameters."""
    if "taxes" in data and isinstance(data["taxes"], list):
        taxes = []
        for t in data["taxes"]:
            if not t.get("account_head"):
                continue
            rate = flt(t.get("rate"))
            taxes.append({
                "charge_type": t.get("charge_type") or "On Net Total",
                "account_head": t["account_head"],
                "rate": rate,
                "description": t.get("description") or f"{t['account_head']} ({rate}%)",
            })
        return taxes

    if data.get("tax_account") and flt(data.get("tax_rate")) > 0:
        rate = flt(data.get("tax_rate"))
        account_head = data["tax_account"]
        return [{
            "charge_type": "On Net Total",
            "account_head": account_head,
            "rate": rate,
            "description": f"{account_head} ({rate}%)",
        }]

    return None


def _apply_header_fields(doc, doctype, payload, is_create=False):
    """Apply standard and custom header fields cleanly onto the document."""
    cfg = DOCTYPE_CONFIG[doctype]

    if is_create:
        company = payload.get("company") or DEFAULT_COMPANY
        doc.company = company
        if hasattr(doc, "currency"):
            doc.currency = payload.get("currency") or DEFAULT_CURRENCY

        if doctype == "Sales Order":
            doc.selling_price_list = payload.get("selling_price_list") or DEFAULT_PRICE_LIST
            tx_date = payload.get("transaction_date") or nowdate()
            del_date = payload.get("delivery_date") or tx_date
            if getdate(del_date) < getdate(tx_date):
                del_date = tx_date
            doc.transaction_date = tx_date
            doc.delivery_date = del_date
            doc.customer = payload.get("customer")

        elif doctype == "Quotation":
            doc.selling_price_list = payload.get("selling_price_list") or DEFAULT_PRICE_LIST
            tx_date = payload.get("transaction_date") or nowdate()
            valid_till = payload.get("valid_till") or add_days(tx_date, 30)
            doc.quotation_to = payload.get("quotation_to") or "Customer"
            doc.party_name = payload.get("party_name") or payload.get("customer")
            doc.order_type = payload.get("order_type") or "Sales"
            doc.transaction_date = tx_date
            doc.valid_till = valid_till

        elif doctype == "Sales Invoice":
            doc.selling_price_list = payload.get("selling_price_list") or DEFAULT_PRICE_LIST
            post_date = payload.get("posting_date") or nowdate()
            due_date = payload.get("due_date") or post_date
            doc.customer = payload.get("customer")
            doc.posting_date = post_date
            doc.due_date = due_date
            doc.set_posting_time = 1 if payload.get("posting_date") or payload.get("posting_time") else 0
            if payload.get("posting_time"):
                doc.posting_time = payload.get("posting_time")
            if payload.get("update_stock") is not None:
                doc.update_stock = cint(payload.get("update_stock"))

        elif doctype == "Delivery Note":
            doc.selling_price_list = payload.get("selling_price_list") or DEFAULT_PRICE_LIST
            post_date = payload.get("posting_date") or nowdate()
            doc.customer = payload.get("customer")
            doc.posting_date = post_date
            doc.posting_time = payload.get("posting_time") or nowtime()
            doc.set_posting_time = 1 if payload.get("posting_date") or payload.get("posting_time") else 0

        elif doctype == "Material Request":
            tx_date = payload.get("transaction_date") or nowdate()
            sched_date = payload.get("schedule_date") or tx_date
            if getdate(sched_date) < getdate(tx_date):
                sched_date = tx_date
            doc.material_request_type = payload.get("material_request_type") or "Purchase"
            doc.transaction_date = tx_date
            doc.schedule_date = sched_date
            if payload.get("set_from_warehouse"):
                doc.set_from_warehouse = payload["set_from_warehouse"]
            if payload.get("customer"):
                doc.customer = payload["customer"]

        elif doctype == "Purchase Order":
            doc.buying_price_list = payload.get("buying_price_list") or DEFAULT_BUYING_PRICE_LIST
            tx_date = payload.get("transaction_date") or nowdate()
            sched_date = payload.get("schedule_date") or tx_date
            if getdate(sched_date) < getdate(tx_date):
                sched_date = tx_date
            doc.supplier = payload.get("supplier")
            doc.transaction_date = tx_date
            doc.schedule_date = sched_date
            if payload.get("payment_terms_template"):
                doc.payment_terms_template = payload["payment_terms_template"]
            if payload.get("incoterm"):
                doc.incoterm = payload["incoterm"]
            if payload.get("cost_center"):
                doc.cost_center = payload["cost_center"]
            if payload.get("project"):
                doc.project = payload["project"]

    else:
        updatable_standard = [
            "customer", "party_name", "quotation_to", "order_type",
            "supplier", "material_request_type",
            "transaction_date", "delivery_date", "valid_till", "schedule_date",
            "posting_date", "posting_time", "due_date", "update_stock",
            "selling_price_list", "buying_price_list", "currency",
            "set_warehouse", "set_from_warehouse", "remarks",
            "taxes_and_charges", "tc_name", "terms", "payment_terms_template",
            "incoterm", "cost_center", "project", "po_no", "po_date",
        ]
        for field in updatable_standard:
            if field in payload and hasattr(doc, field):
                if field == "update_stock":
                    doc.set(field, cint(payload[field]))
                else:
                    doc.set(field, payload[field])
        if doctype == "Quotation" and "customer" in payload and "party_name" not in payload:
            doc.party_name = payload["customer"]

    if cfg.get("has_set_warehouse") and payload.get("set_warehouse"):
        doc.set_warehouse = payload.get("set_warehouse")

    if payload.get("taxes_and_charges") and hasattr(doc, "taxes_and_charges"):
        doc.taxes_and_charges = payload.get("taxes_and_charges")

    for cf in cfg.get("header_custom_fields", []):
        if cf in payload:
            doc.set(cf, payload[cf])

    for extra_std in ("remarks", "po_no", "po_date", "tc_name", "terms"):
        if extra_std in payload and hasattr(doc, extra_std):
            doc.set(extra_std, payload[extra_std])


def create_doc(doctype, data=None):
    """Create a Draft document with full standard and custom field mappings."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    try:
        payload = parse_payload(data)
        if not payload:
            return error_response("Request payload is empty.", status_code=400)

        cfg = DOCTYPE_CONFIG[doctype]
        if not frappe.has_permission(doctype, "create"):
            return error_response(f"Not permitted to create {doctype}.", status_code=403)

        doc = frappe.new_doc(doctype)
        _apply_header_fields(doc, doctype, payload, is_create=True)

        if cfg.get("party_field"):
            party_val = doc.get(cfg["party_field"])
            if not party_val:
                return error_response(f"{cfg['party_field']} is required.", status_code=400)

        company = doc.company or DEFAULT_COMPANY
        price_list = (
            doc.get("buying_price_list") or DEFAULT_BUYING_PRICE_LIST
            if doctype == "Purchase Order"
            else doc.get("selling_price_list") or DEFAULT_PRICE_LIST
        )
        default_wh = None
        if cfg.get("has_set_warehouse"):
            default_wh = payload.get("set_warehouse") or get_default_warehouse(company)
            if default_wh and not doc.get("set_warehouse"):
                doc.set_warehouse = default_wh

        secondary_date = None
        if doctype == "Sales Order":
            secondary_date = doc.get("delivery_date")
        elif doctype in ("Material Request", "Purchase Order"):
            secondary_date = doc.get("schedule_date")

        prepared_items = _prepare_items(
            doctype,
            payload.get("items"),
            company=company,
            price_list=price_list,
            default_warehouse=default_wh,
            header_delivery_date=secondary_date,
        )
        doc.set("items", prepared_items)

        taxes = _prepare_taxes(payload)
        if taxes is not None and hasattr(doc, "taxes"):
            doc.set("taxes", taxes)

        doc.insert()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}

    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


def update_doc(doctype, name, data=None):
    """Update a Draft document including header fields, items replacement, and taxes."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(doctype, name):
        return error_response(f"{doctype} '{name}' not found.", status_code=404)

    try:
        payload = parse_payload(data)
        doc = frappe.get_doc(doctype, name)
        if not frappe.has_permission(doctype, "write", doc):
            return error_response(f"Not permitted to edit {doctype} '{name}'.", status_code=403)

        if doc.docstatus == 1:
            return error_response(
                f"Only Draft documents can be edited. {doctype} '{name}' is already Submitted.",
                status_code=400,
            )
        if doc.docstatus == 2:
            return error_response(
                f"Only Draft documents can be edited. {doctype} '{name}' is Cancelled.",
                status_code=400,
            )

        cfg = DOCTYPE_CONFIG[doctype]
        _apply_header_fields(doc, doctype, payload, is_create=False)

        if "items" in payload:
            company = doc.company or DEFAULT_COMPANY
            price_list = (
                doc.get("buying_price_list") or DEFAULT_BUYING_PRICE_LIST
                if doctype == "Purchase Order"
                else doc.get("selling_price_list") or DEFAULT_PRICE_LIST
            )
            default_wh = doc.get("set_warehouse") if cfg.get("has_set_warehouse") else None
            if cfg.get("has_set_warehouse") and not default_wh:
                default_wh = get_default_warehouse(company)

            secondary_date = None
            if doctype == "Sales Order":
                secondary_date = doc.get("delivery_date")
            elif doctype in ("Material Request", "Purchase Order"):
                secondary_date = doc.get("schedule_date")

            prepared_items = _prepare_items(
                doctype,
                payload.get("items"),
                company=company,
                price_list=price_list,
                default_warehouse=default_wh,
                header_delivery_date=secondary_date,
            )
            doc.set("items", prepared_items)

        taxes = _prepare_taxes(payload)
        if taxes is not None and hasattr(doc, "taxes"):
            doc.set("taxes", taxes)

        doc.save()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}

    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


def delete_doc(doctype, name):
    """Delete a Draft document cleanly."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(doctype, name):
        return error_response(f"{doctype} '{name}' not found.", status_code=404)

    try:
        doc = frappe.get_doc(doctype, name)
        if not frappe.has_permission(doctype, "delete", doc):
            return error_response(f"Not permitted to delete {doctype} '{name}'.", status_code=403)

        if doc.docstatus != 0:
            state = "Submitted" if doc.docstatus == 1 else "Cancelled"
            return error_response(
                f"Only Draft documents can be deleted. {doctype} '{name}' is {state}.",
                status_code=400,
            )

        frappe.delete_doc(doctype, name)
        frappe.db.commit()
        return {"status": "success", "message": f"{doctype} '{name}' deleted successfully."}

    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


def submit_doc(doctype, name):
    """Submit a Draft document."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(doctype, name):
        return error_response(f"{doctype} '{name}' not found.", status_code=404)

    try:
        doc = frappe.get_doc(doctype, name)
        if not frappe.has_permission(doctype, "submit", doc):
            return error_response(f"Not permitted to submit {doctype} '{name}'.", status_code=403)

        if doc.docstatus == 1:
            return error_response(f"{doctype} '{name}' is already Submitted.", status_code=400)
        if doc.docstatus == 2:
            return error_response(f"Cancelled {doctype} '{name}' cannot be submitted.", status_code=400)

        doc.submit()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}

    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


def cancel_doc(doctype, name):
    """Cancel a Submitted document."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(doctype, name):
        return error_response(f"{doctype} '{name}' not found.", status_code=404)

    try:
        doc = frappe.get_doc(doctype, name)
        if not frappe.has_permission(doctype, "cancel", doc):
            return error_response(f"Not permitted to cancel {doctype} '{name}'.", status_code=403)

        if doc.docstatus != 1:
            return error_response(
                f"Only Submitted documents can be cancelled. {doctype} '{name}' is not Submitted.",
                status_code=400,
            )

        doc.cancel()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}

    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


def amend_doc(doctype, name, data=None):
    """Amend a Cancelled document into a new Draft (-1, -2 series) preserving original dates, items, and custom fields."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(doctype, name):
        return error_response(f"{doctype} '{name}' not found.", status_code=404)

    try:
        doc = frappe.get_doc(doctype, name)
        if not frappe.has_permission(doctype, "amend", doc=doc) or not frappe.has_permission(doctype, "create"):
            return error_response(f"Not permitted to amend {doctype} '{name}'.", status_code=403)

        if doc.docstatus != 2:
            return error_response(
                f"Only Cancelled documents can be amended. {doctype} '{name}' must be cancelled first.",
                status_code=400,
            )

        existing = frappe.db.get_value(doctype, {"amended_from": name}, "name")
        if existing:
            return error_response(
                f"{doctype} '{name}' has already been amended as '{existing}'.",
                status_code=400,
            )

        payload = parse_payload(data) if data is not None else {}
        # Ignore wrapper keys if raw request body was parsed
        if payload.get("name") == name and "data" not in payload and len(payload) == 1:
            payload = {}

        amended_doc = frappe.copy_doc(doc)
        amended_doc.docstatus = 0
        amended_doc.amended_from = doc.name

        if payload:
            cfg = DOCTYPE_CONFIG.get(doctype, {})
            _apply_header_fields(amended_doc, doctype, payload, is_create=False)
            if "items" in payload and hasattr(amended_doc, "items"):
                company = amended_doc.company or DEFAULT_COMPANY
                price_list = (
                    amended_doc.get("buying_price_list") or DEFAULT_BUYING_PRICE_LIST
                    if doctype == "Purchase Order"
                    else amended_doc.get("selling_price_list") or DEFAULT_PRICE_LIST
                )
                default_wh = amended_doc.get("set_warehouse") if cfg.get("has_set_warehouse") else None
                secondary_date = (
                    amended_doc.get("delivery_date")
                    if doctype == "Sales Order"
                    else amended_doc.get("schedule_date")
                    if doctype in ("Material Request", "Purchase Order")
                    else None
                )
                prepared_items = _prepare_items(
                    doctype,
                    payload.get("items"),
                    company=company,
                    price_list=price_list,
                    default_warehouse=default_wh,
                    header_delivery_date=secondary_date,
                )
                amended_doc.set("items", prepared_items)
            taxes = _prepare_taxes(payload)
            if taxes is not None and hasattr(amended_doc, "taxes"):
                amended_doc.set("taxes", taxes)

        amended_doc.insert()
        frappe.db.commit()
        amended_doc.reload()
        return {"status": "success", "data": serialize_doc(amended_doc)}

    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
