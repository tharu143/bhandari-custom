# -*- coding: utf-8 -*-
import calendar
from datetime import date
import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, now_datetime, nowdate
from bhandari_custom.api.utils import (
    DEFAULT_COMPANY,
    amend_doc,
    cancel_doc,
    delete_doc,
    error_response,
    get_doc_detail,
    list_docs,
    parse_payload,
    require_login,
    serialize_doc,
    submit_doc,
)

DOCTYPE = "Timesheet"


def _resolve_user_employee(explicit_employee=None):
    """Resolve employee from explicit argument or logged-in user's Employee link."""
    if explicit_employee:
        return explicit_employee
    return frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")


def _prepare_time_logs(raw_logs):
    """Normalize Timesheet Detail rows for creation/update."""
    if not raw_logs or not isinstance(raw_logs, list):
        frappe.throw(_("At least one time log row is required."))

    logs = []
    for idx, r in enumerate(raw_logs, 1):
        from_time = r.get("from_time") or now_datetime()
        to_time = r.get("to_time")
        hours = flt(r.get("hours"))
        if to_time and not hours:
            delta = (get_datetime(to_time) - get_datetime(from_time)).total_seconds() / 3600.0
            hours = round(max(delta, 0.0), 4)

        row = {
            "activity_type": r.get("activity_type") or "Execution",
            "from_time": from_time,
            "to_time": to_time,
            "hours": hours,
            "completed": cint(r.get("completed")) if r.get("completed") is not None else (1 if to_time else 0),
            "is_billable": cint(r.get("is_billable")),
            "description": r.get("description") or "",
        }
        for opt in ("project", "task", "billing_hours", "billing_rate"):
            if r.get(opt) is not None:
                row[opt] = r[opt]
        logs.append(row)
    return logs


@frappe.whitelist()
def list_timesheet(
    status=None,
    employee=None,
    project=None,
    from_date=None,
    to_date=None,
    search=None,
    limit=30,
    offset=0,
):
    """List Timesheets with employee, project, date range, and running timer indicators."""
    extra_filters = {}
    if employee and str(employee).strip():
        extra_filters["employee"] = str(employee).strip()
    if project and str(project).strip():
        extra_filters["parent_project"] = str(project).strip()
    if from_date and str(from_date).strip():
        extra_filters["end_date"] = [">=", str(from_date).strip()]
    if to_date and str(to_date).strip():
        extra_filters["start_date"] = ["<=", str(to_date).strip()]

    res = list_docs(
        DOCTYPE,
        status=status,
        search=search,
        limit=limit,
        offset=offset,
        extra_filters=extra_filters,
    )
    if res.get("status") == "success" and res.get("data"):
        names = [r.name for r in res["data"]]
        open_logs = frappe.get_all(
            "Timesheet Detail",
            filters={"parent": ["in", names], "to_time": ["is", "not set"]},
            pluck="parent",
        )
        running_set = set(open_logs or [])
        for row in res["data"]:
            row["has_running_timer"] = row.name in running_set
    return res


@frappe.whitelist()
def get_timesheet_calendar(year=None, month=None, employee=None):
    """Return monthly calendar aggregation of logged hours by day for mobile calendar view."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}
    if not frappe.has_permission(DOCTYPE, "read"):
        return error_response(f"Not permitted to view {DOCTYPE}.", status_code=403)

    today = date.today()
    y = cint(year) or today.year
    m = cint(month) or today.month
    last_day = calendar.monthrange(y, m)[1]
    start_str = f"{y:04d}-{m:02d}-01"
    end_str = f"{y:04d}-{m:02d}-{last_day:02d}"

    filters = {"docstatus": ["!=", 2], "start_date": ["<=", end_str], "end_date": [">=", start_str]}
    emp = _resolve_user_employee(employee)
    if employee and emp:
        filters["employee"] = emp

    timesheets = frappe.get_list(
        DOCTYPE,
        filters=filters,
        fields=["name", "employee", "employee_name", "parent_project", "start_date", "end_date", "total_hours", "status", "docstatus"],
        page_length=500,
    )
    ts_names = [t.name for t in timesheets]
    days = {}
    total_month_hours = 0.0

    if ts_names:
        logs = frappe.get_all(
            "Timesheet Detail",
            filters={"parent": ["in", ts_names]},
            fields=["parent", "from_time", "to_time", "hours", "activity_type", "project", "description"],
        )
        ts_map = {t.name: t for t in timesheets}
        for log in logs:
            if not log.from_time:
                continue
            day_key = str(log.from_time)[:10]
            if day_key < start_str or day_key > end_str:
                continue
            bucket = days.setdefault(day_key, {"date": day_key, "hours": 0.0, "entries": []})
            hrs = round(flt(log.hours), 4)
            bucket["hours"] = round(bucket["hours"] + hrs, 4)
            total_month_hours = round(total_month_hours + hrs, 4)
            parent_ts = ts_map.get(log.parent, {})
            bucket["entries"].append({
                "timesheet": log.parent,
                "activity_type": log.activity_type,
                "project": log.project or parent_ts.get("parent_project"),
                "hours": hrs,
                "description": log.description,
                "is_running": log.to_time is None,
            })

    return {
        "status": "success",
        "data": {
            "year": y,
            "month": m,
            "start_date": start_str,
            "end_date": end_str,
            "total_hours": total_month_hours,
            "days": days,
        },
    }


@frappe.whitelist()
def get_timesheet(name):
    """Get Timesheet detail with time_logs and running timer flag."""
    res = get_doc_detail(DOCTYPE, name)
    if res.get("status") == "success":
        logs = res["data"].get("time_logs") or []
        res["data"]["has_running_timer"] = any(not row.get("to_time") for row in logs)
    return res


@frappe.whitelist()
def create_timesheet(data=None):
    """Create a Draft Timesheet with time_logs."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    try:
        payload = parse_payload(data)
        if not payload:
            return error_response("Request payload is empty.", status_code=400)
        if not frappe.has_permission(DOCTYPE, "create"):
            return error_response(f"Not permitted to create {DOCTYPE}.", status_code=403)

        doc = frappe.new_doc(DOCTYPE)
        doc.company = payload.get("company") or DEFAULT_COMPANY
        emp = _resolve_user_employee(payload.get("employee"))
        if emp:
            doc.employee = emp
        for field in ("parent_project", "customer", "note", "department", "currency"):
            if payload.get(field) is not None:
                doc.set(field, payload[field])

        doc.set("time_logs", _prepare_time_logs(payload.get("time_logs")))
        doc.insert()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}
    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


@frappe.whitelist()
def update_timesheet(name, data=None):
    """Update a Draft Timesheet."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    if not name or not frappe.db.exists(DOCTYPE, name):
        return error_response(f"{DOCTYPE} '{name}' not found.", status_code=404)

    try:
        payload = parse_payload(data)
        doc = frappe.get_doc(DOCTYPE, name)
        if not frappe.has_permission(DOCTYPE, "write", doc):
            return error_response(f"Not permitted to edit {DOCTYPE} '{name}'.", status_code=403)
        if doc.docstatus != 0:
            state = "Submitted" if doc.docstatus == 1 else "Cancelled"
            return error_response(f"Only Draft documents can be edited. {DOCTYPE} '{name}' is {state}.", status_code=400)

        for field in ("employee", "parent_project", "customer", "note", "department", "currency"):
            if field in payload:
                doc.set(field, payload[field])

        if "time_logs" in payload:
            doc.set("time_logs", _prepare_time_logs(payload.get("time_logs")))

        doc.save()
        frappe.db.commit()
        doc.reload()
        return {"status": "success", "data": serialize_doc(doc)}
    except frappe.PermissionError as e:
        return error_response(str(e), status_code=403)
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


@frappe.whitelist()
def delete_timesheet(name):
    """Delete a Draft Timesheet."""
    return delete_doc(DOCTYPE, name)


@frappe.whitelist()
def submit_timesheet(name):
    """Submit a Draft Timesheet."""
    return submit_doc(DOCTYPE, name)


@frappe.whitelist()
def cancel_timesheet(name):
    """Cancel a Submitted Timesheet."""
    return cancel_doc(DOCTYPE, name)


@frappe.whitelist()
def amend_timesheet(name, data=None):
    """Amend a Cancelled Timesheet into a new Draft (-1, -2 series)."""
    return amend_doc(DOCTYPE, name, data)


@frappe.whitelist()
def get_active_timer(employee=None):
    """Return any currently open timer log (to_time is null) on a Draft Timesheet."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}
    if not frappe.has_permission(DOCTYPE, "read"):
        return error_response(f"Not permitted to view {DOCTYPE}.", status_code=403)

    ts_filters = {"docstatus": 0}
    emp = _resolve_user_employee(employee)
    if emp:
        ts_filters["employee"] = emp
    else:
        ts_filters["owner"] = frappe.session.user

    draft_ts = frappe.get_list(DOCTYPE, filters=ts_filters, pluck="name", order_by="modified desc", page_length=20)
    if not draft_ts:
        return {"status": "success", "data": None}

    open_log = frappe.get_all(
        "Timesheet Detail",
        filters={"parent": ["in", draft_ts], "to_time": ["is", "not set"]},
        fields=["name", "parent", "activity_type", "project", "from_time", "description"],
        order_by="from_time desc",
        limit=1,
    )
    return {"status": "success", "data": open_log[0] if open_log else None}


@frappe.whitelist()
def start_timer(activity_type=None, project=None, employee=None, description="", timesheet_name=None):
    """Start a work timer by opening a new Timesheet Detail row with from_time=now and to_time=None."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}
    if not frappe.has_permission(DOCTYPE, "create"):
        return error_response(f"Not permitted to create {DOCTYPE}.", status_code=403)

    payload = parse_payload()
    act_type = activity_type or payload.get("activity_type") or "Execution"
    proj = project or payload.get("project")
    emp = _resolve_user_employee(employee or payload.get("employee"))
    desc = description or payload.get("description") or ""
    ts_name = timesheet_name or payload.get("timesheet_name")

    try:
        if ts_name and frappe.db.exists(DOCTYPE, ts_name):
            doc = frappe.get_doc(DOCTYPE, ts_name)
            if doc.docstatus != 0:
                return error_response("Cannot start timer on a non-Draft Timesheet.", status_code=400)
        else:
            doc = frappe.new_doc(DOCTYPE)
            doc.company = payload.get("company") or DEFAULT_COMPANY
            if emp:
                doc.employee = emp
            if proj:
                doc.parent_project = proj

        doc.append("time_logs", {
            "activity_type": act_type,
            "project": proj,
            "from_time": now_datetime(),
            "to_time": None,
            "hours": 0.0,
            "completed": 0,
            "description": desc,
        })
        doc.save()
        frappe.db.commit()
        doc.reload()
        active_row = doc.time_logs[-1]
        data = serialize_doc(doc)
        data["active_time_log"] = active_row.as_dict()
        return {"status": "success", "data": data}
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


@frappe.whitelist()
def stop_timer(timesheet_name=None, time_log_name=None, description=None, activity_type=None, project=None):
    """Stop a running work timer, compute elapsed hours, and save activity description."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    ts_name = timesheet_name or payload.get("timesheet_name")
    log_name = time_log_name or payload.get("time_log_name")
    desc = description if description is not None else payload.get("description")
    act_type = activity_type or payload.get("activity_type")
    proj = project or payload.get("project")

    if not ts_name or not frappe.db.exists(DOCTYPE, ts_name):
        return error_response(f"{DOCTYPE} '{ts_name}' not found.", status_code=404)

    try:
        doc = frappe.get_doc(DOCTYPE, ts_name)
        if not frappe.has_permission(DOCTYPE, "write", doc):
            return error_response(f"Not permitted to edit {DOCTYPE} '{ts_name}'.", status_code=403)
        if doc.docstatus != 0:
            return error_response("Cannot stop timer on a non-Draft Timesheet.", status_code=400)

        target_row = None
        for row in reversed(doc.time_logs):
            if log_name and row.name == log_name:
                target_row = row
                break
            if not log_name and not row.to_time:
                target_row = row
                break

        if not target_row:
            return error_response("No active running timer found on this Timesheet.", status_code=400)

        end_dt = now_datetime()
        start_dt = get_datetime(target_row.from_time)
        elapsed_hours = round(max((end_dt - start_dt).total_seconds() / 3600.0, 0.01), 4)

        target_row.to_time = end_dt
        target_row.hours = elapsed_hours
        target_row.completed = 1
        if desc is not None:
            target_row.description = desc
        if act_type:
            target_row.activity_type = act_type
        if proj:
            target_row.project = proj

        doc.save()
        frappe.db.commit()
        doc.reload()
        data = serialize_doc(doc)
        data["stopped_time_log"] = next((r.as_dict() for r in doc.time_logs if r.name == target_row.name), None)
        return {"status": "success", "data": data}
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)
