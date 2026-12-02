# -*- coding: utf-8 -*-
import frappe
from bhandari_custom.api.utils import (
    cancel_doc,
    create_doc,
    delete_doc,
    get_doc_detail,
    list_docs,
    submit_doc,
    update_doc,
)

DOCTYPE = "Sales Invoice"


@frappe.whitelist()
def list_sales_invoice(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Sales Invoices with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_sales_invoice(name):
    """Get a single Sales Invoice with items, taxes, custom fields, and action flags."""
    return get_doc_detail(DOCTYPE, name)


@frappe.whitelist()
def create_sales_invoice(data=None):
    """Create a Draft Sales Invoice."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_sales_invoice(name, data=None):
    """Update a Draft Sales Invoice."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_sales_invoice(name):
    """Delete a Draft Sales Invoice."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_sales_invoice(name):
    """Submit a Draft Sales Invoice."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_sales_invoice(name):
    """Cancel a Submitted Sales Invoice."""
    return cancel_doc(DOCTYPE, name)
