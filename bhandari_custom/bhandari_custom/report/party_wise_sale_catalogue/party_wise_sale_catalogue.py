import frappe


def execute(filters=None):
    filters = filters or {}

    conditions = ["si.docstatus = 1"]
    values = {}

    if filters.get("from_date"):
        conditions.append("si.posting_date >= %(from_date)s")
        values["from_date"] = filters["from_date"]

    if filters.get("to_date"):
        conditions.append("si.posting_date <= %(to_date)s")
        values["to_date"] = filters["to_date"]

    if filters.get("customer"):
        conditions.append("si.customer = %(customer)s")
        values["customer"] = filters["customer"]

    if filters.get("warehouse"):
        conditions.append("sii.warehouse = %(warehouse)s")
        values["warehouse"] = filters["warehouse"]

    rows = frappe.db.sql(
        """
        SELECT
            sii.warehouse,
            si.customer,
            si.customer_name,
            sii.item_group,
            SUM(sii.qty) AS qty
        FROM `tabSales Invoice` si
        INNER JOIN `tabSales Invoice Item` sii
            ON sii.parent = si.name
        WHERE {conditions}
        GROUP BY sii.warehouse, si.customer, si.customer_name, sii.item_group
        ORDER BY sii.warehouse, si.customer_name
        """.format(conditions=" AND ".join(conditions)),
        values,
        as_dict=True,
    )

    columns = [
        {
            "fieldname": "warehouse",
            "label": "Depot",
            "fieldtype": "Data",
            "width": 200,
        },
        {
            "fieldname": "name_of_distributors",
            "label": "Name Of Distributors",
            "fieldtype": "Data",
            "width": 200,
        },
    ]

    result = {}
    item_groups = {}  # fieldname -> item group label

    for r in rows:
        key = (r.warehouse, r.customer)

        if key not in result:
            result[key] = {
                "warehouse": r.warehouse,
                "name_of_distributors": r.customer_name,
            }

        group = r.item_group or "Not Set"
        fieldname = frappe.scrub(group)
        item_groups[fieldname] = group

        result[key][fieldname] = result[key].get(fieldname, 0) + (r.qty or 0)

    for fieldname, label in item_groups.items():
        columns.append({
            "fieldname": fieldname,
            "label": label,
            "fieldtype": "Float",
            "width": 120,
        })

    columns.append({
        "fieldname": "total",
        "label": "Total",
        "fieldtype": "Float",
        "width": 120,
    })

    for row in result.values():
        for fieldname in item_groups:
            row.setdefault(fieldname, 0)
        row["total"] = sum(row[f] for f in item_groups)

    return columns, list(result.values())