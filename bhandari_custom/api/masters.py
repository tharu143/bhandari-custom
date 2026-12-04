# -*- coding: utf-8 -*-
import frappe
from frappe.utils import cint, flt
from bhandari_custom.api.utils import (
    DEFAULT_COMPANY,
    DEFAULT_PRICE_LIST,
    get_item_selling_rate_map,
    require_login,
)

PRIORITY_UOMS = ["Nos", "Sheets", "Square Foot", "Square Meter", "Box", "Kg"]


@frappe.whitelist()
def get_form_masters(company=DEFAULT_COMPANY):
    """Return all form dropdown masters in a single call for mobile caching."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    company = company or DEFAULT_COMPANY

    customers = frappe.get_list(
        "Customer",
        filters={"disabled": 0},
        fields=["name", "customer_name", "customer_group", "territory"],
        order_by="customer_name asc",
        page_length=500,
    )

    items_raw = frappe.get_list(
        "Item",
        filters={"disabled": 0},
        fields=["name", "item_name", "item_group", "stock_uom", "standard_rate"],
        order_by="item_name asc",
        page_length=500,
    )
    rate_map = get_item_selling_rate_map([i.name for i in items_raw], price_list=DEFAULT_PRICE_LIST)
    items = []
    for item in items_raw:
        item_dict = dict(item)
        item_dict["selling_rate"] = flt(rate_map.get(item.name, item.standard_rate))
        items.append(item_dict)

    warehouses = frappe.get_list(
        "Warehouse",
        filters={"company": company, "is_group": 0, "disabled": 0},
        fields=["name", "warehouse_name"],
        order_by="warehouse_name asc",
        page_length=100,
    )

    all_uoms = frappe.get_list(
        "UOM",
        filters={"enabled": 1},
        pluck="name",
        order_by="name asc",
        page_length=500,
    )
    uom_set = set(all_uoms)
    uoms = [u for u in PRIORITY_UOMS if u in uom_set] + [u for u in all_uoms if u not in PRIORITY_UOMS]

    price_lists = frappe.get_list(
        "Price List",
        filters={"enabled": 1, "selling": 1},
        fields=["name", "currency", "selling"],
        order_by="name asc",
        page_length=50,
    )

    tax_accounts = (
        frappe.get_list(
            "Account",
            filters={"company": company, "account_type": "Tax", "is_group": 0, "disabled": 0},
            fields=["name", "account_name", "company", "tax_rate"],
            order_by="name asc",
            page_length=50,
        )
        if frappe.has_permission("Account", "read")
        else []
    )

    tax_templates = (
        frappe.get_list(
            "Sales Taxes and Charges Template",
            filters={"company": company, "disabled": 0},
            fields=["name", "title", "is_default"],
            order_by="name asc",
            page_length=50,
        )
        if frappe.has_permission("Sales Taxes and Charges Template", "read")
        else []
    )

    sales_invoices_ref = (
        frappe.get_list(
            "Sales Invoice",
            filters={"company": company, "docstatus": ["!=", 2]},
            fields=["name", "customer", "customer_name", "posting_date", "grand_total", "status"],
            order_by="modified desc",
            page_length=100,
        )
        if frappe.has_permission("Sales Invoice", "read")
        else []
    )

    return {
        "status": "success",
        "data": {
            "company": company,
            "customers": customers,
            "items": items,
            "warehouses": warehouses,
            "uoms": uoms,
            "price_lists": price_lists,
            "tax_accounts": tax_accounts,
            "tax_templates": tax_templates,
            "sales_invoices_ref": sales_invoices_ref,
        },
    }


@frappe.whitelist()
def search_customers(query="", limit=50):
    """Search active Customers by ID, name, group, or territory."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    limit = min(max(cint(limit) or 50, 1), 200)
    or_filters = None
    if query and str(query).strip():
        term = f"%{str(query).strip()}%"
        or_filters = [
            ["Customer", "name", "like", term],
            ["Customer", "customer_name", "like", term],
            ["Customer", "customer_group", "like", term],
            ["Customer", "territory", "like", term],
        ]

    customers = frappe.get_list(
        "Customer",
        filters={"disabled": 0},
        or_filters=or_filters,
        fields=["name", "customer_name", "customer_group", "territory"],
        order_by="customer_name asc",
        page_length=limit,
    )
    return {"status": "success", "data": customers}


@frappe.whitelist()
def search_items(query="", price_list=DEFAULT_PRICE_LIST, limit=50):
    """Search active Items and resolve live selling_rate from Item Price."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    limit = min(max(cint(limit) or 50, 1), 200)
    price_list = price_list or DEFAULT_PRICE_LIST
    or_filters = None
    if query and str(query).strip():
        term = f"%{str(query).strip()}%"
        or_filters = [
            ["Item", "name", "like", term],
            ["Item", "item_name", "like", term],
            ["Item", "item_group", "like", term],
        ]

    items_raw = frappe.get_list(
        "Item",
        filters={"disabled": 0},
        or_filters=or_filters,
        fields=["name", "item_name", "item_group", "stock_uom", "standard_rate"],
        order_by="item_name asc",
        page_length=limit,
    )
    rate_map = get_item_selling_rate_map([i.name for i in items_raw], price_list=price_list)
    items = []
    for item in items_raw:
        item_dict = dict(item)
        item_dict["selling_rate"] = flt(rate_map.get(item.name, item.standard_rate))
        items.append(item_dict)

    return {"status": "success", "data": items}
