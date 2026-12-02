// Copyright (c) 2026, Vivek and contributors
// For license information, please see license.txt

frappe.query_reports["Party Wise Quanity Wise Sales"] = {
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
			options:"Customer"
        },
        {
		    fieldname: "warehouse",
            label: "Depot",
            fieldtype: "Link",
			options:"Warehouse"
        }

	]
};
