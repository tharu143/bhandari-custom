import frappe
from frappe.utils import flt


def execute(filters=None):

    filters = frappe._dict(filters or {})

    columns = get_columns(filters)
    data = get_data(filters)

    return columns, data


def get_columns(filters):

    columns = [
        {
            "fieldname": "territory",
            "label": "Area",
            "fieldtype": "Data",
            "width": 180
        }
    ]

    item_groups = frappe.get_all(
        "Sales Invoice Item",
        filters={
            "docstatus": 1,
            "parenttype": "Sales Invoice",
            "parent": ["in", frappe.get_all(
                "Sales Invoice",
                filters={
                    "docstatus": 1,
                    "posting_date": [
                        "between",
                        [filters.from_date, filters.to_date]
                    ],
                    **(
                        {"territory": filters.territory}
                        if filters.get("territory") else {}
                    )
                },
                pluck="name"
            )]
        },
        fields=["item_group"],
        distinct=True,
        order_by="item_group asc"
    )

    seen = set()

    for item in item_groups:

        group = item.item_group or "No Item Group"

        fieldname = frappe.scrub(group)

        # Same fieldname rendu thadava varama irukka
        if fieldname in seen:
            continue
        seen.add(fieldname)

        columns.append({
            "fieldname": fieldname,
            "label": group,
            "fieldtype": "Float",
            "width": 120
        })

    return columns


def get_data(filters):

    data = []

    invoice_filters = {
        "docstatus": 1,
        "posting_date": [
            "between",
            [filters.from_date, filters.to_date]
        ]
    }

    if filters.get("territory"):
        invoice_filters["territory"] = filters.territory

    invoices = frappe.get_all(
        "Sales Invoice",
        filters=invoice_filters,
        fields=["name", "territory"]
    )

    territory_data = {}
    total_data = {}

    for invoice in invoices:

        territory = invoice.territory or "Not Assigned"

        if territory not in territory_data:

            territory_data[territory] = {
                "territory": territory
            }

        invoice_items = frappe.get_all(
            "Sales Invoice Item",
            filters={
                "parent": invoice.name,
                "parenttype": "Sales Invoice"
            },
            fields=["item_group", "qty"]
        )

        for item in invoice_items:

            group = item.item_group or "No Item Group"

            fieldname = frappe.scrub(group)

            qty = flt(item.qty)

            # Initialize territory item group quantity

            territory_data[territory][fieldname] = (
                territory_data[territory].get(fieldname, 0) + qty
            )

            # Initialize and calculate total quantity

            total_data[fieldname] = (
                total_data.get(fieldname, 0) + qty
            )

    # Territory-wise report data

    data = list(territory_data.values())

    # Add TOTAL row

    total_row = {
        "territory": "TOTAL"
    }

    total_row.update(total_data)

    data.append(total_row)

    return data