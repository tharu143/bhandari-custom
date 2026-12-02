# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import flt


def execute(filters=None):

    filters = filters or {}

    columns = get_columns()
    data = get_data(filters)

    return columns, data


def get_columns():

    columns = [
        {
            "fieldname": "party_name",
            "label": "Party Name",
            "fieldtype": "Link",
            "options": "Customer",
            "width": 150
        },
        {
            "fieldname": "credit_limit",
            "label": "Credit Limit",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "current_outstanding",
            "label": "Current Outstanding",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "last_amount_received",
            "label": "Last Amount Received",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "last_amount_received_date",
            "label": "Last Amount Received Date",
            "fieldtype": "Date",
            "width": 150
        }
    ]

    return columns


def get_data(filters):

    data = []

    # Customer filter: only the selected customer
    customer_filters = {}

    if filters.get("customer"):
        customer_filters["name"] = filters.get("customer")

    customers = frappe.get_all(
        "Customer",
        filters=customer_filters,
        fields=["name", "customer_name"]
    )

    for customer in customers:

        # Credit Limit

        customer_doc = frappe.get_doc(
            "Customer",
            customer.name
        )

        credit_limit = 0

        if customer_doc.credit_limits:
            credit_limit = flt(
                customer_doc.credit_limits[0].credit_limit
            )

        # Current Outstanding

        invoices = frappe.get_all(
            "Sales Invoice",
            filters={
                "docstatus": 1,
                "customer": customer.name
            },
            fields=["outstanding_amount"]
        )

        outstanding = sum(
            flt(invoice.outstanding_amount)
            for invoice in invoices
        )

        # Last Amount Received (within filter dates)

        payment_filters = {
            "party_type": "Customer",
            "party": customer.name,
            "docstatus": 1,
            "payment_type": "Receive"
        }

        if filters.get("from_date") and filters.get("to_date"):
            payment_filters["posting_date"] = [
                "between",
                [filters.get("from_date"), filters.get("to_date")]
            ]

        elif filters.get("from_date"):
            payment_filters["posting_date"] = [
                ">=", filters.get("from_date")
            ]

        elif filters.get("to_date"):
            payment_filters["posting_date"] = [
                "<=", filters.get("to_date")
            ]

        payments = frappe.get_all(
            "Payment Entry",
            filters=payment_filters,
            fields=[
                "name",
                "paid_amount",
                "posting_date"
            ],
            order_by="posting_date desc, creation desc",
            limit_page_length=1
        )

        last_amount_received = 0
        last_amount_received_date = None

        if payments:

            last_amount_received = flt(
                payments[0].paid_amount
            )

            last_amount_received_date = payments[0].posting_date

        # Prepare Row

        row = {
            "party_name": customer.name,
            "credit_limit": credit_limit,
            "current_outstanding": outstanding,
            "last_amount_received": last_amount_received,
            "last_amount_received_date": last_amount_received_date
        }

        data.append(row)

    return data