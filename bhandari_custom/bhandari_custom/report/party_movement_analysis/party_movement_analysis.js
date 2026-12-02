
frappe.query_reports["Party Movement Analysis"] = {

    filters: [
        {
            fieldname: "from_date",
            label: "From Date",
            fieldtype: "Date",
            reqd: 1
        },
        {
            fieldname: "to_date",
            label: "To Date",
            fieldtype: "Date",
            reqd: 1
        },
        {
            fieldname: "customer",
            label: "Party",
            fieldtype: "Link",
            options: "Customer",
            reqd: 1
        }
    ],

    after_datatable_render: function(datatable_obj) {

        const wrapper = datatable_obj.wrapper;

        if (!wrapper) return;

        const header = wrapper.querySelector(".dt-header");

        if (!header) return;

        const oldHeader = wrapper.querySelector(
            ".party-movement-group-header"
        );

        if (oldHeader) {
            oldHeader.remove();
        }

        const groupHeader = document.createElement("div");

        groupHeader.className = "party-movement-group-header";

        groupHeader.style.display = "grid";
        groupHeader.style.gridTemplateColumns =
            "250px 130px 140px 130px 130px 140px 130px";
        groupHeader.style.width = "1050px";
        groupHeader.style.textAlign = "center";
        groupHeader.style.fontWeight = "bold";
        groupHeader.style.padding = "8px 0";
        groupHeader.style.borderBottom = "1px solid #d1d8dd";

        groupHeader.innerHTML = `
            <div></div>
            <div style="grid-column: span 3;">
                Purchases
            </div>
            <div style="grid-column: span 3;">
                Sales
            </div>
        `;

        header.parentNode.insertBefore(
            groupHeader,
            header
        );
    }

};
