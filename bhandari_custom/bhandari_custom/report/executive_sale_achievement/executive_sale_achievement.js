frappe.query_reports["Executive Sale Achievement"] = {

    filters: [

        {
            fieldname: "from_date",
            label: "From Date",
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.month_start()
        },

        {
            fieldname: "to_date",
            label: "To Date",
            fieldtype: "Date",
            reqd: 1,
            default: frappe.datetime.get_today()
        },
        {
            fieldname: "executive",
            label: "Executive",
            fieldtype: "Link",
            options: "Sales Person"
        }

    ]

};