# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe


def execute(filters=None):
    filters = filters or {}

    conditions = {
        "payment_type": "Receive",
        "party_type": "Customer",
        "docstatus": 1
    }

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    depot = filters.get("depot")

    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]
    elif from_date:
        conditions["posting_date"] = [">=", from_date]
    elif to_date:
        conditions["posting_date"] = ["<=", to_date]

    # depot filter = selected warehouse
    if depot:
        conditions["custom_warehouse"] = depot

    columns = [
        {"fieldname": "depot", "label": "DEPOT'S", "fieldtype": "Data", "width": 200},
        {"fieldname": "receipt", "label": "RECEIPTS", "fieldtype": "Data", "width": 200}
    ]

    receipt = frappe.get_all(
        "Payment Entry",
        fields=["posting_date", "party", "custom_warehouse", "received_amount"],
        filters=conditions
    )

    depot_totals = {}
    not_assigned_total = 0
    grand_total = 0

    for row in receipt:
        amount = row.received_amount or 0
        grand_total += amount

        if row.custom_warehouse:
            depot_totals[row.custom_warehouse] = depot_totals.get(row.custom_warehouse, 0) + amount
        else:
            not_assigned_total += amount

    data = []

    if from_date:
        date_display = frappe.utils.getdate(from_date).strftime("%d-%b-%y")
    elif to_date:
        date_display = frappe.utils.getdate(to_date).strftime("%d-%b-%y")
    else:
        date_display = ""

    data.append({"depot": "DATE", "receipt": date_display})
    data.append({"depot": "DEPOT'S", "receipt": ""})

    # warehouses that have receipts
    for depot_name, amount in sorted(depot_totals.items()):
        data.append({"depot": depot_name, "receipt": amount})

    # receipts where warehouse was not selected
    if not_assigned_total:
        data.append({"depot": "Not Assigned", "receipt": not_assigned_total})

    data.append({"depot": "TOTAL", "receipt": grand_total})

    return columns, data