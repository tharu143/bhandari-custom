# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe


def execute(filters=None):
    filters = filters or {}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    warehouse = filters.get("warehouse")

    conditions = ["1=1"]
    values = {}

    if from_date and to_date:
        conditions.append("si.posting_date BETWEEN %(from_date)s AND %(to_date)s")
        values["from_date"] = from_date
        values["to_date"] = to_date

    # Warehouse filter: show only the selected warehouse
    if warehouse:
        conditions.append("sii.warehouse = %(warehouse)s")
        values["warehouse"] = warehouse

    # 1. Fetch Sales Invoice items (warehouse is stored in the item table)
    invoices = frappe.db.sql(
        f"""
        SELECT
            si.posting_date,
            IFNULL(sii.warehouse, 'No Warehouse') AS warehouse,
            SUM(sii.amount) AS total
        FROM `tabSales Invoice` si
        INNER JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
        WHERE {" AND ".join(conditions)}
        GROUP BY si.posting_date, sii.warehouse
        """,
        values,
        as_dict=True,
    )

    # 2. Get dynamic places (warehouses)
    places = sorted(set(invoice.warehouse for invoice in invoices))

    # 3. Create columns
    columns = [
        {
            "fieldname": "posting_date",
            "label": "Date",
            "fieldtype": "Data",
            "width": 150
        }
    ]

    for index, place in enumerate(places):
        columns.append({
            "fieldname": f"place_{index}",
            "label": place,
            "fieldtype": "Currency",
            "options": "Currency",
            "width": 150
        })

    columns.append({
        "fieldname": "row_total",
        "label": "Total",
        "fieldtype": "Currency",
        "options": "Currency",
        "width": 150
    })

    # 4. Prepare date-wise data
    data_dict = {}

    for invoice in invoices:

        date = str(invoice.posting_date)
        place = invoice.warehouse

        if date not in data_dict:
            data_dict[date] = {
                "posting_date": date,
                "row_total": 0
            }

        place_index = places.index(place)
        fieldname = f"place_{place_index}"

        data_dict[date][fieldname] = (
            data_dict[date].get(fieldname, 0) + invoice.total
        )

        data_dict[date]["row_total"] += invoice.total

    # 5. Convert dictionary into report rows
    data = []

    for date in sorted(data_dict):
        data.append(data_dict[date])

    # 6. Calculate grand total
    grand_total = {
        "posting_date": "Grand Total",
        "row_total": 0
    }

    for index in range(len(places)):
        grand_total[f"place_{index}"] = 0

    for row in data:

        grand_total["row_total"] += row["row_total"]

        for index in range(len(places)):
            fieldname = f"place_{index}"
            grand_total[fieldname] += row.get(fieldname, 0)

    data.append(grand_total)

    return columns, data