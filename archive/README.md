# Archived Domain Modules

These domain modules were created prior to finalizing the business scope for Nada ERP:
- `real_estate`: Projects, Buildings, Units, Bookings, Installments
- `contracting`: Contractors, Work Items (BOQ), Contractor Extracts
- `treasury`: Cash Safes, Bank Accounts, Payment Vouchers, Cheques
- `procurement`: Suppliers, Purchase Invoices

## Restoration Instructions
If the business scope confirms any or all of these modules:
1. Copy the desired module directory back to `apps/<module_name>/`.
2. Add `'apps.<module_name>.apps.<ConfigName>'` to `LOCAL_APPS` in `config/settings/base.py`.
3. Add any desired navigation links to `templates/base.html`.
4. Run `.venv/bin/python manage.py check` and `.venv/bin/python manage.py migrate`.
