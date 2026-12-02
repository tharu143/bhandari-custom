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

DOCTYPE = "Sales Order"


@frappe.whitelist()
def list_sales_order(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Sales Orders with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_sales_order(name):
    """Get a single Sales Order with items, taxes, custom fields, and action flags."""
    return get_doc_detail(DOCTYPE, name)


@frappe.whitelist()
def create_sales_order(data=None):
    """Create a Draft Sales Order."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_sales_order(name, data=None):
    """Update a Draft Sales Order."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_sales_order(name):
    """Delete a Draft Sales Order."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_sales_order(name):
    """Submit a Draft Sales Order."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_sales_order(name):
    """Cancel a Submitted Sales Order."""
    return cancel_doc(DOCTYPE, name)
