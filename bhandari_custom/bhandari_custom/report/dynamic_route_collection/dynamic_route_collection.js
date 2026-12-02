// Copyright (c) 2026, Vivek and contributors
// For license information, please see license.txt

frappe.query_reports["Dynamic Route Collection"] = {
    "filters": [
        {
            fieldname: "from_date",
            label: "From Date",
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.get_today()
        },
        {
            fieldname: "to_date",
            label: "To Date",
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.get_today()
        },
         {
            fieldname: "customer",
            label: "Party",
            fieldtype: "Link",
            options: "Customer"
        },
        {
            fieldname: "route",
            label: "Route",
            fieldtype: "Link",
            options: "Route"
        }
    ]
};