# -*- coding: utf-8 -*-
import frappe
from bhandari_custom.api.utils import (
    amend_doc,
    cancel_doc,
    create_doc,
    delete_doc,
    get_doc_detail,
    list_docs,
    submit_doc,
    update_doc,
)

DOCTYPE = "Delivery Note"


@frappe.whitelist()
def list_delivery_note(status=None, search=None, warehouse=None, limit=30, offset=0):
    """List Delivery Notes with safe filtering."""
    return list_docs(DOCTYPE, status=status, search=search, warehouse=warehouse, limit=limit, offset=offset)


@frappe.whitelist()
def get_delivery_note(name):
    """Get a single Delivery Note with items, taxes, custom fields, and action flags."""
    return get_doc_detail(DOCTYPE, name)


@frappe.whitelist()
def create_delivery_note(data=None):
    """Create a Draft Delivery Note."""
    return create_doc(DOCTYPE, data)


@frappe.whitelist()
def update_delivery_note(name, data=None):
    """Update a Draft Delivery Note."""
    return update_doc(DOCTYPE, name, data)


@frappe.whitelist()
def delete_delivery_note(name):
    """Delete a Draft Delivery Note."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_delivery_note(name):
    """Submit a Draft Delivery Note."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_delivery_note(name):
    """Cancel a Submitted Delivery Note."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def amend_delivery_note(name, data=None):
    """Amend a Cancelled Delivery Note into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)
