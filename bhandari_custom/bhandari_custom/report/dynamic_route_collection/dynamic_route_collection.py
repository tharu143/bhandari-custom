# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import getdate, flt

ROUTE_FIELD = "route"             # fieldname of the Route link field in Customer
ROUTE_NAME_FIELD = "route_name"   # fieldname of the name field in Route doctype


def execute(filters=None):

    filters = filters or {}

    validate_filters(filters)

    customer_route = get_customer_route_map()

    route_names = get_route_name_map()

    # (route_no, route_id) list - route_no always from the full list
    routes = get_routes(filters, customer_route)

    columns = get_columns(routes, route_names)

    data = get_data(filters, routes, customer_route)

    return columns, data


# STEP 1 - Validate Filters

def validate_filters(filters):

    if not filters.get("from_date"):
        frappe.throw("Please select From Date")

    if not filters.get("to_date"):
        frappe.throw("Please select To Date")

    if getdate(filters.get("from_date")) > getdate(filters.get("to_date")):
        frappe.throw("From Date cannot be greater than To Date")


# STEP 2 - Customer -> Route mapping

def get_customer_route_map():

    customers = frappe.get_all(
        "Customer",
        filters={ROUTE_FIELD: ["is", "set"]},
        fields=["name", ROUTE_FIELD]
    )

    return {c.name: c.get(ROUTE_FIELD) for c in customers}


# Route ID -> Route Name mapping (for showing on the report)

def get_route_name_map():

    routes = frappe.get_all(
        "Route",
        fields=["name", ROUTE_NAME_FIELD]
    )

    # if route name is empty, fall back to the ID
    return {r.name: (r.get(ROUTE_NAME_FIELD) or r.name) for r in routes}


def get_base_conditions(filters, with_customer=False):

    conditions = {
        "docstatus": 1,
        "party_type": "Customer",
        "posting_date": [
            "between",
            [
                filters.get("from_date"),
                filters.get("to_date")
            ]
        ],
        "party": ["is", "set"]
    }

    # customer filter is used only for the amounts,
    # NOT for route numbering (so route numbers never change)
    if with_customer and filters.get("customer"):
        conditions["party"] = filters.get("customer")

    return conditions


# STEP 3 - Fetch Routes (ALL routes, so route numbers never change)

def get_all_route_ids(filters, customer_route):

    entries = frappe.get_all(
        "Payment Entry",
        filters=get_base_conditions(filters),
        fields=["party"],
        distinct=True
    )

    return sorted(set(
        customer_route[e.party]
        for e in entries
        if e.party in customer_route
    ))


def get_routes(filters, customer_route):

    all_routes = get_all_route_ids(filters, customer_route)

    # route of the selected customer (if any)
    customer_route_id = None
    if filters.get("customer"):
        customer_route_id = customer_route.get(filters.get("customer"))

    routes = []

    for route_no, route_id in enumerate(all_routes, start=1):

        # if route selected in filter, keep only that route
        if filters.get("route") and route_id != filters.get("route"):
            continue

        # if customer selected in filter, keep only that customer's route
        if filters.get("customer") and route_id != customer_route_id:
            continue

        routes.append((route_no, route_id))

    return routes


# STEP 4 - Create Dynamic Columns

def get_columns(routes, route_names):

    columns = []

    for route_no, route_id in routes:

        # show route NAME, not route ID
        route_label = route_names.get(route_id, route_id)

        columns.append({
            "fieldname": f"route_{route_no}_day",
            "label": f"{route_label} - ROUTE {route_no}",
            "fieldtype": "Data",
            "width": 160
        })

        columns.append({
            "fieldname": f"route_{route_no}_receipt",
            "label": "RECEIPT'S",
            "fieldtype": "Currency",
            "width": 150
        })

        columns.append({
            "fieldname": f"route_{route_no}_payment",
            "label": "PAYMENT'S",
            "fieldtype": "Currency",
            "width": 150
        })

    return columns


# STEP 5 - Fetch Payment Entries

def get_payment_entries(filters):

    return frappe.get_all(
        "Payment Entry",
        filters=get_base_conditions(filters, with_customer=True),
        fields=[
            "posting_date",
            "payment_type",
            "party",
            "paid_amount"
        ]
    )


# STEP 6 - Calculate Route-wise Amounts

def get_data(filters, routes, customer_route):

    days = [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday"
    ]

    totals = {}

    for route_no, route_id in routes:

        totals[route_id] = {}

        for day in days:

            totals[route_id][day] = {
                "receipt": 0,
                "payment": 0
            }

    for entry in get_payment_entries(filters):

        route_id = customer_route.get(entry.party)

        if route_id not in totals:
            continue

        day = getdate(entry.posting_date).strftime("%A")

        if day not in days:
            continue

        amount = flt(entry.paid_amount)

        # Receipt column - no change
        if entry.payment_type == "Receive":
            totals[route_id][day]["receipt"] += amount

            # Payment column - amount the customer paid on that day
            totals[route_id][day]["payment"] += amount

    # STEP 7 - Prepare Final Report Rows

    data = []

    for day in days:

        row = {}

        for route_no, route_id in routes:

            row[f"route_{route_no}_day"] = day
            row[f"route_{route_no}_receipt"] = totals[route_id][day]["receipt"]
            row[f"route_{route_no}_payment"] = totals[route_id][day]["payment"]

        data.append(row)

    # STEP 8 - Calculate Total

    total_row = {}

    for route_no, route_id in routes:

        total_row[f"route_{route_no}_day"] = "TOTAL"
        total_row[f"route_{route_no}_receipt"] = sum(
            totals[route_id][d]["receipt"] for d in days
        )
        total_row[f"route_{route_no}_payment"] = sum(
            totals[route_id][d]["payment"] for d in days
        )

    data.append(total_row)

    return data