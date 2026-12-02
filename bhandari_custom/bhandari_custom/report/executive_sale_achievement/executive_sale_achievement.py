import frappe
from frappe.utils import (
    flt,
    getdate,
    get_first_day,
    today
)


def execute(filters=None):

    filters = frappe._dict(filters or {})

    if not filters.get("from_date"):
        filters.from_date = get_first_day(today())

    if not filters.get("to_date"):
        filters.to_date = today()

    validate_filters(filters)

    invoices = get_sales_invoices(filters)

    team_rows = get_sales_team(invoices)

    report_data = get_report_data(invoices, team_rows)

    columns = get_columns()

    data = get_final_data(report_data, filters)

    return columns, data


# --------------------------------------------------
# SECTION 1: VALIDATE FILTERS
# --------------------------------------------------

def validate_filters(filters):

    if getdate(filters.from_date) > getdate(filters.to_date):
        frappe.throw("From Date cannot be greater than To Date")


# --------------------------------------------------
# SECTION 2: FETCH SALES INVOICES
# --------------------------------------------------

def get_sales_invoices(filters):

    return frappe.get_all(
        "Sales Invoice",
        filters={
            "docstatus": 1,
            "posting_date": [
                "between",
                [filters.from_date, filters.to_date]
            ]
        },
        fields=[
            "name",
            "posting_date",
            "customer",
            "base_net_total",
            "base_grand_total",
            "is_return",
            "return_against"
        ],
        order_by="posting_date asc"
    )


# --------------------------------------------------
# SECTION 3: FETCH SALES TEAM (also for original
# invoices of returns)
# --------------------------------------------------

def get_sales_team(invoices):

    if not invoices:
        return []

    invoice_names = set()

    for invoice in invoices:

        invoice_names.add(invoice.name)

        if invoice.is_return and invoice.return_against:
            invoice_names.add(invoice.return_against)

    return frappe.get_all(
        "Sales Team",
        filters={
            "parent": ["in", list(invoice_names)],
            "parenttype": "Sales Invoice"
        },
        fields=[
            "parent",
            "sales_person",
            "allocated_percentage"
        ]
    )


# --------------------------------------------------
# SECTION 4: CALCULATE EXECUTIVE-WISE SALES
# --------------------------------------------------

def get_report_data(invoices, team_rows):

    report_data = {}

    invoice_team_map = {}

    for team in team_rows:

        if not team.sales_person:
            continue

        invoice_team_map.setdefault(
            team.parent, []
        ).append(team)

    for invoice in invoices:

        teams = invoice_team_map.get(invoice.name, [])

        # Return invoice without team: use original invoice team
        if not teams and invoice.is_return and invoice.return_against:

            teams = invoice_team_map.get(
                invoice.return_against, []
            )

        for team in teams:

            executive = team.sales_person

            percentage = flt(team.allocated_percentage)

            # Only one sales person and no percentage = 100%
            if len(teams) == 1 and not percentage:
                percentage = 100

            percentage = percentage / 100

            net_total = flt(invoice.base_net_total) * percentage

            grand_total = flt(invoice.base_grand_total) * percentage

            if executive not in report_data:

                report_data[executive] = {
                    "sales_without_tax": 0,
                    "sales_with_tax": 0,
                    "sales_return": 0
                }

            if invoice.is_return:

                report_data[executive]["sales_return"] += abs(net_total)

            else:

                report_data[executive]["sales_without_tax"] += net_total

                report_data[executive]["sales_with_tax"] += grand_total

    return report_data


# --------------------------------------------------
# SECTION 5: FETCH SALES TARGET
# --------------------------------------------------

def get_fiscal_years(from_date, to_date):

    return frappe.get_all(
        "Fiscal Year",
        filters={
            "year_start_date": ["<=", to_date],
            "year_end_date": [">=", from_date]
        },
        fields=[
            "name",
            "year_start_date",
            "year_end_date"
        ]
    )


def get_sales_target(executive, from_date, to_date, fiscal_years):

    from_date = getdate(from_date)

    to_date = getdate(to_date)

    total_target = 0

    for fy in fiscal_years:

        fy_start = getdate(fy.year_start_date)

        fy_end = getdate(fy.year_end_date)

        overlap_start = max(from_date, fy_start)

        overlap_end = min(to_date, fy_end)

        if overlap_start > overlap_end:
            continue

        total_days = (fy_end - fy_start).days + 1

        selected_days = (overlap_end - overlap_start).days + 1

        target_rows = frappe.get_all(
            "Target Detail",
            filters={
                "parent": executive,
                "parenttype": "Sales Person",
                "fiscal_year": fy.name
            },
            fields=[
                "target_amount",
                "item_group"
            ]
        )

        # Use the "All Item Groups" target (or empty Item Group)
        annual_target = sum(
            flt(row.target_amount)
            for row in target_rows
            if not row.item_group or row.item_group == "All Item Groups"
        )

        # If no "All Item Groups" row, add all rows as fallback
        if not annual_target:
            annual_target = sum(
                flt(row.target_amount) for row in target_rows
            )

        if total_days:

            total_target += annual_target * selected_days / total_days

    return flt(total_target)


# --------------------------------------------------
# SECTION 6: GET REPORT COLUMNS
# --------------------------------------------------

def get_columns():

    return [

        {
            "fieldname": "executive",
            "label": "Executive",
            "fieldtype": "Data",
            "width": 200
        },

        {
            "fieldname": "sales_without_tax",
            "label": "Sales Without Tax",
            "fieldtype": "Currency",
            "width": 160
        },

        {
            "fieldname": "sales_with_tax",
            "label": "Sales With Tax",
            "fieldtype": "Currency",
            "width": 160
        },

        {
            "fieldname": "sales_return",
            "label": "Sales Return",
            "fieldtype": "Currency",
            "width": 150
        },

        {
            "fieldname": "achieved",
            "label": "% Achieved",
            "fieldtype": "Percent",
            "width": 120
        }

    ]


# --------------------------------------------------
# SECTION 7: PREPARE FINAL REPORT DATA
# --------------------------------------------------

def get_final_data(report_data, filters):

    data = []

    total_sales_without_tax = 0
    total_sales_with_tax = 0
    total_sales_return = 0
    total_target = 0

    fiscal_years = get_fiscal_years(
        filters.from_date,
        filters.to_date
    )

    for executive, values in sorted(report_data.items()):

        sales_without_tax = flt(values["sales_without_tax"])
        sales_with_tax = flt(values["sales_with_tax"])
        sales_return = flt(values["sales_return"])

        target_amount = get_sales_target(
            executive,
            filters.from_date,
            filters.to_date,
            fiscal_years
        )

        net_sales = sales_without_tax - sales_return

        achieved = (
            (net_sales / target_amount) * 100
            if target_amount else 0
        )

        data.append({
            "executive": executive,
            "sales_without_tax": sales_without_tax,
            "sales_with_tax": sales_with_tax,
            "sales_return": sales_return,
            "achieved": achieved
        })

        total_sales_without_tax += sales_without_tax
        total_sales_with_tax += sales_with_tax
        total_sales_return += sales_return
        total_target += target_amount

    # --------------------------------------------------
    # SECTION 8: FINAL TOTAL ROW
    # --------------------------------------------------

    if data:

        total_net_sales = (
            total_sales_without_tax - total_sales_return
        )

        total_achievement = (
            (total_net_sales / total_target) * 100
            if total_target else 0
        )

        data.append({
            "executive": "TOTAL",
            "bold": 1,
            "sales_without_tax": total_sales_without_tax,
            "sales_with_tax": total_sales_with_tax,
            "sales_return": total_sales_return,
            "achieved": total_achievement
        })

    return data