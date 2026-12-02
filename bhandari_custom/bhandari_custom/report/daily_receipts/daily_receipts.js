frappe.query_reports["Daily Receipts"] = {
    "filters": [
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
            fieldname: "warehouse",
            label: "Depot",
            fieldtype: "Link",
            options: "Warehouse"
        }
    ],

    "formatter": function (value, row, column, data, default_formatter) {

        if (data && data.is_heading) {

            let text = "";

            if (column.fieldname === "customer") {
                text = frappe.utils.escape_html(data.customer || "");
            }

            return `<div style="
                        background: #e9ecef;
                        font-weight: bold;
                        text-align: center;
                        width: 100%;
                        min-height: 24px;
                        margin: -4px 0;
                        padding: 4px 0;">${text}</div>`;
        }

        value = default_formatter(value, row, column, data);

        if (data && data.is_total) {
            value = `<b>${value}</b>`;
        }

        return value;
    }
};