# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt, getdate, today, add_months, get_first_day


def execute(filters=None):
    filters = frappe._dict(filters or {})

    from_date = getdate(filters.get("from_date") or today())
    to_date = getdate(filters.get("to_date") or today())

    if from_date > to_date:
        frappe.throw("From Date cannot be greater than To Date")

    months = get_months(from_date, to_date)
    columns = get_columns(months)
    invoices = get_sales_invoices(filters, from_date, to_date)
    data = get_data(invoices, months)

    return columns, data


# 1. Make the list of months between the two dates
def get_months(from_date, to_date):
    months = []
    current = get_first_day(from_date)

    while current <= to_date:
        months.append({
            "key": current.strftime("%Y_%m"),
            "label": current.strftime("%b-%Y")
        })
        current = add_months(current, 1)

    return months


# 2. Columns: Party Name + each month + Grand Total
def get_columns(months):
    columns = [
        {
            "fieldname": "party_name",
            "label": "Party Name",
            "fieldtype": "Link",
            "options": "Customer",
            "width": 200
        }
    ]

    for m in months:
        columns.append({
            "fieldname": m["key"],
            "label": m["label"],
            "fieldtype": "Currency",
            "width": 130
        })

    columns.append({
        "fieldname": "grand_total",
        "label": "Grand Total",
        "fieldtype": "Currency",
        "width": 150
    })

    return columns


# 3. Get Sales Invoices
def get_sales_invoices(filters, from_date, to_date):
    conditions = {
        "posting_date": ["between", [from_date, to_date]],
        "docstatus": 1,
        "is_return": 0
    }

    if filters.get("customer"):
        conditions["customer"] = filters.get("customer")

    # Executive (Sales Person) filter: only invoices having this person in Sales Team
    if filters.get("executive"):
        invoice_names = frappe.get_all(
            "Sales Team",
            filters={
                "parenttype": "Sales Invoice",
                "sales_person": filters.get("executive")
            },
            pluck="parent"
        )

        if not invoice_names:
            return []

        conditions["name"] = ["in", invoice_names]

    return frappe.get_all(
        "Sales Invoice",
        fields=["name", "customer", "customer_name", "posting_date", "grand_total"],
        filters=conditions,
        order_by="customer_name asc"
    )


# 4. Party-wise month totals + total row
def get_data(invoices, months):
    party_data = {}
    column_totals = {m["key"]: 0 for m in months}

    for inv in invoices:
        key = inv.customer

        if key not in party_data:
            row = {
                "party_name": inv.customer_name or inv.customer,
                "grand_total": 0
            }
            for m in months:
                row[m["key"]] = 0
            party_data[key] = row

        month_key = getdate(inv.posting_date).strftime("%Y_%m")
        amount = flt(inv.grand_total)

        if month_key in column_totals:
            party_data[key][month_key] += amount
            party_data[key]["grand_total"] += amount
            column_totals[month_key] += amount

    data = sorted(party_data.values(), key=lambda x: x["party_name"] or "")

    if data:
        total_row = {
            "party_name": "TOTAL",
            "grand_total": sum(r["grand_total"] for r in data)
        }
        for m in months:
            total_row[m["key"]] = column_totals[m["key"]]

        data.append(total_row)

    return data