# -*- coding: utf-8 -*-
import base64
import mimetypes
import os
from urllib.parse import urlencode
import frappe
from frappe.utils import cint, flt, get_url, now_datetime
from frappe.utils.file_manager import save_file
from bhandari_custom.api.utils import amend_doc, error_response, parse_payload, require_login

ALLOWED_DOC_TYPES = {
    "Sales Order",
    "Quotation",
    "Sales Invoice",
    "Delivery Note",
    "Material Request",
    "Purchase Order",
    "Payment Entry",
    "Journal Entry",
    "Timesheet",
}

DEFAULT_PRINT_FORMATS = {
    "Sales Order": "Sales Order Classic",
    "Quotation": "Quotation Classic",
    "Sales Invoice": "Tax Invoice",
    "Delivery Note": "Delivery Note Classic",
    "Material Request": "Standard",
    "Purchase Order": "Standard",
    "Payment Entry": "Standard",
    "Journal Entry": "Standard",
    "Timesheet": "Standard",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}


def _decode_base64_payload(raw_b64):
    """Strip data URI prefix if present and decode base64 content."""
    if not raw_b64:
        return None
    text = str(raw_b64).strip()
    if "," in text and text.startswith("data:"):
        text = text.split(",", 1)[1]
    return base64.b64decode(text)


def _validate_doc_access(doctype, name, perm="read"):
    """Ensure document type is supported, document exists, and user has permission."""
    if doctype not in ALLOWED_DOC_TYPES:
        return None, error_response(f"Unsupported doctype '{doctype}'.", status_code=400)
    if not name or not frappe.db.exists(doctype, name):
        return None, error_response(f"{doctype} '{name}' not found.", status_code=404)
    doc = frappe.get_doc(doctype, name)
    if not frappe.has_permission(doctype, perm, doc):
        return None, error_response(f"Not permitted to {perm} {doctype} '{name}'.", status_code=403)
    return doc, None


def _serialize_file_record(f):
    """Normalize File row with preview/download flags and URLs for Flutter UI."""
    fname = f.get("file_name") or ""
    furl = f.get("file_url") or ""
    content_type = mimetypes.guess_type(fname or furl)[0] or "application/octet-stream"
    lower_name = (fname or furl).lower()
    is_image = content_type.startswith("image/") or any(lower_name.endswith(ext) for ext in IMAGE_EXTENSIONS)
    is_pdf = content_type == "application/pdf" or lower_name.endswith(".pdf")
    qs = urlencode({"file_id": f.get("name")})

    return {
        "file_id": f.get("name"),
        "name": f.get("name"),
        "file_name": fname,
        "file_url": furl,
        "full_url": get_url(furl) if furl else None,
        "download_url": get_url(f"/api/method/bhandari_custom.api.actions.download_attachment?{qs}"),
        "file_size": cint(f.get("file_size")),
        "is_private": bool(cint(f.get("is_private"))),
        "is_image": is_image,
        "is_pdf": is_pdf,
        "content_type": content_type,
        "creation": f.get("creation"),
        "owner": f.get("owner"),
    }


def fetch_doc_attachments(doctype, name):
    """Fetch serialized File attachments for any document."""
    rows = frappe.get_all(
        "File",
        filters={"attached_to_doctype": doctype, "attached_to_name": name},
        fields=["name", "file_name", "file_url", "file_size", "is_private", "creation", "owner"],
        order_by="creation desc",
    )
    return [_serialize_file_record(r) for r in rows]


def _fetch_connection_items(target_doctype, names):
    """Fetch permission-checked summary records for connected documents."""
    if not names or not frappe.has_permission(target_doctype, "read"):
        return []

    unique_names = list(dict.fromkeys([n for n in names if n]))
    if not unique_names:
        return []

    meta = frappe.get_meta(target_doctype)
    fields = ["name", "docstatus"]
    if meta.has_field("status"):
        fields.append("status")
    for date_col in ("transaction_date", "posting_date", "start_date"):
        if meta.has_field(date_col):
            fields.append(date_col)
            break
    for amt_col in ("grand_total", "paid_amount", "total_debit", "total_hours"):
        if meta.has_field(amt_col):
            fields.append(amt_col)
            break
    for sub_col in ("customer_name", "supplier_name", "party_name", "party", "employee_name", "title", "material_request_type", "voucher_type"):
        if meta.has_field(sub_col):
            fields.append(sub_col)
            break

    rows = frappe.get_list(
        target_doctype,
        filters={"name": ["in", unique_names]},
        fields=fields,
        order_by="modified desc",
        page_length=100,
    )

    items = []
    for r in rows:
        date_val = r.get("transaction_date") or r.get("posting_date") or r.get("start_date")
        amt_val = (
            r.get("grand_total")
            if r.get("grand_total") is not None
            else r.get("paid_amount")
            if r.get("paid_amount") is not None
            else r.get("total_debit")
            if r.get("total_debit") is not None
            else r.get("total_hours")
        )
        sub_val = (
            r.get("customer_name")
            or r.get("supplier_name")
            or r.get("party_name")
            or r.get("party")
            or r.get("employee_name")
            or r.get("material_request_type")
            or r.get("voucher_type")
            or r.get("title")
        )
        status_val = r.get("status")
        if not status_val:
            status_val = "Draft" if r.docstatus == 0 else ("Submitted" if r.docstatus == 1 else "Cancelled")

        items.append({
            "doctype": target_doctype,
            "name": r.name,
            "docstatus": r.docstatus,
            "status": status_val,
            "date": date_val,
            "amount": flt(amt_val) if amt_val is not None else None,
            "subtitle": sub_val,
        })
    return items


def fetch_doc_connections(doc):
    """Build ERPNext-style Connections groups for any supported mobile DocType."""
    dt = doc.doctype
    name = doc.name
    links_by_dt = {}

    def add_links(target_dt, found_names):
        if found_names:
            links_by_dt.setdefault(target_dt, []).extend(found_names)

    if dt == "Quotation":
        add_links(
            "Sales Order",
            frappe.get_all("Sales Order Item", filters={"prevdoc_docname": name}, distinct=True, pluck="parent"),
        )

    elif dt == "Sales Order":
        add_links("Quotation", [row.get("prevdoc_docname") for row in (doc.get("items") or []) if row.get("prevdoc_docname")])
        add_links(
            "Delivery Note",
            frappe.get_all("Delivery Note Item", filters={"against_sales_order": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Sales Invoice",
            frappe.get_all("Sales Invoice Item", filters={"sales_order": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Material Request",
            frappe.get_all("Material Request Item", filters={"sales_order": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Purchase Order",
            frappe.get_all("Purchase Order Item", filters={"sales_order": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Payment Entry",
            frappe.get_all("Payment Entry Reference", filters={"reference_doctype": dt, "reference_name": name}, distinct=True, pluck="parent"),
        )

    elif dt == "Delivery Note":
        add_links("Sales Order", [row.get("against_sales_order") for row in (doc.get("items") or []) if row.get("against_sales_order")])
        si_names = frappe.get_all("Sales Invoice Item", filters={"delivery_note": name}, distinct=True, pluck="parent")
        if doc.get("custom_bill_no"):
            si_names.append(doc.get("custom_bill_no"))
        add_links("Sales Invoice", si_names)

    elif dt == "Sales Invoice":
        add_links("Sales Order", [row.get("sales_order") for row in (doc.get("items") or []) if row.get("sales_order")])
        add_links("Delivery Note", [row.get("delivery_note") for row in (doc.get("items") or []) if row.get("delivery_note")])
        add_links(
            "Payment Entry",
            frappe.get_all("Payment Entry Reference", filters={"reference_doctype": dt, "reference_name": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Journal Entry",
            frappe.get_all("Journal Entry Account", filters={"reference_type": dt, "reference_name": name}, distinct=True, pluck="parent"),
        )
        ts_names = frappe.get_all("Timesheet", filters={"sales_invoice": name}, pluck="name")
        ts_detail_parents = frappe.get_all("Timesheet Detail", filters={"sales_invoice": name}, distinct=True, pluck="parent")
        add_links("Timesheet", ts_names + ts_detail_parents)

    elif dt == "Material Request":
        add_links("Sales Order", [row.get("sales_order") for row in (doc.get("items") or []) if row.get("sales_order")])
        add_links(
            "Purchase Order",
            frappe.get_all("Purchase Order Item", filters={"material_request": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Stock Entry",
            frappe.get_all("Stock Entry Detail", filters={"material_request": name}, distinct=True, pluck="parent"),
        )

    elif dt == "Purchase Order":
        add_links("Material Request", [row.get("material_request") for row in (doc.get("items") or []) if row.get("material_request")])
        add_links("Sales Order", [row.get("sales_order") for row in (doc.get("items") or []) if row.get("sales_order")])
        add_links(
            "Purchase Receipt",
            frappe.get_all("Purchase Receipt Item", filters={"purchase_order": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Purchase Invoice",
            frappe.get_all("Purchase Invoice Item", filters={"purchase_order": name}, distinct=True, pluck="parent"),
        )
        add_links(
            "Payment Entry",
            frappe.get_all("Payment Entry Reference", filters={"reference_doctype": dt, "reference_name": name}, distinct=True, pluck="parent"),
        )

    elif dt == "Payment Entry":
        for ref in doc.get("references") or []:
            if ref.get("reference_doctype") and ref.get("reference_name"):
                add_links(ref.reference_doctype, [ref.reference_name])

    elif dt == "Journal Entry":
        for acc in doc.get("accounts") or []:
            if acc.get("reference_type") and acc.get("reference_name"):
                add_links(acc.reference_type, [acc.reference_name])

    elif dt == "Timesheet":
        if doc.get("sales_invoice"):
            add_links("Sales Invoice", [doc.get("sales_invoice")])
        for log in doc.get("time_logs") or []:
            if log.get("sales_invoice"):
                add_links("Sales Invoice", [log.get("sales_invoice")])

    groups = []
    total_count = 0
    for target_dt, raw_names in links_by_dt.items():
        items = _fetch_connection_items(target_dt, raw_names)
        if items:
            total_count += len(items)
            groups.append({
                "doctype": target_dt,
                "label": f"{target_dt}s" if not target_dt.endswith("s") else target_dt,
                "count": len(items),
                "items": items,
            })

    return {"groups": groups, "total_count": total_count}


@frappe.whitelist()
def amend_document(doctype=None, name=None, data=None):
    """Universal Amend endpoint for any cancelled submittable DocType (-1, -2 series)."""
    payload = parse_payload() if data is None else {}
    dt = doctype or payload.get("doctype")
    dn = name or payload.get("name")
    if dt not in ALLOWED_DOC_TYPES:
        return error_response(f"Unsupported doctype '{dt}'.", status_code=400)
    return amend_doc(dt, dn, data=data)


@frappe.whitelist()
def get_connections(doctype, name):
    """Return ERPNext-style Connections (linked documents) for any document."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    doc, err = _validate_doc_access(doctype, name, perm="read")
    if err:
        return err

    return {"status": "success", "data": fetch_doc_connections(doc)}


@frappe.whitelist()
def get_attachments(doctype, name):
    """List all attached files for a document with preview and download URLs."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    doc, err = _validate_doc_access(doctype, name, perm="read")
    if err:
        return err

    return {"status": "success", "data": fetch_doc_attachments(doc.doctype, doc.name)}


@frappe.whitelist()
def upload_attachment(doctype=None, name=None, file_name=None, file_base64=None, is_private=0):
    """Upload and attach a file (image, PDF, document) to any supported DocType."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    dt = doctype or payload.get("doctype")
    dn = name or payload.get("name")
    fname = (file_name or payload.get("file_name") or "").strip()
    fb64 = file_base64 or payload.get("file_base64") or ""
    private_flag = cint(is_private or payload.get("is_private"))

    if not dt or not dn or not fname or not fb64:
        return error_response("doctype, name, file_name, and file_base64 are required.", status_code=400)

    doc, err = _validate_doc_access(dt, dn, perm="read")
    if err:
        return err

    try:
        content = _decode_base64_payload(fb64)
        saved = save_file(fname, content, dt, dn, is_private=private_flag)
        doc.add_comment("Attachment", f"File attached: {saved.file_name} ({saved.file_url})")
        frappe.db.commit()

        file_row = frappe.db.get_value(
            "File",
            saved.name,
            ["name", "file_name", "file_url", "file_size", "is_private", "creation", "owner"],
            as_dict=True,
        ) or {
            "name": saved.name,
            "file_name": saved.file_name,
            "file_url": saved.file_url,
            "file_size": saved.file_size,
            "is_private": saved.is_private,
            "creation": saved.creation,
            "owner": saved.owner,
        }
        return {"status": "success", "data": _serialize_file_record(file_row)}
    except Exception as e:
        frappe.db.rollback()
        return error_response(f"Failed to upload attachment: {e}", status_code=400)


@frappe.whitelist()
def download_attachment(file_id=None, file_url=None, as_base64=0):
    """Download or preview an attached file as binary stream or base64 JSON."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    fid = file_id
    if not fid and file_url:
        fid = frappe.db.get_value("File", {"file_url": file_url}, "name")

    if not fid or not frappe.db.exists("File", fid):
        return error_response("Attachment file not found.", status_code=404)

    file_doc = frappe.get_doc("File", fid)
    if file_doc.attached_to_doctype and file_doc.attached_to_name:
        if not frappe.has_permission(file_doc.attached_to_doctype, "read", file_doc.attached_to_name):
            return error_response("Not permitted to access this attachment.", status_code=403)

    try:
        full_path = file_doc.get_full_path()
        if full_path and os.path.isfile(full_path):
            with open(full_path, "rb") as fp:
                content = fp.read()
        else:
            content = file_doc.get_content()
            if isinstance(content, str):
                content = content.encode("utf-8")
    except Exception as e:
        return error_response(f"Unable to read file content: {e}", status_code=404)

    content_type = mimetypes.guess_type(file_doc.file_name or file_doc.file_url or "")[0] or "application/octet-stream"
    if cint(as_base64):
        return {
            "status": "success",
            "data": {
                "file_id": file_doc.name,
                "file_name": file_doc.file_name,
                "content_type": content_type,
                "file_size": len(content),
                "base64": base64.b64encode(content).decode("utf-8"),
            },
        }

    frappe.local.response.filename = file_doc.file_name or f"{file_doc.name}"
    frappe.local.response.filecontent = content
    frappe.local.response.type = "download"


@frappe.whitelist()
def delete_attachment(file_id=None):
    """Delete an attachment if user has write permission on the parent document."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    fid = file_id or payload.get("file_id") or payload.get("name")
    if not fid or not frappe.db.exists("File", fid):
        return error_response("Attachment file not found.", status_code=404)

    file_doc = frappe.get_doc("File", fid)
    if file_doc.attached_to_doctype and file_doc.attached_to_name:
        if not frappe.has_permission(file_doc.attached_to_doctype, "write", file_doc.attached_to_name):
            return error_response("Not permitted to delete attachments from this document.", status_code=403)

    try:
        frappe.delete_doc("File", fid)
        frappe.db.commit()
        return {"status": "success", "message": "Attachment deleted successfully."}
    except Exception as e:
        frappe.db.rollback()
        return error_response(f"Failed to delete attachment: {e}", status_code=400)


@frappe.whitelist()
def get_pdf_url(doctype, name, print_format=None, no_letterhead=0):
    """Return ERPNext PDF download URL, custom PDF endpoint URL, and HTML printview URL."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    doc, err = _validate_doc_access(doctype, name, perm="print")
    if err:
        return err

    fmt = print_format or DEFAULT_PRINT_FORMATS.get(doctype, "Standard")
    if fmt != "Standard" and not frappe.db.exists("Print Format", fmt):
        fmt = "Standard"

    no_lh = cint(no_letterhead)
    frappe_pdf_qs = urlencode({
        "doctype": doctype,
        "name": name,
        "format": fmt,
        "no_letterhead": no_lh,
    })
    custom_pdf_qs = urlencode({
        "doctype": doctype,
        "name": name,
        "print_format": fmt,
        "no_letterhead": no_lh,
    })
    printview_qs = urlencode({
        "doctype": doctype,
        "name": name,
        "format": fmt,
        "no_letterhead": no_lh,
    })

    available_formats = frappe.get_all(
        "Print Format",
        filters={"doc_type": doctype, "disabled": 0},
        pluck="name",
        order_by="name asc",
    )

    return {
        "status": "success",
        "data": {
            "doctype": doctype,
            "name": name,
            "print_format": fmt,
            "pdf_url": get_url(f"/api/method/frappe.utils.print_format.download_pdf?{frappe_pdf_qs}"),
            "custom_pdf_url": get_url(f"/api/method/bhandari_custom.api.actions.download_pdf?{custom_pdf_qs}"),
            "printview_url": get_url(f"/printview?{printview_qs}"),
            "available_formats": ["Standard"] + available_formats,
        },
    }


@frappe.whitelist()
def download_pdf(doctype, name, print_format=None, no_letterhead=0, as_base64=0):
    """Stream printable ERPNext PDF bytes (or base64 JSON when as_base64=1)."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    doc, err = _validate_doc_access(doctype, name, perm="print")
    if err:
        return err

    fmt = print_format or DEFAULT_PRINT_FORMATS.get(doctype, "Standard")
    if fmt != "Standard" and not frappe.db.exists("Print Format", fmt):
        fmt = "Standard"

    no_lh = cint(no_letterhead)

    try:
        pdf_bytes = frappe.get_print(
            doctype,
            name,
            print_format=fmt,
            doc=doc,
            as_pdf=True,
            no_letterhead=no_lh,
        )
    except OSError as e:
        return error_response(
            f"PDF engine error: {e}. Use printview_url from get_pdf_url or install wkhtmltopdf on the server.",
            status_code=503,
        )
    except Exception as e:
        return error_response(f"Failed to generate PDF: {e}", status_code=500)

    filename = f"{name}.pdf".replace(" ", "_")
    if cint(as_base64):
        return {
            "status": "success",
            "data": {
                "filename": filename,
                "content_type": "application/pdf",
                "base64": base64.b64encode(pdf_bytes).decode("utf-8"),
            },
        }

    frappe.local.response.filename = filename
    frappe.local.response.filecontent = pdf_bytes
    frappe.local.response.type = "pdf"


@frappe.whitelist()
def submit_delivery_pod(
    delivery_note=None,
    receiver_name=None,
    receiver_phone="",
    remarks="",
    signature_base64="",
    photo_base64="",
):
    """Save Delivery Note Proof of Delivery receiver info, signature, and photo attachments."""
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    dn_name = delivery_note or payload.get("delivery_note")
    recv_name = (receiver_name or payload.get("receiver_name") or "").strip()
    recv_phone = (receiver_phone or payload.get("receiver_phone") or "").strip()
    pod_remarks = (remarks or payload.get("remarks") or "").strip()
    sig_b64 = signature_base64 or payload.get("signature_base64") or ""
    img_b64 = photo_base64 or payload.get("photo_base64") or ""

    if not dn_name:
        return error_response("delivery_note is required.", status_code=400)
    if not recv_name:
        return error_response("receiver_name is required.", status_code=400)

    doc, err = _validate_doc_access("Delivery Note", dn_name, perm="read")
    if err:
        return err

    attached_files = []
    timestamp_tag = now_datetime().strftime("%Y%m%d_%H%M%S")

    try:
        if sig_b64:
            sig_bytes = _decode_base64_payload(sig_b64)
            sig_file = save_file(
                f"POD_Signature_{dn_name}_{timestamp_tag}.png",
                sig_bytes,
                "Delivery Note",
                dn_name,
                is_private=0,
            )
            attached_files.append({"type": "signature", "name": sig_file.name, "file_url": sig_file.file_url})

        if img_b64:
            img_bytes = _decode_base64_payload(img_b64)
            img_file = save_file(
                f"POD_Photo_{dn_name}_{timestamp_tag}.jpg",
                img_bytes,
                "Delivery Note",
                dn_name,
                is_private=0,
            )
            attached_files.append({"type": "photo", "name": img_file.name, "file_url": img_file.file_url})

        pod_summary_parts = [f"POD Received By: {recv_name}"]
        if recv_phone:
            pod_summary_parts.append(f"Phone: {recv_phone}")
        if pod_remarks:
            pod_summary_parts.append(f"Remarks: {pod_remarks}")
        pod_summary = " | ".join(pod_summary_parts)

        if doc.docstatus == 0 and frappe.has_permission("Delivery Note", "write", doc):
            if not doc.custom_verified_by:
                doc.custom_verified_by = recv_name
            existing_narration = (doc.custom_narration or "").strip()
            doc.custom_narration = f"{existing_narration}\n{pod_summary}".strip() if existing_narration else pod_summary
            doc.save()

        doc.add_comment("Info", pod_summary)
        frappe.db.commit()

        return {
            "status": "success",
            "data": {
                "delivery_note": dn_name,
                "pod_verified": True,
                "receiver_name": recv_name,
                "receiver_phone": recv_phone,
                "remarks": pod_remarks,
                "attachments": attached_files,
                "recorded_at": str(now_datetime()),
            },
        }
    except Exception as e:
        frappe.db.rollback()
        return error_response(f"Failed to submit POD: {e}", status_code=400)


@frappe.whitelist()
def upload_invoice_receipt(sales_invoice=None, file_name=None, file_base64=None):
    """Attach a payment receipt file (image/PDF) to a Sales Invoice."""
    payload = parse_payload()
    si_name = sales_invoice or payload.get("sales_invoice")
    fname = file_name or payload.get("file_name")
    fb64 = file_base64 or payload.get("file_base64")
    res = upload_attachment(doctype="Sales Invoice", name=si_name, file_name=fname, file_base64=fb64)
    if res.get("status") == "success":
        res["data"]["sales_invoice"] = si_name
    return res
