// Copyright (c) 2026, Vivek and contributors
// For license information, please see license.txt

frappe.query_reports["Till Date Receipt"] = {

    filters: [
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
            fieldname: "depot",
            label: "Depot",
            fieldtype: "Link",
            options: "Warehouse"
        }
    ],

    formatter: function (value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);

        if (data && data.depot === "DEPOT'S" && column.fieldname === "depot") {
            return "<b class='depot-title'>DEPOT'S</b>";
        }
        return value;
    },

    after_datatable_render: function (datatable) {

        const applyStyle = () => {
            document.querySelectorAll(".depot-title").forEach(title => {

                const row = title.closest(".dt-row");
                if (!row) return;

                const cells = row.querySelectorAll(".dt-cell");
                if (cells.length < 2) return;

                const first = cells[0];
                const second = cells[1];

                const totalWidth =
                    first.getBoundingClientRect().width +
                    second.getBoundingClientRect().width;

                // let the text come out of the first cell
                first.style.setProperty("overflow", "visible", "important");
                first.style.setProperty("position", "relative", "important");
                first.style.setProperty("z-index", "5", "important");

                const content = first.querySelector(".dt-cell__content");
                if (content) {
                    content.style.setProperty("overflow", "visible", "important");
                    content.style.setProperty("position", "static", "important");
                }

                // one big centered box over both columns
                title.style.setProperty("position", "absolute", "important");
                title.style.setProperty("left", "0", "important");
                title.style.setProperty("top", "0", "important");
                title.style.setProperty("width", totalWidth + "px", "important");
                title.style.setProperty("height", "100%", "important");
                title.style.setProperty("display", "flex", "important");
                title.style.setProperty("align-items", "center", "important");
                title.style.setProperty("justify-content", "center", "important");
                title.style.setProperty("text-align", "center", "important");
                title.style.setProperty("font-weight", "bold", "important");
                title.style.setProperty("background", "var(--card-bg, #fff)", "important");
                title.style.setProperty("z-index", "6", "important");
            });
        };

        setTimeout(applyStyle, 300);
        setTimeout(applyStyle, 1000);

        const body = document.querySelector(".query-report .dt-scrollable");
        if (body && !body.dataset.observed) {
            body.dataset.observed = "1";
            new MutationObserver(applyStyle).observe(body, { childList: true, subtree: true });
        }
    }
};