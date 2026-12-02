frappe.query_reports["Executive Product Wise"] = {
    filters: [
        {
            fieldname: "from_date",
            label: __("From Date"),
            fieldtype: "Date",
            default: frappe.datetime.add_months(frappe.datetime.get_today(), -1),
            reqd: 1,
        },
        {
            fieldname: "to_date",
            label: __("To Date"),
            fieldtype: "Date",
            default: frappe.datetime.get_today(),
            reqd: 1,
        },
        {
            fieldname: "executive",
            label: __("Executive"),
            fieldtype: "Link",
            options: "Sales Person",
        },
    ],

    after_datatable_render: function (datatable) {
        setTimeout(() => build_group_header(datatable), 100);
    },
};

function build_group_header(datatable) {
    const $wrapper = $(datatable.wrapper);
    const $headRow = $wrapper.find(".dt-row-header").first();
    if (!$headRow.length) return;

    // Remove old group row (on re-render)
    $wrapper.find(".group-header-row").remove();

    const columns = datatable.getColumns();
    const $cells = $headRow.find(".dt-cell--header");

    const get_col = ($cell) => {
        const colIndex = parseInt($cell.attr("data-col-index"));
        return columns.find((c) => c.colIndex === colIndex) || {};
    };

    // Label "<Item Group> - <Sub heading>" -> split into two parts
    const split_label = (label) => {
        label = (label || "").trim();
        const pos = label.lastIndexOf(" - ");
        if (pos === -1) return { group: label, sub: "" };
        return { group: label.substring(0, pos), sub: label.substring(pos + 3) };
    };

    const $groupRow = $('<div class="group-header-row"></div>').css({
        display: "flex",
        width: $headRow.outerWidth() + "px",
        background: "var(--control-bg, #f3f3f3)",
        borderBottom: "1px solid var(--border-color, #d1d8dd)",
    });

    const add_cell = (width, text) => {
        $("<div></div>")
            .css({
                width: width + "px",
                flex: "0 0 auto",
                height: "32px",
                lineHeight: "32px",
                textAlign: "center",
                fontWeight: "bold",
                overflow: "hidden",
                whiteSpace: "nowrap",
                textOverflow: "ellipsis",
                boxSizing: "border-box",
                padding: "0 6px",
            })
            .attr("title", text)
            .text(text)
            .appendTo($groupRow);
    };

    // Top row: Executive + item group names (each covers ALL its sub-columns)
    let i = 0;
    while (i < $cells.length) {
        const $cell = $($cells[i]);
        const col = get_col($cell);

        if (col.id === "executive") {
            add_cell($cell.outerWidth(), "Executive");
            i++;
            continue;
        }

        const group = split_label(col.name).group;
        let total = $cell.outerWidth();
        let j = i + 1;

        // keep adding the next columns while they belong to the same item group
        while (j < $cells.length) {
            const next_col = get_col($($cells[j]));
            if (split_label(next_col.name).group !== group) break;
            total += $($cells[j]).outerWidth();
            j++;
        }

        add_cell(total, group);
        i = j;
    }

    // Second row: Executive cell empty, others show their sub-heading
    $cells.each(function () {
        const col = get_col($(this));
        const $content = $(this).find(".dt-cell__content");

        if (col.id === "executive") {
            $content.text("");
        } else {
            $content.text(split_label(col.name).sub);
        }
    });

    $headRow.before($groupRow);
}