# -*- coding: utf-8 -*-
import base64
from urllib.parse import urlencode
import frappe
from frappe.utils import cint, get_url, now_datetime
from frappe.utils.file_manager import save_file
from bhandari_custom.api.utils import error_response, parse_payload, require_login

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

        # Update custom_verified_by & custom_narration safely on Draft, or via Comment + db update when Submitted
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
    if not require_login():
        return {"status": "error", "message": "Authentication required"}

    payload = parse_payload()
    si_name = sales_invoice or payload.get("sales_invoice")
    fname = (file_name or payload.get("file_name") or "").strip()
    fb64 = file_base64 or payload.get("file_base64") or ""

    if not si_name:
        return error_response("sales_invoice is required.", status_code=400)
    if not fname:
        return error_response("file_name is required.", status_code=400)
    if not fb64:
        return error_response("file_base64 is required.", status_code=400)

    doc, err = _validate_doc_access("Sales Invoice", si_name, perm="read")
    if err:
        return err

    try:
        content = _decode_base64_payload(fb64)
        saved = save_file(
            fname,
            content,
            "Sales Invoice",
            si_name,
            is_private=0,
        )
        doc.add_comment("Attachment", f"Receipt uploaded: {fname} ({saved.file_url})")
        frappe.db.commit()

        return {
            "status": "success",
            "data": {
                "sales_invoice": si_name,
                "file_id": saved.name,
                "file_name": saved.file_name,
                "file_url": saved.file_url,
            },
        }
    except Exception as e:
        frappe.db.rollback()
        return error_response(f"Failed to upload receipt: {e}", status_code=400)
