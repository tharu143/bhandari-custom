# Copyright (c) 2026, Vivek and contributors

import frappe
from frappe.utils import flt


def execute(filters=None):

    filters = filters or {}

    conditions = {
        "docstatus": 1
    }

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    customer = filters.get("customer")
    warehouse = filters.get("warehouse")

    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]
    elif from_date:
        conditions["posting_date"] = [">=", from_date]
    elif to_date:
        conditions["posting_date"] = ["<=", to_date]

    if customer:
        conditions["customer"] = customer

    columns = [
        {
            "fieldname": "warehouse",
            "label": "Depot",
            "fieldtype": "Data",
            "width": 200
        },
        {
            "fieldname": "name_of_distributors",
            "label": "Name Of Distributors",
            "fieldtype": "Data",
            "width": 200
        }
    ]

    invoices = frappe.get_all(
        "Sales Invoice",
        fields=[
            "name",
            "customer",
            "customer_name"
        ],
        filters=conditions
    )

    result = {}
    item_groups = {}

    for invoice in invoices:

        item_filters = {
            "parent": invoice.name,
            "parenttype": "Sales Invoice"
        }

        # Warehouse filter
        if warehouse:
            item_filters["warehouse"] = warehouse

        invoice_items = frappe.get_all(
            "Sales Invoice Item",
            fields=[
                "item_code",
                "qty",
                "warehouse"
            ],
            filters=item_filters,
            order_by="idx asc"
        )

        for item in invoice_items:

            key = (item.warehouse, invoice.customer)

            if key not in result:
                result[key] = {
                    "warehouse": item.warehouse,
                    "name_of_distributors": invoice.customer_name,
                    "total": 0
                }

            item_group = frappe.db.get_value(
                "Item",
                item.item_code,
                "item_group"
            )

            if not item_group:
                item_group = "Not Assigned"

            item_groups[item_group] = item_group

            group_field = "item_group_" + frappe.scrub(item_group)

            qty = flt(item.qty)

            result[key][group_field] = (
                result[key].get(group_field, 0) + qty
            )

            result[key]["total"] += qty

    # Dynamic Item Group Columns

    for group_name in item_groups:

        group_field = "item_group_" + frappe.scrub(group_name)

        columns.append({
            "fieldname": group_field,
            "label": group_name,
            "fieldtype": "Float",
            "width": 150
        })

    # Total Column

    columns.append({
        "fieldname": "total",
        "label": "Total",
        "fieldtype": "Float",
        "width": 120
    })

    # Set missing quantities to zero

    for row in result.values():

        for group_name in item_groups:

            group_field = "item_group_" + frappe.scrub(group_name)

            row.setdefault(group_field, 0)

    return columns, list(result.values())