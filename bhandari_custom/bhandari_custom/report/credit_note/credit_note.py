# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import getdate


def execute(filters=None):

    filters = filters or {}

    conditions = {"docstatus": 1}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    customer = filters.get("customer")
    warehouse = filters.get("warehouse")

    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]

    if customer:
        conditions["customer"] = customer

    columns = [
        {"fieldname": "tally", "label": "Tally", "fieldtype": "Data", "width": 100},
        {"fieldname": "month", "label": "Month", "fieldtype": "Data", "width": 120},
        {"fieldname": "posting_date", "label": "Date", "fieldtype": "Date", "width": 120},
        {"fieldname": "particulars", "label": "Particulars", "fieldtype": "Data", "width": 250},
        {"fieldname": "item_name", "label": "Items", "fieldtype": "Data", "width": 200},
        {"fieldname": "qty", "label": "Quantity", "fieldtype": "Float", "width": 100},
        {"fieldname": "discount", "label": "DISCOUNT", "fieldtype": "Data", "width": 120},
        {"fieldname": "gross_value", "label": "Gross Value", "fieldtype": "Currency", "width": 130},
        {
            "fieldname": "voucher_no",
            "label": "Voucher No.",
            "fieldtype": "Link",
            "options": "Sales Invoice",
            "width": 130
        },
        {"fieldname": "net_value", "label": "Net Value", "fieldtype": "Currency", "width": 130}
    ]

    invoices = frappe.get_all(
        "Sales Invoice",
        fields=[
            "name",
            "posting_date",
            "customer",
            "customer_name",
            "is_return"
        ],
        filters=conditions,
        order_by="posting_date asc"
    )

    data = []

    for invoice in invoices:

        item_filters = {
            "parent": invoice.name,
            "parenttype": "Sales Invoice"
        }

        # warehouse filter (applied on item rows)
        if warehouse:
            item_filters["warehouse"] = warehouse

        items = frappe.get_all(
            "Sales Invoice Item",
            fields=[
                "item_name",
                "qty",
                "warehouse",
                "discount_amount",
                "amount",
                "net_amount"
            ],
            filters=item_filters,
            order_by="idx asc"
        )

        for item in items:

            month = getdate(invoice.posting_date).strftime("%b-%Y")

            if invoice.is_return:
                discount_label = "SALES RETURN"

            elif (item.discount_amount or 0) > 0:
                discount_label = "DISCOUNT"

            else:
                discount_label = ""

            data.append({
                "tally": item.warehouse,   # warehouse instead of territory
                "month": month,
                "posting_date": invoice.posting_date,
                "particulars": invoice.customer_name,
                "item_name": item.item_name,
                "qty": item.qty,
                "discount": discount_label,
                "gross_value": item.amount,
                "voucher_no": invoice.name,
                "net_value": item.net_amount
            })

    return columns, data