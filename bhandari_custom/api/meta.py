# -*- coding: utf-8 -*-
import frappe
from frappe.utils import flt
from bhandari_custom.api.utils import (
    DEFAULT_BUYING_PRICE_LIST,
    DEFAULT_COMPANY,
    DEFAULT_PRICE_LIST,
    error_response,
    get_doctype_permissions,
    get_item_buying_rate_map,
    get_item_selling_rate_map,
    require_login,
)

MOBILE_DOCTYPES = [
    "Sales Order",
    "Quotation",
    "Sales Invoice",
    "Delivery Note",
    "Material Request",
    "Purchase Order",
    "Payment Entry",
    "Journal Entry",
    "Timesheet",
]

LAYOUT_FIELDTYPES = {"Section Break", "Column Break", "Tab Break", "HTML", "Fold", "Button", "Heading"}
PRIORITY_UOMS = ["Nos", "Sheets", "Square Foot", "Square Meter", "Box", "Kg"]


def _serialize_meta_fields(meta):
    """Extract clean field definitions including parsed Select options."""
    fields = []
    child_tables = {}
    link_targets = set()

    for df in meta.fields:
        if df.fieldtype in LAYOUT_FIELDTYPES:
            continue

        entry = {
            "fieldname": df.fieldname,
            "label": df.label,
            "fieldtype": df.fieldtype,
            "options": df.options,
            "reqd": bool(df.reqd),
            "read_only": bool(df.read_only),
            "hidden": bool(df.hidden),
            "in_list_view": bool(df.in_list_view),
            "allow_on_submit": bool(df.allow_on_submit),
            "default": df.default,
        }
        if df.fieldtype == "Select" and df.options:
            entry["select_options"] = [opt for opt in df.options.split("\n") if opt != ""]
        if df.fieldtype == "Link" and df.options:
            link_targets.add(df.options)
        if df.fieldtype in ("Table", "Table MultiSelect") and df.options:
            child_meta = frappe.get_meta(df.options)
            child_fields, _, child_links = _serialize_meta_fields(child_meta)
            child_tables[df.fieldname] = {
                "doctype": df.options,
                "fields": child_fields,
            }
            link_targets.update(child_links)

        fields.append(entry)

    return fields, child_tables, link_targets


def _resolve_link_options(link_targets, doctype, company):
    """Resolve live dropdown records for Link targets used by the requested DocType."""
    options = {}

    if "Supplier" in link_targets:
        options["Supplier"] = frappe.get_list(
            "Supplier",
            filters={"disabled": 0},
            fields=["name", "supplier_name", "supplier_group"],
            order_by="supplier_name asc",
            page_length=200,
        )
    if "Customer" in link_targets:
        options["Customer"] = frappe.get_list(
            "Customer",
            filters={"disabled": 0},
            fields=["name", "customer_name", "customer_group", "territory"],
            order_by="customer_name asc",
            page_length=200,
        )
    if "Employee" in link_targets:
        options["Employee"] = frappe.get_list(
            "Employee",
            filters={"status": "Active"},
            fields=["name", "employee_name", "department", "user_id"],
            order_by="employee_name asc",
            page_length=200,
        )
    if "Project" in link_targets:
        options["Project"] = frappe.get_list(
            "Project",
            fields=["name", "project_name", "status", "company"],
            order_by="modified desc",
            page_length=200,
        )
    if "Activity Type" in link_targets:
        options["Activity Type"] = frappe.get_list(
            "Activity Type",
            filters={"disabled": 0},
            pluck="name",
            order_by="name asc",
            page_length=100,
        )
    if "Mode of Payment" in link_targets:
        mops = frappe.get_list(
            "Mode of Payment",
            filters={"enabled": 1},
            fields=["name", "type"],
            order_by="name asc",
            page_length=50,
        )
        mop_accounts = frappe.get_all(
            "Mode of Payment Account",
            filters={"company": company},
            fields=["parent", "default_account"],
        )
        acc_map = {m.parent: m.default_account for m in mop_accounts}
        for m in mops:
            m["default_account"] = acc_map.get(m["name"])
        options["Mode of Payment"] = mops
    if "Warehouse" in link_targets:
        options["Warehouse"] = frappe.get_list(
            "Warehouse",
            filters={"company": company, "is_group": 0, "disabled": 0},
            fields=["name", "warehouse_name"],
            order_by="warehouse_name asc",
            page_length=100,
        )
    if "Account" in link_targets:
        options["Account"] = frappe.get_list(
            "Account",
            filters={"company": company, "is_group": 0, "disabled": 0},
            fields=["name", "account_name", "account_type", "root_type", "account_currency"],
            order_by="account_name asc",
            page_length=300,
        )
    if "Cost Center" in link_targets:
        options["Cost Center"] = frappe.get_list(
            "Cost Center",
            filters={"company": company, "is_group": 0, "disabled": 0},
            fields=["name", "cost_center_name"],
            order_by="name asc",
            page_length=100,
        )
    if "Department" in link_targets:
        options["Department"] = frappe.get_list(
            "Department",
            filters={"disabled": 0},
            fields=["name", "department_name", "company"],
            order_by="name asc",
            page_length=100,
        )
    if "UOM" in link_targets:
        all_uoms = frappe.get_list("UOM", filters={"enabled": 1}, pluck="name", order_by="name asc", page_length=500)
        uom_set = set(all_uoms)
        options["UOM"] = [u for u in PRIORITY_UOMS if u in uom_set] + [u for u in all_uoms if u not in PRIORITY_UOMS]
    if "Currency" in link_targets:
        options["Currency"] = frappe.get_list(
            "Currency",
            filters={"enabled": 1},
            pluck="name",
            order_by="name asc",
            page_length=50,
        )
    if "Price List" in link_targets:
        pl_filter = {"enabled": 1, "buying": 1} if doctype == "Purchase Order" else {"enabled": 1, "selling": 1}
        options["Price List"] = frappe.get_list(
            "Price List",
            filters=pl_filter,
            fields=["name", "currency", "buying", "selling"],
            order_by="name asc",
            page_length=50,
        )
    if "Terms and Conditions" in link_targets:
        options["Terms and Conditions"] = frappe.get_list(
            "Terms and Conditions",
            filters={"disabled": 0},
            fields=["name", "title", "terms"],
            order_by="name asc",
            page_length=50,
        )
    if "Payment Terms Template" in link_targets:
        options["Payment Terms Template"] = frappe.get_list(
            "Payment Terms Template",
            pluck="name",
            order_by="name asc",
            page_length=50,
        )
    if "Item" in link_targets:
        items_raw = frappe.get_list(
            "Item",
            filters={"disabled": 0},
            fields=["name", "item_name", "item_group", "stock_uom", "standard_rate", "last_purchase_rate"],
            order_by="item_name asc",
            page_length=300,
        )
        is_buying = doctype in ("Purchase Order", "Material Request")
        rate_map = (
            get_item_buying_rate_map([i.name for i in items_raw], price_list=DEFAULT_BUYING_PRICE_LIST)
            if is_buying
            else get_item_selling_rate_map([i.name for i in items_raw], price_list=DEFAULT_PRICE_LIST)
        )
        for item in items_raw:
            item["rate"] = flt(rate_map.get(item["name"], item.get("standard_rate")))
        options["Item"] = items_raw

    return options


@frappe.whitelist()
def get_user_permissions(doctypes=None):
    """Return logged-in user roles, employee mapping, and per-DocType Frappe role permissions."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    user = frappe.session.user
    roles = [r for r in frappe.get_roles(user) if r not in ("All", "Guest")]
    target_doctypes = MOBILE_DOCTYPES
    if doctypes:
        parsed = frappe.parse_json(doctypes) if isinstance(doctypes, str) else doctypes
        if isinstance(parsed, list) and parsed:
            target_doctypes = parsed

    perms = {dt: get_doctype_permissions(dt) for dt in target_doctypes}
    employee = frappe.db.get_value("Employee", {"user_id": user}, ["name", "employee_name", "department"], as_dict=True)

    return {
        "status": "success",
        "data": {
            "user": user,
            "full_name": frappe.db.get_value("User", user, "full_name") or user,
            "roles": roles,
            "default_company": DEFAULT_COMPANY,
            "employee": employee,
            "permissions": perms,
        },
    }


@frappe.whitelist()
def get_doctype_meta(doctype, company=DEFAULT_COMPANY, include_links=1):
    """Return live ERPNext DocType fields, Select options, child table fields, permissions, and Link dropdown options."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not doctype or not frappe.db.exists("DocType", doctype):
        return error_response(f"DocType '{doctype}' not found.", status_code=404)

    perms = get_doctype_permissions(doctype)
    if not (perms["read"] or perms["create"]):
        return error_response(f"Not permitted to access metadata for {doctype}.", status_code=403)

    company = company or DEFAULT_COMPANY
    meta = frappe.get_meta(doctype)
    fields, child_tables, link_targets = _serialize_meta_fields(meta)

    link_options = {}
    if frappe.utils.cint(include_links):
        if doctype == "Payment Entry":
            link_targets.update({"Customer", "Supplier"})
        link_options = _resolve_link_options(link_targets, doctype, company)

    return {
        "status": "success",
        "data": {
            "doctype": doctype,
            "company": company,
            "permissions": perms,
            "fields": fields,
            "child_tables": child_tables,
            "link_options": link_options,
        },
    }


@frappe.whitelist()
def get_extended_masters(company=DEFAULT_COMPANY):
    """Return all master dropdown data for MR, PO, Payment Entry, Journal Entry, and Timesheet in one call."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    company = company or DEFAULT_COMPANY
    all_targets = {
        "Supplier",
        "Customer",
        "Employee",
        "Project",
        "Activity Type",
        "Mode of Payment",
        "Warehouse",
        "Account",
        "Cost Center",
        "Department",
        "UOM",
        "Currency",
        "Price List",
        "Terms and Conditions",
        "Payment Terms Template",
        "Item",
    }
    resolved = _resolve_link_options(all_targets, "Purchase Order", company)
    return {
        "status": "success",
        "data": {
            "company": company,
            "suppliers": resolved.get("Supplier", []),
            "customers": resolved.get("Customer", []),
            "employees": resolved.get("Employee", []),
            "projects": resolved.get("Project", []),
            "activity_types": resolved.get("Activity Type", []),
            "modes_of_payment": resolved.get("Mode of Payment", []),
            "warehouses": resolved.get("Warehouse", []),
            "accounts": resolved.get("Account", []),
            "cost_centers": resolved.get("Cost Center", []),
            "departments": resolved.get("Department", []),
            "uoms": resolved.get("UOM", []),
            "currencies": resolved.get("Currency", []),
            "buying_price_lists": resolved.get("Price List", []),
            "terms_and_conditions": resolved.get("Terms and Conditions", []),
            "payment_terms_templates": resolved.get("Payment Terms Template", []),
            "items": resolved.get("Item", []),
        },
    }
