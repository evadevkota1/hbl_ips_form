"""
Parses Bank_AC_Numbers.xlsx into a structured lookup:
  - COMPANIES: list of {section, bank, branch, name, account, note}
  - INSURANCE: list of {idx, insurer, account, bank, branch}

Sections that look like "1. Himalayan Bank(patan)" become bank/branch pairs.
The special "*INSURANCE" section has a two-row pattern:
    (idx, insurer_name, account, ...)
    (None, "HBL Bank \\ Thamel", ...)
where the second row names the paying bank + branch for that insurer.
"""
import re
import openpyxl

EXCEL_PATH = "bank_ac_numbers.xlsx"

SECTION_RE = re.compile(r"^\s*\*?\s*\d*\.?\s*(.+?)\s*\(([^)]+)\)\s*$")


def _split_bank_branch(header):
    """'1. Himalayan Bank(patan)' -> ('Himalayan Bank', 'patan')"""
    header = header.strip()
    m = SECTION_RE.match(header)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return header, ""


def load_bank_data(path=EXCEL_PATH):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Sheet1"]
    rows = list(ws.iter_rows(values_only=True))

    companies = []
    insurance = []

    current_section = None
    current_bank, current_branch = None, None
    in_insurance_section = False

    i = 0
    n = len(rows)
    while i < n:
        row = rows[i]
        idx, col_b, col_c, col_d = row[0], row[1], row[2], row[3]

        # Section header rows: col A is None/blank-ish AND col B is a text label
        # that is not itself a company+account row (no numeric account in col C)
        is_header = (
            isinstance(col_b, str)
            and col_b.strip() != ""
            and (col_c is None or (isinstance(col_c, str) and not any(ch.isdigit() for ch in col_c)))
            and (idx is None or isinstance(idx, str))
        )

        if is_header and ("bank" in col_b.lower() or col_b.strip().startswith("*")):
            current_section = col_b.strip()
            if "insurance" in col_b.lower() and col_b.strip().startswith("*"):
                in_insurance_section = True
                current_bank, current_branch = None, None
            else:
                in_insurance_section = False
                current_bank, current_branch = _split_bank_branch(col_b)
            i += 1
            continue

        if in_insurance_section:
            if isinstance(idx, int) and isinstance(col_b, str) and col_c:
                insurer_name = col_b.strip()
                account = str(col_c).strip()
                bank, branch = "", ""
                # look ahead: the next row usually holds "HBL Bank \ Thamel" style info
                if i + 1 < n:
                    nxt = rows[i + 1]
                    if nxt[0] is None and isinstance(nxt[1], str) and nxt[1].strip():
                        info = nxt[1].strip()
                        parts = re.split(r"[\\/]", info)
                        bank = parts[0].strip()
                        branch = parts[1].strip() if len(parts) > 1 else ""
                        i += 1  # consume the info row
                insurance.append({
                    "idx": idx,
                    "insurer": insurer_name,
                    "account": account,
                    "bank": bank,
                    "branch": branch,
                })
            i += 1
            continue

        # Regular company/account rows within a bank section
        if current_bank and isinstance(col_b, str) and col_b.strip() and col_c:
            name = col_b.strip()
            account = str(col_c).strip()
            note = col_d.strip() if isinstance(col_d, str) else ""
            companies.append({
                "section": current_section,
                "bank": current_bank,
                "branch": current_branch,
                "name": name,
                "account": account,
                "note": note,
            })

        i += 1

    return {"companies": companies, "insurance": insurance}


if __name__ == "__main__":
    import json
    data = load_bank_data()
    print(f"companies: {len(data['companies'])}  insurance: {len(data['insurance'])}")
    print(json.dumps(data["insurance"], indent=2))
    print("--- sample companies ---")
    for c in data["companies"][:15]:
        print(c)
