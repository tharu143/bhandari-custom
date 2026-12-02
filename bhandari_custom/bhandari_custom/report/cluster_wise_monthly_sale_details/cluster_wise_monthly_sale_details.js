// Copyright (c) 2026, Vivek and contributors
// For license information, please see license.txt

frappe.query_reports["Cluster Wise Monthly Sale Details"] = {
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
            fieldname: "territory",
            label: "Area",
            fieldtype: "Link",
            options: "Territory"
        }

	]
};
