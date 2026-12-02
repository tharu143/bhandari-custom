# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import getdate, today, date_diff


def execute(filters=None):

    filters = frappe._dict(filters or {})

    columns = [
        {"fieldname": "depot", "label": "Depot", "fieldtype": "Link", "options": "Warehouse", "width": 150},
        {"fieldname": "name_of_distributor", "label": "Name of Distributor", "fieldtype": "Link", "options": "Customer", "width": 180},
        {"fieldname": "total_outstanding", "label": "Total Outstanding", "fieldtype": "Currency", "width": 180},
        {"fieldname": "less_than_30_days", "label": "<30Days", "fieldtype": "Currency", "width": 120},
        {"fieldname": "30_60", "label": "30-60", "fieldtype": "Currency", "width": 120},
        {"fieldname": "60_90", "label": "60-90", "fieldtype": "Currency", "width": 120},
        {"fieldname": "90_120", "label": "90-120", "fieldtype": "Currency", "width": 120},
        {"fieldname": "120_150", "label": "120-150", "fieldtype": "Currency", "width": 120},
        {"fieldname": "150_180", "label": "150-180", "fieldtype": "Currency", "width": 120},
        {"fieldname": "above_180", "label": ">180", "fieldtype": "Currency", "width": 120},
        {"fieldname": "percent", "label": "%", "fieldtype": "Percent", "width": 120},
        {"fieldname": "last_amount_received", "label": "Last Amount Received", "fieldtype": "Currency", "width": 120},
        {"fieldname": "transaction_date", "label": "Last Payment Date", "fieldtype": "Date", "width": 120}
    ]

    conditions = {"docstatus": 1}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    customer_filter = filters.get("customer")
    warehouse_filter = filters.get("warehouse")

    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]
    elif from_date:
        conditions["posting_date"] = [">=", from_date]
    elif to_date:
        conditions["posting_date"] = ["<=", to_date]

    if customer_filter:
        conditions["customer"] = customer_filter

    invoices = frappe.get_all(
        "Sales Invoice",
        fields=[
            "name",
            "customer",
            "posting_date",
            "due_date",
            "outstanding_amount"
        ],
        filters=conditions
    )

    grouped_data = {}
    today_date = getdate(today())

    for row in invoices:

        customer = row.customer
        outstanding = row.outstanding_amount or 0

        # Get warehouse from the invoice items
        item_filters = {
            "parent": row.name,
            "parenttype": "Sales Invoice",
            "warehouse": ["is", "set"]
        }

        if warehouse_filter:
            item_filters["warehouse"] = warehouse_filter

        item_rows = frappe.get_all(
            "Sales Invoice Item",
            filters=item_filters,
            fields=["warehouse"],
            order_by="idx asc",
            limit=1
        )

        if warehouse_filter and not item_rows:
            # invoice has no item from the selected warehouse
            continue

        warehouse = item_rows[0].warehouse if item_rows else None

        key = (warehouse, customer)

        if key not in grouped_data:

            grouped_data[key] = {
                "depot": warehouse,
                "name_of_distributor": customer,
                "total_outstanding": 0,
                "less_than_30_days": 0,
                "30_60": 0,
                "60_90": 0,
                "90_120": 0,
                "120_150": 0,
                "150_180": 0,
                "above_180": 0
            }

        age = date_diff(today_date, getdate(row.due_date))

        grouped_data[key]["total_outstanding"] += outstanding

        if age < 0:
            continue
        elif age <= 30:
            grouped_data[key]["less_than_30_days"] += outstanding
        elif age <= 60:
            grouped_data[key]["30_60"] += outstanding
        elif age <= 90:
            grouped_data[key]["60_90"] += outstanding
        elif age <= 120:
            grouped_data[key]["90_120"] += outstanding
        elif age <= 150:
            grouped_data[key]["120_150"] += outstanding
        elif age <= 180:
            grouped_data[key]["150_180"] += outstanding
        else:
            grouped_data[key]["above_180"] += outstanding

    overall_outstanding = sum(
        row["total_outstanding"]
        for row in grouped_data.values()
    )

    for key in grouped_data:

        total = grouped_data[key]["total_outstanding"]

        grouped_data[key]["percent"] = (
            (total / overall_outstanding) * 100
            if overall_outstanding else 0
        )

    payments = frappe.get_all(
        "Payment Entry",
        filters={
            "docstatus": 1,
            "payment_type": "Receive",
            "party_type": "Customer"
        },
        fields=["name", "party", "posting_date"],
        order_by="posting_date desc, creation desc"
    )

    for p in payments:

        rows_of_customer = [
            r for r in grouped_data.values()
            if r["name_of_distributor"] == p.party
            and "transaction_date" not in r
        ]

        if not rows_of_customer:
            continue

        amount = frappe.db.get_value(
            "Payment Entry Reference",
            {
                "parent": p.name,
                "reference_doctype": "Sales Invoice"
            },
            "allocated_amount"
        )

        if amount is not None:

            for r in rows_of_customer:
                r["last_amount_received"] = amount
                r["transaction_date"] = p.posting_date

    data = list(grouped_data.values())

    return columns, data