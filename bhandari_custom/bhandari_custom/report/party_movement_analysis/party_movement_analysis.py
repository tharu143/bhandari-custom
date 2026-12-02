import frappe
from frappe.utils import getdate, flt


def execute(filters=None):
    filters = filters or {}

    validate_filters(filters)

    columns = get_columns()

    purchase_data = get_purchase_data(filters)
    sales_data = get_sales_data(filters)

    data = combine_data(purchase_data, sales_data)
    data = calculate_totals(data)
    data = add_grand_total(data)

    customer_name = frappe.db.get_value(                      #shows selected customer name at first row
        "Customer",
        filters.get("customer"),
        "customer_name"
    )

    from_date = getdate(filters.get("from_date")).strftime("%d-%b-%y")           #shows selected from date and to date at second row
    to_date = getdate(filters.get("to_date")).strftime("%d-%b-%y")
#static word
    message = f"""
        <div style="text-align:center;">                            
            <h3><b>{frappe.utils.escape_html(customer_name or "")}</b></h3>                                   
            <h4>Movement Analysis</h4>
            <h5>{from_date} to {to_date}</h5>
        </div>
    """

    return columns, data, message


# 1. Validate Filters
def validate_filters(filters):

    if not filters.get("from_date"):
        frappe.throw("Please select From Date")

    if not filters.get("to_date"):
        frappe.throw("Please select To Date")

    if not filters.get("customer"):
        frappe.throw("Please select Customer")

    if getdate(filters.get("from_date")) > getdate(filters.get("to_date")):
        frappe.throw("From Date cannot be greater than To Date")

# 2. Report Columns
def get_columns():

    return [
        {
            "fieldname": "item_code",
            "label": "Item",
            "fieldtype": "Link",
            "options": "Item",
            "width": 250
        },
        {
            "fieldname": "purchase_qty",
            "label": "Quantity",
            "fieldtype": "Float",
            "width": 130
        },
        {
            "fieldname": "purchase_rate",
            "label": "Eff. Rate",
            "fieldtype": "Currency",
            "width": 140
        },
        {
            "fieldname": "purchase_value",
            "label": "Value",
            "fieldtype": "Currency",
            "width": 130
        },
        {
            "fieldname": "sales_qty",
            "label": "Quantity",
            "fieldtype": "Float",
            "width": 130
        },
        {
            "fieldname": "sales_rate",
            "label": "Eff. Rate",
            "fieldtype": "Currency",
            "width": 140
        },
        {
            "fieldname": "sales_value",
            "label": "Value",
            "fieldtype": "Currency",
            "width": 130
        }
    ]


# 3. Fetch Purchase Data
def get_purchase_data(filters):

    invoices = frappe.get_all(
        "Purchase Invoice",
        filters={
            "supplier": filters.get("customer"),
            "posting_date": [
                "between",
                [filters.get("from_date"), filters.get("to_date")]
            ],
            "docstatus": 1
        },
        fields=["name"]
    )

    result = []

    for invoice in invoices:

        items = frappe.get_all(
            "Purchase Invoice Item",
            filters={
                "parent": invoice.name
            },
            fields=[
                "item_code",
                "qty",
                "rate",
                "amount"
            ]
        )

        for item in items:

            result.append({
                "item_code": item.item_code,
                "purchase_qty": flt(item.qty),
                "purchase_value": flt(item.amount)
            })

    return result


# 4. Fetch Sales Data
def get_sales_data(filters):

    invoices = frappe.get_all(
        "Sales Invoice",
        filters={
            "customer": filters.get("customer"),
            "posting_date": [
                "between",
                [filters.get("from_date"), filters.get("to_date")]
            ],
            "docstatus": 1
        },
        fields=["name"]
    )

    result = []

    for invoice in invoices:

        items = frappe.get_all(
            "Sales Invoice Item",
            filters={
                "parent": invoice.name
            },
            fields=[
                "item_code",
                "qty",
                "rate",
                "amount"
            ]
        )

        for item in items:

            result.append({
                "item_code": item.item_code,
                "sales_qty": flt(item.qty),
                "sales_value": flt(item.amount)
            })

    return result


# 5. Combine Purchase and Sales Data
def combine_data(purchase_data, sales_data):

    combined = {}

    for item in purchase_data:

        item_code = item["item_code"]

        if item_code not in combined:

            combined[item_code] = {
                "item_code": item_code,
                "purchase_qty": 0,
                "purchase_value": 0,
                "sales_qty": 0,
                "sales_value": 0
            }

        combined[item_code]["purchase_qty"] += item["purchase_qty"]

        combined[item_code]["purchase_value"] += item["purchase_value"]

    for item in sales_data:

        item_code = item["item_code"]

        if item_code not in combined:

            combined[item_code] = {
                "item_code": item_code,
                "purchase_qty": 0,
                "purchase_value": 0,
                "sales_qty": 0,
                "sales_value": 0
            }

        combined[item_code]["sales_qty"] += item["sales_qty"]

        combined[item_code]["sales_value"] += item["sales_value"]

    return list(combined.values())


# 6. Calculate Effective Rate
def calculate_totals(data):

    for item in data:

        if item["purchase_qty"]:
            item["purchase_rate"] = (
                item["purchase_value"] / item["purchase_qty"]
            )
        else:
            item["purchase_rate"] = 0

        if item["sales_qty"]:
            item["sales_rate"] = (
                item["sales_value"] / item["sales_qty"]
            )
        else:
            item["sales_rate"] = 0

    return data


# 7. Add Grand Total
def add_grand_total(data):

    total_sales_value = 0

    for item in data:
        total_sales_value += flt(item["sales_value"])

    data.append({
        "item_code": "Grand Total",
        "purchase_qty": None,
        "purchase_rate": None,
        "purchase_value": None,
        "sales_qty": None,
        "sales_rate": None,
        "sales_value": total_sales_value
    })

    return data
