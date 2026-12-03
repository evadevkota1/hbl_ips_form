import os
import re
import uuid
from datetime import datetime
import base64

from flask import (
    Flask,
    request,
    render_template,
    send_from_directory,
    redirect,
    url_for,
    flash,
)

from bank_data import load_bank_data
from parse_insurance import parse_insurance_form, parse_custom_duty_form
from matching import (
    best_insurer_match,
    best_company_match_in_block,
)



# =========================================================
# PROJECT PATHS
# =========================================================

APP_DIR = os.path.dirname(
    os.path.abspath(__file__)
)

UPLOAD_DIR = os.path.join(
    APP_DIR,
    "uploads"
)

OUTPUT_DIR = os.path.join(
    APP_DIR,
    "outputs"
)

os.makedirs(
    UPLOAD_DIR,
    exist_ok=True
)

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)


# =========================================================
# FLASK APP
# =========================================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "local-development-only"
)

# =========================================================
# BANK DATA
# =========================================================

SECRET_BANK_FILE = "/etc/secrets/bank_ac_numbers.xlsx.b64"

if os.path.exists(SECRET_BANK_FILE):
    BANK_FILE = "/tmp/bank_ac_numbers.xlsx"

    with open(SECRET_BANK_FILE, "rb") as f:
        encoded_data = f.read()

    with open(BANK_FILE, "wb") as f:
        f.write(base64.b64decode(encoded_data))

else:
    BANK_FILE = os.environ.get(
        "BANK_DATA_FILE",
        os.path.join(APP_DIR, "bank_ac_numbers.xlsx")
    )

BANK_DATA = load_bank_data(BANK_FILE)




# =========================================================
# DEFAULT SENDER CONTACTS
# =========================================================

DEFAULT_SENDER_CONTACTS = {

    "patan": {
        "address": "Patan",
        "tel": "5426551",
        "mobile": "9842108385",
        "email": "import@panchakanya.com",
    },

}


# =========================================================
# ALLOWED FILE TYPES
# =========================================================

ALLOWED_EXT = {
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
}


# =========================================================
# TODAY'S DATE
# =========================================================

def get_today_date():

    return datetime.now().strftime(
        "%d/%m/%Y"
    )


# =========================================================
# HOME PAGE
# =========================================================

@app.route(
    "/",
    methods=["GET"]
)
def index():

    return render_template(
        "index.html"
    )


# =========================================================
# UPLOAD INSURANCE FORM
# =========================================================

@app.route(
    "/upload",
    methods=["POST"]
)
def upload():

    # -----------------------------------------------------
    # Get uploaded file
    # -----------------------------------------------------

    file = request.files.get(
        "insurance_form"
    )


    # -----------------------------------------------------
    # Validate file
    # -----------------------------------------------------

    if (
        not file
        or file.filename == ""
    ):

        flash(
            "Please choose an insurance form "
            "(PDF, JPG or PNG) to upload."
        )

        return redirect(
            url_for("index")
        )


    # -----------------------------------------------------
    # Check extension
    # -----------------------------------------------------

    ext = os.path.splitext(
        file.filename
    )[1].lower()


    if ext not in ALLOWED_EXT:

        flash(
            "Unsupported file type. "
            "Please upload a PDF, JPG or PNG."
        )

        return redirect(
            url_for("index")
        )


    # -----------------------------------------------------
    # Save uploaded file
    # -----------------------------------------------------

    token = uuid.uuid4().hex[:10]

    saved_path = os.path.join(
        UPLOAD_DIR,
        token + ext
    )

    file.save(
        saved_path
    )


    # =====================================================
    # PARSE UPLOADED DOCUMENT
    # =====================================================

    document_type = request.form.get(
        "document_type",
        "insurance"
    ).strip().lower()

    try:

        # Auto-detect a Nepal Customs Declaration. This is important for files
        # such as P PLAST 90819.pdf so the user does not accidentally process
        # the customs declaration as an insurance form.
        if document_type != "custom_duty":
            from parse_insurance import _normalize_text, _extract_text
            probe_text = _normalize_text(_extract_text(saved_path))
            if (
                re.search(r"DECLARATION\s+FORM", probe_text, re.IGNORECASE)
                and re.search(r"CUSTOMS\s+OFFICE", probe_text, re.IGNORECASE)
            ):
                document_type = "custom_duty"

        if document_type == "custom_duty":
            parsed = parse_custom_duty_form(saved_path)
        else:
            parsed = parse_insurance_form(saved_path)

    except Exception as e:

        flash(
            "Unable to read the insurance form: "
            + str(e)
        )

        return redirect(
            url_for("index")
        )


    # =====================================================
    # MATCH / CUSTOM DUTY BENEFICIARY
    # =====================================================

    if document_type == "custom_duty":
        insurer_matches = []
        best_insurer = None
    else:
        insurer_matches = best_insurer_match(
            parsed.get("insurer_raw", ""),
            BANK_DATA["insurance"],
        )
        best_insurer = insurer_matches[0][1] if insurer_matches else None

    company_matches = best_company_match_in_block(
        parsed.get("insured_raw", ""),
        BANK_DATA["companies"],
    )
    best_company = company_matches[0][1] if company_matches else None

    # Sending branch is always Patan for custom duty.
    if document_type == "custom_duty":
        branch = "Patan"
    else:
        branch = (best_company["branch"] if best_company else "").strip()

    # =====================================================
    # SENDER CONTACT
    # =====================================================

    contact = (
        DEFAULT_SENDER_CONTACTS.get(
            branch.lower(),
            {
                "address": "",
                "tel": "",
                "mobile": "",
                "email": "",
            },
        )
    )


    # =====================================================
    # DATE
    # =====================================================
    #
    # IMPORTANT:
    #
    # We deliberately DO NOT use the date read from
    # the insurance PDF.
    #
    # Every generated form gets today's date.
    #
    # =====================================================

    today = get_today_date()


    # =====================================================
    # AMOUNT FIGURE
    # =====================================================

    amount_figure = parsed.get(
        "total_amount",
        ""
    )

    amount_figure = (
        str(amount_figure).strip()
        if amount_figure
        else ""
    )


    # =====================================================
    # AMOUNT IN WORDS
    # =====================================================

    amount_words = parsed.get(
        "amount_words",
        ""
    )

    amount_words = (
        str(amount_words).strip()
        if amount_words
        else ""
    )


    # =====================================================
    # BUILD PREFILL DATA
    # =====================================================

    prefill = {

        # -------------------------------------------------
        # Form information
        # -------------------------------------------------

        # Custom Duty: first Branch field at the top of the form must show Patan.
        "branch": (
            branch.title() if branch else ""
        ),

        "date": today,

        # Customs declaration date shown beside the beneficiary code.
        "customs_date": (
            parsed.get("customs_date", "")
            if document_type == "custom_duty"
            else ""
        ),

        "amount_figure": (
            amount_figure
        ),

        "amount_words": (
            amount_words
        ),


        # -------------------------------------------------
        # Beneficiary / Creditor
        # -------------------------------------------------

        "creditor_name": (
            (parsed.get("customs_office", "") or "").upper()
            if document_type == "custom_duty"
            else (
                best_insurer["insurer"].upper()
                if best_insurer
                else parsed.get("insurer_raw", "").upper()
            )
        ),

        "ben_bank_name": (
            "" if document_type == "custom_duty"
            else (best_insurer["bank"] if best_insurer else "")
        ),

        "ben_branch": (
            "" if document_type == "custom_duty"
            else (best_insurer["branch"] if best_insurer else "")
        ),

        "ben_account": (
            "" if document_type == "custom_duty"
            else (best_insurer["account"] if best_insurer else "")
        ),

        "beneficiary_code": (
            parsed.get("beneficiary_code", "")
            if document_type == "custom_duty"
            else ""
        ),

        # For Custom Office, do NOT put the customs code/date in the
        # Transaction Reference field. The code belongs only in
        # Beneficiary's Code, and the HBL form date is populated separately.
        "transaction_reference": "",


        # -------------------------------------------------
        # Sender
        # -------------------------------------------------

        "sender_name": (
            best_company["name"].upper()
            if best_company
            else parsed.get(
                "insured_raw",
                ""
            ).upper()
        ),

        "sender_account": (
            best_company["account"]
            if best_company
            else ""
        ),


        # -------------------------------------------------
        # Contact
        # -------------------------------------------------

        "address": (
            contact["address"]
        ),

        "tel": (
            contact["tel"]
        ),

        "mobile": (
            contact["mobile"]
        ),

        "email": (
            contact["email"]
        ),


        # -------------------------------------------------
        # Acceptance number
        # -------------------------------------------------

        "acceptance_no": (
            parsed.get("acceptance_no", "")
        ),

        "document_type": document_type,
    }


    # =====================================================
    # SHOW REVIEW PAGE
    # =====================================================

    return render_template(
        "review.html",
        data=prefill,
        insurer_matches=insurer_matches,
        company_matches=company_matches,
        raw_text=parsed.get(
            "raw_text",
            ""
        ),
    )


# =========================================================
# GENERATE FILLED HTML FORM
# =========================================================

@app.route(
    "/generate",
    methods=["POST"]
)
def generate():

    fields = [
        "branch",
        "date",
        "amount_figure",
        "amount_words",
        "creditor_name",
        "ben_bank_name",
        "ben_branch",
        "ben_account",
        "sender_name",
        "sender_account",
        "address",
        "tel",
        "mobile",
        "email",
        "beneficiary_code",
        "customs_date",
        "transaction_reference",
        "other_information",
    ]

    data = {}

    for key in fields:
        data[key] = request.form.get(key, "").strip()

    # Keep the existing behavior: generated form uses today's date.
    data["date"] = get_today_date()

    data["purpose"] = request.form.get(
        "purpose",
        "insurance"
    )

    if not data["amount_figure"]:
        flash(
            "Amount in Figure could not be detected. "
            "Please enter the amount before generating."
        )
        return redirect(url_for("index"))

    if not data["amount_words"]:
        flash(
            "Amount in Words could not be detected. "
            "Please enter the amount in words before generating."
        )
        return redirect(url_for("index"))

    # The supplied HBL HTML uses these names.
    form_data = {
        "branch": data["branch"],
        "date": data["date"],
        "currency": "NPR",
        "amount": data["amount_figure"],
        "amountFigure": data["amount_figure"],
        "amountWords": data["amount_words"],

        "creditorName": data["creditor_name"],
        "beneficiaryName": data["creditor_name"],
        "beneficiaryBank": data["ben_bank_name"],
        "bankName": data["ben_bank_name"],
        # Beneficiary Branch must remain blank for Custom Duty.
        "beneficiaryBranch": "",
        "beneficiaryAccount": data["ben_account"],
        "beneficiaryAccountNumber": data["ben_account"],
        "beneficiaryCode": data["beneficiary_code"],
        "customsDate": data.get("customs_date", ""),

        "senderName": data["sender_name"],
        "senderAccount": data["sender_account"],
        "senderAccountNumber": data["sender_account"],
        "address": data["address"],
        "tel": data["tel"],
        "mobile": data["mobile"],
        "email": data["email"],

        # Custom Duty: Transaction Reference must remain blank.
        "transactionReference": "",
        "otherInformation": data["other_information"],

        # Custom Office is represented by the HBL form's "Others" purpose.
        # Do not use a separate/custom-duty purpose code on the rendered form.
        "purpose": (
            "INSU" if data["purpose"] == "insurance"
            else ("Others" if data["purpose"] == "custom_duty" else data["purpose"])
        ),
        "insurance": data["purpose"] == "insurance",
        "otherPurpose": data["purpose"] == "custom_duty",
        "otherPurposeText": "CUSTOM DUTY" if data["purpose"] == "custom_duty" else "",
    }

    token = uuid.uuid4().hex[:10]
    out_name = f"NCHL-IPS-Filled-{token}.html"
    out_path = os.path.join(OUTPUT_DIR, out_name)

    try:
        # Embed the HBL logo directly into the generated HTML so the logo
        # works even when the generated file is opened/downloaded by itself.
        import base64
        logo_data = ""
        for logo_name in ("logo.jpeg", "logo.jpg", "logo.png"):
            logo_path = os.path.join(APP_DIR, "static", logo_name)
            if os.path.exists(logo_path):
                mime = "image/jpeg" if logo_name.lower().endswith((".jpg", ".jpeg")) else "image/png"
                with open(logo_path, "rb") as lf:
                    encoded = base64.b64encode(lf.read()).decode("ascii")
                logo_data = f"data:{mime};base64,{encoded}"
                break

        rendered = render_template(
            "hbl_form.html",
            form_data=form_data,
            logo_data=logo_data,
        )

        with open(
            out_path,
            "w",
            encoding="utf-8"
        ) as f:
            f.write(rendered)

    except Exception as e:
        flash(
            "Unable to generate HTML form: "
            + str(e)
        )
        return redirect(url_for("index"))

    return render_template(
        "done.html",
        filename=out_name,
        data=data,
    )


# =========================================================
# DOWNLOAD GENERATED HTML
# =========================================================

@app.route(
    "/download/<path:filename>"
)
def download(filename):

    return send_from_directory(
        OUTPUT_DIR,
        filename,
        as_attachment=True,
    )


# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":

    port = int(
        os.environ.get(
            "PORT",
            5000
        )
    )

    app.run(
    host="0.0.0.0",
    port=port,
    debug=False
    )