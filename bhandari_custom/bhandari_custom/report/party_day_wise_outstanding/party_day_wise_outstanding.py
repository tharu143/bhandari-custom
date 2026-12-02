# Copyright (c) 2026, Vivek and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import escape_html, nowdate, date_diff, formatdate


def execute(filters=None):

    filters = frappe._dict(filters or {})

    # Today's date
    today = nowdate()

    columns = [
        {
            "fieldname": "posting_date",
            "label": "DATE",
            "fieldtype": "Date",
            "width": 150
        },
        {
            "fieldname": "name",
            "label": "VOUCHER NO",
            "fieldtype": "Link",
            "options": "Sales Invoice",
            "width": 180
        },
        {
            "fieldname": "debit",
            "label": "DEBIT",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "adjusted_amount",
            "label": "ADJUSTED AMOUNT",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "invoice_value",
            "label": "INVOICE VALUE",
            "fieldtype": "Currency",
            "width": 150
        },
        {
            "fieldname": "bill_amount_pending",
            "label": "BILL AMOUNT PENDING",
            "fieldtype": "Currency",
            "width": 180
        },
        # NEW COLUMN: heading is today's date
        {
            "fieldname": "days_till_today",
            "label": formatdate(today),
            "fieldtype": "Int",
            "width": 120
        }
    ]

    conditions = {}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    customer = filters.get("customer")

    # Date filter
    if from_date and to_date:
        conditions["posting_date"] = ["between", [from_date, to_date]]

    # Customer filter
    if customer:
        conditions["customer"] = customer

    # Fetch Sales Invoices
    invoices = frappe.get_all(
        "Sales Invoice",
        fields=[
            "posting_date",
            "name",
            "grand_total",
            "paid_amount",
            "outstanding_amount"
        ],
        filters=conditions,
        order_by="posting_date asc"
    )

    data = []

    for invoice in invoices:
        data.append({
            "posting_date": invoice.posting_date,
            "name": invoice.name,
            "debit": invoice.grand_total,
            "adjusted_amount": invoice.paid_amount,
            "invoice_value": invoice.grand_total,
            "bill_amount_pending": invoice.outstanding_amount,
            # NEW: days between posting date and today
            "days_till_today": date_diff(today, invoice.posting_date)
        })

    # Customer name card above the report
    message = None
    if customer:
        customer_name = frappe.db.get_value("Customer", customer, "customer_name") or customer
        message = f"""
        <div style="
            text-align: center;
            font-weight: bold;
            font-size: 20px;
            padding: 12px;
            margin-bottom: 10px;
            border: 1px solid #d1d8dd;
            border-radius: 8px;
            background: #f8f9fa;
        ">
            {escape_html(customer_name)}
        </div>
        """

    return columns, data, message