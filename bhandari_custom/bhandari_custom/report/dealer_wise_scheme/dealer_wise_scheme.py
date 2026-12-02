# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt, formatdate


def execute(filters=None):

    filters = frappe._dict(filters or {})

    # Step 1: Fetch Sales Invoices
    invoices = get_sales_invoices(filters)

    # Step 2: Fetch Executives
    executive_map = get_sales_executives(invoices)

    # Step 3: Fetch Invoice Items
    item_map = get_sales_invoice_items(invoices)

    # Step 4: Get Dynamic Item Names
    item_details = {}

    for invoice_items in item_map.values():

        for item in invoice_items:

            if item.get("item_code"):

                item_details[item["item_code"]] = (
                    item.get("item_name") or item["item_code"]
                )

    item_list = [
        {
            "item_code": code,
            "item_name": name
        }
        for code, name in item_details.items()
    ]

    item_list.sort(key=lambda x: x["item_name"])

    # Step 5: Create Columns
    columns = get_columns(item_list)

    # Step 6: Calculate Party-wise Quantities
    data = get_report_data(
        invoices,
        executive_map,
        item_map,
        item_list
    )

    # Step 7: Start Date & End Date cards (shown above the table)
    report_summary = get_report_summary(filters)

    # columns, data, message, chart, report_summary
    return columns, data, None, None, report_summary


# --------------------------------------------------
# 0. REPORT SUMMARY (START DATE / END DATE)
# --------------------------------------------------

def get_report_summary(filters):

    return [
        {
            "value": formatdate(filters.get("from_date")) if filters.get("from_date") else "-",
            "label": "Start Date",
            "datatype": "Data",
            "indicator": "blue"
        },
        {
            "value": formatdate(filters.get("to_date")) if filters.get("to_date") else "-",
            "label": "End Date",
            "datatype": "Data",
            "indicator": "blue"
        }
    ]


# --------------------------------------------------
# 1. GET SALES INVOICES
# --------------------------------------------------

def get_sales_invoices(filters):

    conditions = {
        "docstatus": 1,
        "posting_date": [
            "between",
            [filters.from_date, filters.to_date]
        ]
    }

    # Optional Customer Filter
    if filters.get("customer"):

        conditions["customer"] = filters.customer

    invoices = frappe.get_all(
        "Sales Invoice",
        filters=conditions,
        fields=[
            "name",
            "customer",
            "customer_name",
            "posting_date",
            "is_return",
            "return_against"
        ],
        order_by="customer asc"
    )

    return invoices


# --------------------------------------------------
# 2. GET SALES EXECUTIVES
# --------------------------------------------------

def get_sales_executives(invoices):

    invoice_names = []

    for invoice in invoices:

        invoice_names.append(invoice.name)

        # Include original invoice for return executive lookup
        if invoice.return_against:

            invoice_names.append(invoice.return_against)

    invoice_names = list(set(invoice_names))

    if not invoice_names:
        return {}

    sales_team = frappe.get_all(
        "Sales Team",
        filters={
            "parent": ["in", invoice_names],
            "parenttype": "Sales Invoice"
        },
        fields=[
            "parent",
            "sales_person"
        ]
    )

    executive_map = {}

    for row in sales_team:

        executive_map.setdefault(row.parent, [])

        if row.sales_person:

            executive_map[row.parent].append(
                row.sales_person
            )

    return executive_map


# --------------------------------------------------
# 3. GET SALES INVOICE ITEMS
# --------------------------------------------------

def get_sales_invoice_items(invoices):

    invoice_names = [
        invoice.name for invoice in invoices
    ]

    if not invoice_names:
        return {}

    items = frappe.get_all(
        "Sales Invoice Item",
        filters={
            "parent": ["in", invoice_names],
            "parenttype": "Sales Invoice"
        },
        fields=[
            "parent",
            "item_code",
            "item_name",
            "qty"
        ]
    )

    item_map = {}

    for row in items:

        item_map.setdefault(row.parent, [])

        item_map[row.parent].append({
            "item_code": row.item_code,
            "item_name": row.item_name,
            "qty": flt(row.qty)
        })

    return item_map


# --------------------------------------------------
# 4. CREATE DYNAMIC COLUMNS
# --------------------------------------------------

def get_columns(item_list):

    columns = [

        {
            "fieldname": "party_name",
            "label": "Party Name",
            "fieldtype": "Link",
            "options": "Customer",
            "width": 180
        },

        {
            "fieldname": "executive",
            "label": "Executive",
            "fieldtype": "Data",
            "width": 150
        }

    ]

    # Dynamic Item Columns
    for index, item in enumerate(item_list):

        columns.append({
            "fieldname": f"item_{index}",
            "label": item["item_name"],
            "fieldtype": "Float",
            "width": 130
        })

    # Returns Column
    columns.append({
        "fieldname": "returns",
        "label": "Returns",
        "fieldtype": "Float",
        "width": 120
    })

    # Total Column
    columns.append({
        "fieldname": "total",
        "label": "Total",
        "fieldtype": "Float",
        "width": 120
    })

    return columns


# --------------------------------------------------
# 5. CALCULATE PARTY + EXECUTIVE ITEM QUANTITIES
# --------------------------------------------------

def get_report_data(
    invoices,
    executive_map,
    item_map,
    item_list
):

    data_map = {}

    # Create Item Code Index
    item_index = {
        item["item_code"]: index
        for index, item in enumerate(item_list)
    }

    for invoice in invoices:

        # Get Executive
        executives = executive_map.get(invoice.name, [])

        # For Return Invoice, get original invoice executive
        if not executives and invoice.return_against:

            executives = executive_map.get(
                invoice.return_against, []
            )

        if not executives:

            executives = ["Unassigned"]

        # Assuming one executive per invoice
        executive = executives[0]

        # Group by Party + Executive
        key = (invoice.customer, executive)

        if key not in data_map:

            data_map[key] = {
                "party_name": invoice.customer,
                "executive": executive,
                "returns": 0,
                "total": 0
            }

            # Initialize Dynamic Item Quantities
            for index in range(len(item_list)):

                data_map[key][f"item_{index}"] = 0

        # Get Invoice Items
        invoice_items = item_map.get(invoice.name, [])

        for item in invoice_items:

            qty = abs(flt(item["qty"]))

            # Sales Return Calculation
            if invoice.is_return:

                data_map[key]["returns"] += qty

            # Normal Sales Calculation
            else:

                item_code = item["item_code"]

                if item_code in item_index:

                    index = item_index[item_code]

                    data_map[key][f"item_{index}"] += qty

                    data_map[key]["total"] += qty

    return list(data_map.values())