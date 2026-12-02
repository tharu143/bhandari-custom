import frappe


def execute(filters=None):
    filters = filters or {}

    conditions = ["si.docstatus = 1"]
    values = {}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    warehouse = filters.get("warehouse")

    if from_date and to_date:
        conditions.append("si.posting_date BETWEEN %(from_date)s AND %(to_date)s")
        values["from_date"] = from_date
        values["to_date"] = to_date

    # Warehouse filter: show only the selected warehouse
    if warehouse:
        conditions.append("sii.warehouse = %(warehouse)s")
        values["warehouse"] = warehouse

    # Fetch Sales Invoice item details (warehouse is stored in the item table)
    invoices = frappe.db.sql(
        f"""
        SELECT
            si.posting_date,
            sii.warehouse,
            SUM(sii.amount) AS total
        FROM `tabSales Invoice` si
        INNER JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
        WHERE {" AND ".join(conditions)}
        GROUP BY si.posting_date, sii.warehouse
        ORDER BY si.posting_date
        """,
        values,
        as_dict=True,
    )

    # Get individual warehouse names
    places = sorted(set(
        invoice.warehouse
        for invoice in invoices
        if invoice.warehouse
    ))

    columns = [
        {
            "fieldname": "posting_date",
            "label": "Date",
            "fieldtype": "Date",
            "width": 150
        },
        {
            "fieldname": "total",
            "label": "Total Net Sale",
            "fieldtype": "Currency",
            "width": 150
        }
    ]

    # Dynamic warehouse columns
    for place in places:
        columns.append({
            "fieldname": frappe.scrub(place),
            "label": place,
            "fieldtype": "Currency",
            "width": 150
        })

    grouped_data = {}

    for invoice in invoices:
        date = invoice.posting_date
        total = invoice.total
        place = invoice.warehouse

        if date not in grouped_data:
            grouped_data[date] = {
                "posting_date": date,
                "total": 0
            }

            for p in places:
                grouped_data[date][frappe.scrub(p)] = 0

        grouped_data[date]["total"] += total

        if place:
            grouped_data[date][frappe.scrub(place)] += total

    data = list(grouped_data.values())

    return columns, data