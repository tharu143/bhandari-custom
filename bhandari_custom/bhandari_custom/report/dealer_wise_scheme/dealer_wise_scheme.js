frappe.query_reports["Dealer Wise Scheme"] = {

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
            fieldname: "customer",
            label: "Party",
            fieldtype: "Link",
            options: "Customer",
            reqd: 0
        }

    ],

    onload: function(report) {

        report.page.add_inner_button(
            "Show Selected Period",
            function() {

                let from_date = report.get_filter_value("from_date");
                let to_date = report.get_filter_value("to_date");

                frappe.msgprint(
                    "From Date: " + from_date +
                    "<br>To Date: " + to_date
                );

            }
        );

    }

};