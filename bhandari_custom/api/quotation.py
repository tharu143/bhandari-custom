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

DOCTYPE = "Quotation"


@frappe.whitelist()
def list_quotation(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Quotations with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_quotation(name):
    """Get a single Quotation with items, taxes, custom fields, and action flags."""
    return get_doc_detail(DOCTYPE, name)


@frappe.whitelist()
def create_quotation(data=None):
    """Create a Draft Quotation."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_quotation(name, data=None):
    """Update a Draft Quotation."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_quotation(name):
    """Delete a Draft Quotation."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_quotation(name):
    """Submit a Draft Quotation."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_quotation(name):
    """Cancel a Submitted Quotation."""
    return cancel_doc(DOCTYPE, name)
