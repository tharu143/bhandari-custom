# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe


def execute(filters=None):
    filters = filters or {}

    conditions = {
        "docstatus": 1
    }

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    customer = filters.get("customer")

    if from_date and to_date:
        conditions["posting_date"] = [
            "between", [from_date, to_date]
        ]
    elif from_date:
        conditions["posting_date"] = [">=", from_date]
    elif to_date:
        conditions["posting_date"] = ["<=", to_date]

    if customer:
        conditions["customer"] = customer

    columns = [
        {
            "fieldname": "posting_date",
            "label": "Date",
            "fieldtype": "Data",
            "width": 150
        },
        {
            "fieldname": "customer",
            "label": "Party",
            "fieldtype": "Link",
            "options": "Customer",
            "width": 150
        },
        {
            "fieldname": "item_name",
            "label": "Items",
            "fieldtype": "Data",
            "width": 150
        },
        {
            "fieldname": "qty",
            "label": "Quantity",
            "fieldtype": "Float",
            "width": 150
        },
        {
            "fieldname": "gross_value",
            "label": "Gross Value",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "voucher_type",
            "label": "Voucher Type",
            "fieldtype": "Data",
            "width": 150
        },
        {
            "fieldname": "voucher_no",
            "label": "Voucher No",
            "fieldtype": "Link",
            "options":"Sales Invoice",
            "width": 150
        },
        {
            "fieldname": "net_total",
            "label": "Net Value",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "tax_value",
            "label": "Tax Value",
            "fieldtype": "Currency",
            "width": 150
        }
    ]

    invoices = frappe.get_all(
        "Sales Invoice",
        fields=[
            "name",
            "posting_date",
            "customer",
            "total_qty",
            "total",
            "net_total",
            "total_taxes_and_charges"
        ],
        filters=conditions,
        order_by="posting_date asc"
    )

    data = []

    gross_total = 0
    net_total = 0
    tax_total = 0

    for invoice in invoices:

        items = frappe.get_all(
            "Sales Invoice Item",
            fields=["item_name"],
            filters={
                "parent": invoice.name,
                "parenttype": "Sales Invoice"
            },
            order_by="idx asc"
        )

        item_names = ", ".join(
            item.item_name
            for item in items
            if item.item_name
        )

        gross_value = invoice.total or 0
        net_value = invoice.net_total or 0
        tax_value = invoice.total_taxes_and_charges or 0

        gross_total += gross_value
        net_total += net_value
        tax_total += tax_value

        data.append({
            "posting_date": invoice.posting_date,
            "customer": invoice.customer,
            "item_name": item_names,
            "qty": invoice.total_qty,
            "gross_value": gross_value,
            "voucher_type": "Sales Invoice",
            "voucher_no": invoice.name,
            "net_total": net_value,
            "tax_value": tax_value
        })

    # Final Total Row

    data.append({
        "posting_date": "TOTAL",
        "customer": "",
        "item_name": "",
        "qty": None,
        "gross_value": gross_total,
        "voucher_type": "",
        "voucher_no": "",
        "net_total": net_total,
        "tax_value": tax_total
    })

    return columns, data