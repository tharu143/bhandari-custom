# -*- coding: utf-8 -*-
import json
import frappe
from frappe.utils import cint, flt, now_datetime, nowdate
from bhandari_custom.api.utils import error_response, parse_payload, require_login

DOCTYPE = "Employee Checkin"


def _resolve_employee(explicit_employee=None):
    """Resolve Employee from explicit argument or logged-in user's Employee record."""
    if explicit_employee:
        return explicit_employee
    return frappe.db.get_value("Employee", {"user_id": frappe.session.user}, "name")


def _get_last_checkin(employee):
    """Fetch the most recent Employee Checkin log for an employee."""
    if not employee:
        return None
    rows = frappe.get_all(
        DOCTYPE,
        filters={"employee": employee},
        fields=[
            "name", "employee", "employee_name", "log_type", "time",
            "device_id", "custom_device_info", "latitude", "longitude",
            "custom_map_url", "custom_location_address",
        ],
        order_by="time desc",
        limit=1,
    )
    return rows[0] if rows else None


def _compute_next_log_type(last_checkin):
    """Auto-toggle IN/OUT based on the employee's last checkin log_type."""
    if not last_checkin:
        return "IN"
    return "OUT" if last_checkin.get("log_type") == "IN" else "IN"


@frappe.whitelist()
def get_checkin_status(employee=None):
    """Return employee's last checkin, auto-computed next_log_type (IN/OUT), and today's logs."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}
    if not frappe.has_permission(DOCTYPE, "read"):
        return error_response(f"Not permitted to view {DOCTYPE}.", status_code=403)

    emp = _resolve_employee(employee)
    if not emp:
        return {
            "status": "success",
            "data": {
                "employee": None,
                "employee_name": None,
                "next_log_type": "IN",
                "last_checkin": None,
                "today_logs": [],
            },
        }

    emp_name = frappe.db.get_value("Employee", emp, "employee_name")
    last = _get_last_checkin(emp)
    next_type = _compute_next_log_type(last)

    today_start = f"{nowdate()} 00:00:00"
    today_logs = frappe.get_list(
        DOCTYPE,
        filters={"employee": emp, "time": [">=", today_start]},
        fields=[
            "name", "log_type", "time", "device_id", "custom_device_info",
            "latitude", "longitude", "custom_map_url", "custom_location_address",
        ],
        order_by="time desc",
        page_length=50,
    )

    return {
        "status": "success",
        "data": {
            "employee": emp,
            "employee_name": emp_name,
            "next_log_type": next_type,
            "last_checkin": last,
            "today_logs": today_logs,
        },
    }


@frappe.whitelist()
def submit_checkin(
    employee=None,
    log_type=None,
    latitude=None,
    longitude=None,
    device_id=None,
    device_info=None,
    location_address=None,
    skip_auto_attendance=0,
):
    """Create an Employee Checkin (auto-toggling IN/OUT if log_type omitted) with GPS & device info."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}
    if not frappe.has_permission(DOCTYPE, "create"):
        return error_response(f"Not permitted to create {DOCTYPE}.", status_code=403)

    payload = parse_payload()
    emp = _resolve_employee(employee or payload.get("employee"))
    if not emp or not frappe.db.exists("Employee", emp):
        return error_response("Employee is required (no Employee linked to current user).", status_code=400)

    last = _get_last_checkin(emp)
    resolved_type = (log_type or payload.get("log_type") or "").strip().upper()
    if resolved_type not in ("IN", "OUT"):
        resolved_type = _compute_next_log_type(last)

    lat = payload.get("latitude") if latitude is None else latitude
    lng = payload.get("longitude") if longitude is None else longitude
    dev_id = device_id or payload.get("device_id") or ""
    dev_info = device_info or payload.get("device_info") or ""
    addr = location_address or payload.get("location_address") or ""

    try:
        doc = frappe.new_doc(DOCTYPE)
        doc.employee = emp
        doc.log_type = resolved_type
        doc.time = now_datetime()
        doc.device_id = dev_id
        doc.skip_auto_attendance = cint(skip_auto_attendance or payload.get("skip_auto_attendance"))

        if dev_info:
            doc.custom_device_info = dev_info if isinstance(dev_info, str) else json.dumps(dev_info)
        if addr:
            doc.custom_location_address = addr

        if lat is not None and lng is not None and str(lat) != "" and str(lng) != "":
            lat_f = flt(lat)
            lng_f = flt(lng)
            doc.latitude = lat_f
            doc.longitude = lng_f
            doc.custom_map_url = f"https://www.google.com/maps?q={lat_f},{lng_f}"
            doc.geolocation = json.dumps({
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "properties": {},
                    "geometry": {"type": "Point", "coordinates": [lng_f, lat_f]},
                }],
            })

        doc.insert()
        frappe.db.commit()
        doc.reload()
        data = doc.as_dict()
        data["next_log_type"] = "OUT" if resolved_type == "IN" else "IN"
        return {"status": "success", "data": data}
    except Exception as e:
        frappe.db.rollback()
        return error_response(str(e), status_code=400)


@frappe.whitelist()
def list_checkins(employee=None, log_type=None, from_date=None, to_date=None, limit=30, offset=0):
    """List Employee Checkin logs with GPS, map URL, and device info."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}
    if not frappe.has_permission(DOCTYPE, "read"):
        return error_response(f"Not permitted to view {DOCTYPE}.", status_code=403)

    limit = min(max(cint(limit) or 30, 1), 200)
    offset = max(cint(offset) or 0, 0)

    filters = {}
    emp = _resolve_employee(employee)
    if employee and emp:
        filters["employee"] = emp
    if log_type and str(log_type).strip().upper() in ("IN", "OUT"):
        filters["log_type"] = str(log_type).strip().upper()
    if from_date and to_date:
        filters["time"] = ["between", [f"{from_date} 00:00:00", f"{to_date} 23:59:59"]]
    elif from_date:
        filters["time"] = [">=", f"{from_date} 00:00:00"]
    elif to_date:
        filters["time"] = ["<=", f"{to_date} 23:59:59"]

    rows = frappe.get_list(
        DOCTYPE,
        filters=filters,
        fields=[
            "name", "employee", "employee_name", "log_type", "time",
            "device_id", "custom_device_info", "latitude", "longitude",
            "custom_map_url", "custom_location_address", "modified",
        ],
        order_by="time desc",
        start=offset,
        page_length=limit,
    )
    return {"status": "success", "data": rows, "limit": limit, "offset": offset}
