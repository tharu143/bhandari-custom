# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt


def execute(filters=None):

    filters = frappe._dict(filters or {})

    columns = [
        {
            "fieldname": "party_name",
            "label": "Party Name",
            "fieldtype": "Data",
            "width": 180
        },
        {
            "fieldname": "product",
            "label": "Product",
            "fieldtype": "Data",
            "width": 250
        },
        {
            "fieldname": "sum_of_gross_value",
            "label": "Sum Of Gross Value",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 180
        }
    ]

    # Step 1: Build Sales Invoice filters

    conditions = {
        "docstatus": 1
    }

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    executive = filters.get("executive")
    customer = filters.get("customer")

    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]

    elif from_date:
        conditions["posting_date"] = [">=", from_date]

    elif to_date:
        conditions["posting_date"] = ["<=", to_date]

    if customer:
        conditions["customer"] = customer

    # Step 2: Fetch Sales Invoices

    invoices = frappe.get_all(
        "Sales Invoice",
        fields=[
            "name",
            "posting_date",
            "customer",
            "customer_name",
            "grand_total"
        ],
        filters=conditions
    )

    # Step 3: Filter invoices based on Executive

    if executive and invoices:

        invoice_names = [invoice.name for invoice in invoices]

        sales_team = frappe.get_all(
            "Sales Team",
            fields=["parent"],
            filters={
                "parent": ["in", invoice_names],
                "parenttype": "Sales Invoice",
                "sales_person": executive
            }
        )

        matching_invoices = {
            row.parent for row in sales_team
        }

        invoices = [
            invoice for invoice in invoices
            if invoice.name in matching_invoices
        ]

    # Step 4: Fetch Item Groups from Sales Invoice Item

    invoice_names = [invoice.name for invoice in invoices]

    item_groups = []

    if invoice_names:

        item_groups = frappe.get_all(
            "Sales Invoice Item",
            fields=["parent", "item_group"],
            filters={
                "parent": ["in", invoice_names],
                "parenttype": "Sales Invoice"
            }
        )

    # Step 5: Map Item Groups to Invoice

    invoice_group_map = {}

    for item_group in item_groups:

        if not item_group.item_group:
            continue

        invoice_group_map.setdefault(
            item_group.parent, set()
        )

        invoice_group_map[item_group.parent].add(
            item_group.item_group
        )

    # Step 6: Party Wise Calculation

    party_data = {}

    total_sum_of_gross_value = 0

    for invoice in invoices:

        party = invoice.customer

        if party not in party_data:

            party_data[party] = {
                "party_name": invoice.customer_name,
                "product": set(),
                "sum_of_gross_value": 0
            }

        products = invoice_group_map.get(
            invoice.name, set()
        )

        party_data[party]["product"].update(products)

        invoice_total = flt(invoice.grand_total)

        party_data[party]["sum_of_gross_value"] += invoice_total

        total_sum_of_gross_value += invoice_total

    # Step 7: Prepare Report Data

    data = []

    for party in party_data.values():

        data.append({
            "party_name": party["party_name"],
            "product": ", ".join(sorted(party["product"])),
            "sum_of_gross_value": party["sum_of_gross_value"]
        })

    # Step 8: Final Total Row

    if data:

        data.append({
            "party_name": "Total",
            "product": "",
            "sum_of_gross_value": total_sum_of_gross_value
        })

    return columns, data