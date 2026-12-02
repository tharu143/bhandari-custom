# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt


def execute(filters=None):

    filters = filters or {}

    columns = [
        {
            "fieldname": "party_name",
            "label": "Party Name",
            "fieldtype": "Data",
            "width": 180
        },
        {
            "fieldname": "sum_of_gross_value",
            "label": "Sum Of Gross Value",
            "fieldtype": "Currency",
            "options": "currency",
            "width": 180
        }
    ]

    conditions = {"docstatus": 1}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    executive = filters.get("executive")
    customer = filters.get("customer")

    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]

    if customer:
        conditions["customer"] = customer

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

    # Filter invoices based on Executive (Sales Person)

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

        matching_invoices = set(row.parent for row in sales_team)

        invoices = [
            invoice for invoice in invoices
            if invoice.name in matching_invoices
        ]

    party_data = {}

    total_sum_of_gross_value = 0

    for invoice in invoices:

        party = invoice.customer

        if party not in party_data:
            party_data[party] = {
                "party_name": invoice.customer_name,
                "sum_of_gross_value": 0
            }

        party_data[party]["sum_of_gross_value"] += flt(invoice.grand_total)

        total_sum_of_gross_value += flt(invoice.grand_total)

    data = list(party_data.values())

    data.append({
        "party_name": "Total",
        "sum_of_gross_value": total_sum_of_gross_value
    })

    return columns, data