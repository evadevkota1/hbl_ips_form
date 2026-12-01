# HBL NCHL-IPS Auto-Filler — Insurance + Custom Office

This local Flask app supports both HBL insurance forms and Nepal Customs Declaration / Custom Office payments.

## Custom Office behavior
- Extracts the customs office name from the uploaded declaration and puts it in **Creditor Name**.
- For the supplied declaration, the extracted creditor is **BHAIRAHAWA CUSTOMS OFFICE**.
- Extracts the customs reference code and puts it in **Beneficiary's Code**. For the supplied declaration this is **M 90819**.
- The Beneficiary's Code is displayed as the complete value in the code field (not only the first character).
- Keeps beneficiary bank, branch, and account blank.
- Uses **Total declaration** for the payment amount.
- Uses the declaration date in the transaction reference.
- Uses today's computer date for the HBL form date.
- Uses Patan as the sending branch/address.
- Selects **Others** and writes **CUSTOM OFFICE**; Insurance is not selected.
