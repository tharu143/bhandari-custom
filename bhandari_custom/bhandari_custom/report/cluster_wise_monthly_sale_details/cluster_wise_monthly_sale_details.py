# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import getdate, get_first_day, add_months


def execute(filters=None):

    filters = frappe._dict(filters or {})

    columns = get_columns(filters)
    data = get_data(filters)

    return columns, data


def get_columns(filters):

    from_date = getdate(filters.from_date)
    to_date = getdate(filters.to_date)

    columns = [
        {
            "fieldname": "territory",
            "label": "Area",
            "fieldtype": "Data",
            "width": 180
        }
    ]

    current_date = get_first_day(from_date)

    while current_date <= to_date:

        month_field = current_date.strftime("%b_%Y").lower()
        month_label = current_date.strftime("%b-%Y")

        columns.append({
            "fieldname": month_field,
            "label": month_label,
            "fieldtype": "Float",
            "width": 150
        })

        current_date = add_months(current_date, 1)

    columns.append({
        "fieldname": "grand_total",
        "label": "Grand Total",
        "fieldtype": "Float",
        "width": 150
    })

    return columns


def get_data(filters):

    from_date = getdate(filters.from_date)
    to_date = getdate(filters.to_date)

    invoices = frappe.get_all(
        "Sales Invoice",
        filters={
            "docstatus": 1,
            "posting_date": ["between", [from_date, to_date]]
        },
        fields=["name", "customer", "posting_date"]
    )

    territory_data = {}

    for invoice in invoices:

        territory = frappe.db.get_value(
            "Customer",
            invoice.customer,
            "territory"
        )

        if not territory:
            territory = "Not Assigned"

        if filters.get("territory") and territory != filters.territory:
            continue

        if territory not in territory_data:

            territory_data[territory] = {
                "territory": territory,
                "grand_total": 0
            }

        items = frappe.get_all(
            "Sales Invoice Item",
            filters={
                "parent": invoice.name,
                "parenttype": "Sales Invoice"
            },
            fields=["qty"]
        )

        month_field = getdate(
            invoice.posting_date
        ).strftime("%b_%Y").lower()

        if month_field not in territory_data[territory]:
            territory_data[territory][month_field] = 0

        for item in items:

            qty = item.qty or 0

            territory_data[territory][month_field] += qty

            territory_data[territory]["grand_total"] += qty

    data = list(territory_data.values())

    total_row = {
        "territory": "Grand Total",
        "grand_total": 0
    }

    for row in data:

        for key, value in row.items():

            if key not in ["territory", "grand_total"]:

                total_row[key] = total_row.get(key, 0) + value

        total_row["grand_total"] += row["grand_total"]

    data.append(total_row)

    return data