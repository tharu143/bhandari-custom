import frappe
from frappe import _
from frappe.utils import getdate


def execute(filters=None):

    filters = filters or {}

    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    customer = filters.get("customer")

    # Mandatory filter checks
    if not from_date:
        frappe.throw(_("Please select From Date"))

    if not to_date:
        frappe.throw(_("Please select To Date"))

    if not customer:
        frappe.throw(_("Please select Party (Customer)"))

    if getdate(from_date) > getdate(to_date):
        frappe.throw(_("From Date cannot be after To Date"))

    conditions = {
        "docstatus": 1,
        "posting_date": ["between", [from_date, to_date]],
        "customer": customer
    }

    columns = [
        {
            "fieldname": "month",
            "label": "Month",
            "fieldtype": "Data",
            "width": 200
        }
    ]

    invoices = frappe.get_all(
        "Sales Invoice",
        fields=["name", "posting_date"],
        filters=conditions
    )

    result = {}
    item_groups = {}

    for invoice in invoices:

        month_date = getdate(invoice.posting_date).replace(day=1)

        month = month_date.strftime("%b-%Y")

        if month not in result:
            result[month] = {
                "month": month,
                "month_date": month_date
            }

        invoice_items = frappe.get_all(
            "Sales Invoice Item",
            fields=["item_group", "qty"],
            filters={
                "parent": invoice.name,
                "parenttype": "Sales Invoice"
            },
            order_by="idx asc"
        )

        for item in invoice_items:

            group = item.item_group or "No Item Group"

            # fieldname safe-a irukka scrub use panrom
            fieldname = frappe.scrub(group)

            item_groups[fieldname] = group

            result[month][fieldname] = (
                result[month].get(fieldname, 0) + item.qty
            )

    for fieldname, group_name in item_groups.items():

        columns.append({
            "fieldname": fieldname,
            "label": group_name,
            "fieldtype": "Float",
            "width": 120
        })

    columns.append({
        "fieldname": "total",
        "label": "Total",
        "fieldtype": "Float",
        "width": 120
    })

    for row in result.values():

        for fieldname in item_groups:
            row.setdefault(fieldname, 0)

        row["total"] = sum(
            row.get(fieldname, 0) for fieldname in item_groups
        )

    sorted_result = sorted(
        result.values(),
        key=lambda row: row["month_date"]
    )

    for row in sorted_result:
        row.pop("month_date")

    # Data illana card varathu, so message kaattu
    if not sorted_result:
        customer_name = (
            frappe.db.get_value("Customer", customer, "customer_name")
            or customer
        )
        message = (
            f"<b>{customer_name} - Sales Report</b><br>"
            f"Selected dates la sales illa"
        )
        return columns, [], message

    # Card above the table: "xyz - Sales Report"
    report_summary = get_report_summary(customer)

    # columns, data, message, chart, report_summary
    return columns, sorted_result, None, None, report_summary


def get_report_summary(customer):

    customer_name = (
        frappe.db.get_value("Customer", customer, "customer_name")
        or customer
    )

    return [
        {
            "value": f"{customer_name} - Sales Report",
            "label": "Party Name",
            "datatype": "Data",
            "indicator": "blue"
        }
    ]