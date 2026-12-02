# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt, getdate, today
from collections import defaultdict


def execute(filters=None):
    filters = frappe._dict(filters or {})

    invoices = get_sales_invoices(filters)
    invoice_items = get_sales_invoice_items(invoices)
    columns, group_fields = get_columns(invoice_items)
    data = get_data(invoices, invoice_items, group_fields)

    return columns, data


# 1. Fetch Sales Invoices (with Executive filter)
def get_sales_invoices(filters):
    conditions = {
        "posting_date": ["between", [
            getdate(filters.get("from_date") or today()),
            getdate(filters.get("to_date") or today())
        ]],
        "docstatus": 1,
        "is_return": 0
    }

    if filters.get("customer"):
        conditions["customer"] = filters.get("customer")

    # Executive (Sales Person) filter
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
        fields=["name", "posting_date", "customer", "customer_name"],
        filters=conditions,
        order_by="posting_date asc, customer_name asc"
    )


# 2. Fetch Sales Invoice Items (item group + qty)
def get_sales_invoice_items(invoices):
    if not invoices:
        return []

    invoice_names = [d.name for d in invoices]

    return frappe.get_all(
        "Sales Invoice Item",
        filters={
            "parent": ["in", invoice_names],
            "parenttype": "Sales Invoice"
        },
        fields=["parent", "item_group", "qty"]
    )


# 3. Dynamic Columns (one column for each Item Group)
def get_columns(invoice_items):
    columns = [
        {
            "fieldname": "posting_date",
            "label": "Date",
            "fieldtype": "Date",
            "width": 110
        },
        {
            "fieldname": "customer_name",
            "label": "Party Name",
            "fieldtype": "Data",
            "width": 180
        }
    ]

    item_groups = sorted(set(
        (item.item_group or "Not Set") for item in invoice_items
    ))

    group_fields = {}
    for index, item_group in enumerate(item_groups, start=1):
        fieldname = f"group_{index}"
        group_fields[item_group] = fieldname

        columns.append({
            "fieldname": fieldname,
            "label": item_group,
            "fieldtype": "Float",
            "width": 130
        })

    columns.append({
        "fieldname": "grand_total",
        "label": "Grand Total",
        "fieldtype": "Float",
        "width": 130
    })

    return columns, group_fields


# 4. Party-wise (date + party) data with total qty
def get_data(invoices, invoice_items, group_fields):
    invoice_map = {inv.name: inv for inv in invoices}

    party_data = {}
    column_totals = defaultdict(float)

    for item in invoice_items:
        invoice = invoice_map.get(item.parent)
        if not invoice:
            continue

        key = (invoice.posting_date, invoice.customer)

        if key not in party_data:
            row = {
                "posting_date": invoice.posting_date,
                "customer_name": invoice.customer_name,
                "grand_total": 0
            }
            for fieldname in group_fields.values():
                row[fieldname] = 0
            party_data[key] = row

        fieldname = group_fields.get(item.item_group or "Not Set")
        if not fieldname:
            continue

        qty = flt(item.qty)

        party_data[key][fieldname] += qty
        party_data[key]["grand_total"] += qty
        column_totals[fieldname] += qty

    data = sorted(
        party_data.values(),
        key=lambda x: (x["posting_date"], x["customer_name"] or "")
    )

    if data:
        total_row = {
            "posting_date": None,
            "customer_name": "GRAND TOTAL",
            "grand_total": sum(r["grand_total"] for r in data)
        }
        for fieldname in group_fields.values():
            total_row[fieldname] = column_totals[fieldname]

        data.append(total_row)

    return data