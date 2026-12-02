# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt


def execute(filters=None):

    filters = filters or {}

    conditions = {"docstatus": 1}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    customer = filters.get("customer")
    executive = filters.get("executive")

    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]

    if customer:
        conditions["customer"] = customer

    # Executive = Sales Person in the Sales Team table of the invoice
    if executive:
        executive_invoices = frappe.get_all(
            "Sales Team",
            filters={
                "sales_person": executive,
                "parenttype": "Sales Invoice"
            },
            pluck="parent",
            parent_doctype="Sales Invoice"
        )

        # if this executive has no invoices, show an empty report
        conditions["name"] = ["in", executive_invoices or ["__none__"]]

    columns = [
        {
            "fieldname": "product",
            "label": "Product",
            "fieldtype": "Data",
            "width": 150
        },
        {
            "fieldname": "value",
            "label": "Value",
            "fieldtype": "Float",
            "width": 150
        }
    ]

    # Step 1 - get all invoice names
    invoices = frappe.get_all(
        "Sales Invoice",
        filters=conditions,
        pluck="name"
    )

    # Step 2 - get items of those invoices and add qty item group wise
    totals = {}

    if invoices:
        items = frappe.get_all(
            "Sales Invoice Item",
            fields=["item_group", "qty"],
            filters={"parent": ["in", invoices]},
            parent_doctype="Sales Invoice"
        )

        for item in items:
            group = item.item_group or "Not Set"
            totals[group] = totals.get(group, 0) + flt(item.qty)

    # Step 3 - prepare report rows
    data = []

    for group, qty in sorted(totals.items()):
        data.append({
            "product": group,
            "value": qty
        })

    return columns, data