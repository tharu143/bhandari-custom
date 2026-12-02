import frappe
from frappe.utils import flt, getdate, formatdate, nowdate, add_months

# One place to define the 4 sub-columns: (key, label, fieldtype)
MEASURES = [
    ("qty",           "Quantity",        "Float"),
    ("amount",        "Quantity Amount", "Currency"),
    ("return_qty",    "Return",          "Float"),
    ("return_amount", "Return Amount",   "Currency"),
]


def empty_values():
    return {key: 0 for key, _, _ in MEASURES}


def execute(filters=None):
    filters = frappe._dict(filters or {})
    validate_filters(filters)

    message = get_message(filters)

    invoices = get_invoices(filters)
    if not invoices:
        return get_columns([]), [], message

    invoice_names = [d.name for d in invoices]

    invoice_items = frappe.get_all(
        "Sales Invoice Item",
        filters={"parent": ["in", invoice_names], "parenttype": "Sales Invoice"},
        fields=["parent", "item_group", "qty", "amount"],   # amount added
        order_by="item_group asc",
    )
    if not invoice_items:
        return get_columns([]), [], message

    # Load sales team for the invoices AND for the original invoices of returns
    team_invoice_names = set(invoice_names)
    for inv in invoices:
        if inv.is_return and inv.return_against:
            team_invoice_names.add(inv.return_against)

    sales_team = frappe.get_all(
        "Sales Team",
        filters={"parent": ["in", list(team_invoice_names)], "parenttype": "Sales Invoice"},
        fields=["parent", "sales_person", "allocated_percentage"],
    )

    # Sales team map
    invoice_team_map = {}
    for team in sales_team:
        if not team.sales_person:
            continue
        invoice_team_map.setdefault(team.parent, []).append({
            "sales_person": team.sales_person,
            "allocated_percentage": flt(team.allocated_percentage),
        })

    # Invoice map
    invoice_map = {
        inv.name: {"is_return": inv.is_return, "return_against": inv.return_against}
        for inv in invoices
    }

    # Report data: Executive -> Item Group -> 4 values
    report_data = {}
    for row in invoice_items:
        invoice_name = row.parent
        item_group = row.item_group or "No Item Group"

        info = invoice_map.get(invoice_name, {})
        is_return = info.get("is_return")
        return_against = info.get("return_against")

        teams = invoice_team_map.get(invoice_name, [])
        if is_return and not teams and return_against:
            teams = invoice_team_map.get(return_against, [])
        if not teams:
            continue

        quantity = abs(flt(row.qty))
        amount = abs(flt(row.amount))

        for team in teams:
            executive = team["sales_person"]

            # Executive filter: skip everyone else
            if filters.get("executive") and executive != filters.executive:
                continue

            percentage = flt(team["allocated_percentage"])
            if len(teams) == 1 and not percentage:
                percentage = 100

            allocated_qty = quantity * percentage / 100
            allocated_amount = amount * percentage / 100

            values = report_data.setdefault(executive, {}).setdefault(item_group, empty_values())

            if is_return:
                values["return_qty"] += allocated_qty
                values["return_amount"] += allocated_amount
            else:
                values["qty"] += allocated_qty
                values["amount"] += allocated_amount

    if not report_data:
        return get_columns([]), [], message

    # Only item groups that have data, alphabetical
    item_groups = sorted(
        {g for groups in report_data.values() for g in groups},
        key=lambda g: g.lower(),
    )

    columns = get_columns(item_groups)
    data = get_report_data(report_data, item_groups)

    return columns, data, message


def get_message(filters):
    executive_text = ""
    if filters.get("executive"):
        executive_text = f"<div style='font-size:14px;'>Executive: {filters.executive}</div>"

    return f"""
        <div style="text-align:center; margin-bottom:10px;">
            <div style="font-size:20px; font-weight:bold;">ProductWise</div>
            <div style="font-size:14px;">
                From Date: {formatdate(filters.from_date)}
                &nbsp;&nbsp; To Date: {formatdate(filters.to_date)}
            </div>
            {executive_text}
        </div>
    """


def validate_filters(filters):
    if not filters.get("from_date"):
        filters["from_date"] = add_months(nowdate(), -1)

    if not filters.get("to_date"):
        filters["to_date"] = nowdate()

    if getdate(filters.from_date) > getdate(filters.to_date):
        frappe.throw("From Date cannot be greater than To Date")


def get_invoices(filters):
    return frappe.get_all(
        "Sales Invoice",
        filters={
            "docstatus": 1,
            "posting_date": ["between", [filters.from_date, filters.to_date]],
        },
        fields=["name", "posting_date", "customer", "is_return", "return_against"],
        order_by="posting_date asc",
    )


def get_columns(item_groups):
    columns = [{
        "label": "Executive",
        "fieldname": "executive",
        "fieldtype": "Data",
        "width": 180,
    }]

    for index, item_group in enumerate(item_groups):
        for key, label, fieldtype in MEASURES:
            columns.append({
                # Label format "<Item Group> - <Sub heading>": JS uses it for the header
                "label": f"{item_group} - {label}",
                "fieldname": f"{key}_{index}",      # unique: qty_0, amount_0, return_qty_0 ...
                "fieldtype": fieldtype,
                "width": 120,
            })

    return columns


def get_report_data(report_data, item_groups):
    data = []
    totals = {g: empty_values() for g in item_groups}

    for executive in sorted(report_data.keys()):
        row = {"executive": executive}
        executive_groups = report_data[executive]

        for index, item_group in enumerate(item_groups):
            values = executive_groups.get(item_group, empty_values())

            for key, _, _ in MEASURES:
                value = flt(values.get(key, 0))
                row[f"{key}_{index}"] = value
                totals[item_group][key] += value

        data.append(row)

    # Total row (last)
    total_row = {"executive": "TOTAL", "bold": 1}
    for index, item_group in enumerate(item_groups):
        for key, _, _ in MEASURES:
            total_row[f"{key}_{index}"] = flt(totals[item_group][key])

    if data:
        data.append(total_row)

    return data