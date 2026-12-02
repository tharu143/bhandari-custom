# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils.nestedset import get_descendants_of


def execute(filters=None):
    filters = filters or {}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    warehouse = filters.get("warehouse")

    columns = [
        {"fieldname": "posting_date", "label": "Date", "fieldtype": "Data", "width": 150},
        {"fieldname": "customer", "label": "Party", "fieldtype": "Data", "width": 250},
        {"fieldname": "amount", "label": "Amount", "fieldtype": "Currency", "width": 150},
    ]

    conditions = ["si.docstatus = 1"]
    values = {}

    if from_date and to_date:
        conditions.append("si.posting_date BETWEEN %(from_date)s AND %(to_date)s")
        values["from_date"] = from_date
        values["to_date"] = to_date

    # Warehouse filter: selected warehouse + its child warehouses (if it is a group)
    if warehouse:
        allowed = [warehouse] + (get_descendants_of("Warehouse", warehouse) or [])
        conditions.append("sii.warehouse IN %(warehouses)s")
        values["warehouses"] = tuple(allowed)

    rows = frappe.db.sql(
        f"""
        SELECT
            si.posting_date,
            si.customer,
            IFNULL(sii.warehouse, 'No Warehouse') AS warehouse,
            SUM(sii.amount) AS amount
        FROM `tabSales Invoice` si
        INNER JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
        WHERE {" AND ".join(conditions)}
        GROUP BY si.name, sii.warehouse
        ORDER BY sii.warehouse, si.posting_date
        """,
        values,
        as_dict=True,
    )

    warehouses = sorted(set(row.warehouse for row in rows))

    data = []
    grand_total = 0

    for wh in warehouses:
        wh_total = 0

        # Warehouse heading row
        data.append({
            "posting_date": "",
            "customer": wh,
            "amount": None,
            "is_heading": 1,
        })

        for row in rows:
            if row.warehouse == wh:
                data.append({
                    "posting_date": row.posting_date,
                    "customer": row.customer,
                    "amount": row.amount,
                })
                wh_total += row.amount

        data.append({
            "posting_date": "TOTAL",
            "customer": "",
            "amount": wh_total,
            "is_total": 1,
        })

        grand_total += wh_total

    if data:
        data.append({
            "posting_date": "GRAND TOTAL",
            "customer": "",
            "amount": grand_total,
            "is_total": 1,
        })

    return columns, data