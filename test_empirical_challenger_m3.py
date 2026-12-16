"""
Empirical Verification Harness for Milestone 3 (Streams 7 & 8, Navigation & Dashboard).
Executed by Challenger Agent (teamwork_challenger_m3_2).
"""

import sys
import os
import json
import re
from datetime import date, timedelta
from decimal import Decimal

# Ensure Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client as TestClient, TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from apps.core.models import Branch
from apps.finance.models import (
    Client as FinanceClient,
    ClientInvoice,
    InvoiceLineItem,
    Supplier,
    SupplierBill,
    SupplierBillLineItem,
    Project,
    Site,
)

User = get_user_model()

class Milestone3EmpiricalVerification:
    def __init__(self):
        self.results = []
        self.client = TestClient()
        self.setup_data()

    def record(self, test_name, passed, details=""):
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {test_name}: {details}")
        self.results.append({
            'name': test_name,
            'passed': passed,
            'details': details
        })

    def setup_data(self):
        # 1. Non-staff worker user
        self.worker_user, _ = User.objects.get_or_create(
            username='challenger_nonstaff_worker',
            defaults={
                'email': 'nonstaff_challenger@nada-oil.com',
                'is_staff': False,
                'is_superuser': False,
                'role': 'ACCOUNTANT' if hasattr(User, 'Role') and hasattr(User.Role, 'ACCOUNTANT') else 'OPERATOR'
            }
        )
        self.worker_user.set_password('ChallengerPass123!')
        self.worker_user.is_staff = False
        self.worker_user.is_superuser = False
        self.worker_user.save()

        # 2. Base models for testing
        self.branch, _ = Branch.objects.get_or_create(
            code='CHALLENGER-BR-01',
            defaults={'name': 'Challenger Test Branch', 'is_active': True}
        )

        self.client_obj, _ = FinanceClient.objects.get_or_create(
            code='CHALL-CLI-01',
            defaults={
                'name': 'Challenger Petroleum Client',
                'default_currency': 'USD',
                'payment_terms_days': 30,
                'is_active': True,
                'created_by': self.worker_user
            }
        )

        self.supplier_obj, _ = Supplier.objects.get_or_create(
            code='CHALL-SUP-01',
            defaults={
                'name': 'Challenger Drill Parts Supplier',
                'supplier_type': 'MANUFACTURER',
                'payment_terms_days': 30,
                'is_active': True,
                'created_by': self.worker_user
            }
        )

        self.project_obj, _ = Project.objects.get_or_create(
            code='CHALL-PRJ-01',
            defaults={
                'name': 'Challenger Deepwater Drilling Project',
                'client': self.client_obj,
                'branch': self.branch,
                'start_date': date.today() - timedelta(days=60),
                'budget_usd': Decimal('1000000.00'),
                'status': 'ACTIVE',
                'created_by': self.worker_user
            }
        )

        self.site_obj, _ = Site.objects.get_or_create(
            code='CHALL-STE-01',
            defaults={
                'name': 'Challenger Offshore Rig 01',
                'project': self.project_obj,
                'client': self.client_obj,
                'region': 'GULF_OF_SUEZ',
                'is_offshore': True,
                'created_by': self.worker_user
            }
        )

    # --------------------------------------------------------------------------
    # STREAM 7: CLIENT INVOICES EMPIRICAL TESTS
    # --------------------------------------------------------------------------
    def test_client_invoices(self):
        print("\n=== RUNNING STREAM 7: CLIENT INVOICES EMPIRICAL TESTS ===")
        self.client.force_login(self.worker_user)

        # Ensure clean state
        ClientInvoice.objects.filter(invoice_number__startswith='INV-CHALL-').delete()

        today = timezone.now().date()
        # Create an active invoice (draft, future due date)
        inv_active = ClientInvoice.objects.create(
            invoice_number='INV-CHALL-ACTIVE-001',
            client=self.client_obj,
            project=self.project_obj,
            site=self.site_obj,
            issue_date=today - timedelta(days=5),
            due_date=today + timedelta(days=25),
            currency='USD',
            subtotal=Decimal('0.00'),
            tax_rate_percent=Decimal('14.00'),
            tax_amount=Decimal('0.00'),
            discount_amount=Decimal('50.00'),
            total_amount=Decimal('0.00'),
            status='DRAFT',
            created_by=self.worker_user
        )

        # Create an overdue invoice (past due date, not paid)
        inv_overdue, _ = ClientInvoice.objects.get_or_create(
            invoice_number='INV-CHALL-OVERDUE-002',
            defaults={
                'client': self.client_obj,
                'project': self.project_obj,
                'site': self.site_obj,
                'issue_date': today - timedelta(days=40),
                'due_date': today - timedelta(days=10),
                'currency': 'USD',
                'subtotal': Decimal('500.00'),
                'tax_rate_percent': Decimal('14.00'),
                'tax_amount': Decimal('70.00'),
                'discount_amount': Decimal('0.00'),
                'total_amount': Decimal('570.00'),
                'status': 'SUBMITTED',
                'created_by': self.worker_user
            }
        )

        # Create a paid invoice (past due date, but PAID so should show PAID not overdue)
        inv_paid, _ = ClientInvoice.objects.get_or_create(
            invoice_number='INV-CHALL-PAID-003',
            defaults={
                'client': self.client_obj,
                'project': self.project_obj,
                'site': self.site_obj,
                'issue_date': today - timedelta(days=50),
                'due_date': today - timedelta(days=20),
                'currency': 'USD',
                'subtotal': Decimal('1000.00'),
                'tax_rate_percent': Decimal('0.00'),
                'tax_amount': Decimal('0.00'),
                'discount_amount': Decimal('0.00'),
                'total_amount': Decimal('1000.00'),
                'status': 'PAID',
                'created_by': self.worker_user
            }
        )

        # 1. GET /finance/client-invoices/ with non-staff user
        resp = self.client.get('/finance/client-invoices/')
        passed = (resp.status_code == 200)
        self.record("Client Invoices: Non-Staff GET Status 200", passed, f"Status code: {resp.status_code}")

        html = resp.content.decode('utf-8')
        table_present = '<table' in html and 'INV-CHALL-ACTIVE-001' in html
        self.record("Client Invoices: Table Renders with Invoice Row", table_present, "Table tag and invoice number present")

        # Accordion presence
        accordion_present = 'toggleInvoice(' in html and 'isExpanded(' in html
        self.record("Client Invoices: Expandable Accordions Present", accordion_present, "toggleInvoice and isExpanded found")

        # Aging badges presence
        aging_badge_present = 'Overdue' in html and 'alert-circle' in html
        self.record("Client Invoices: Aging & Overdue Badges Present", aging_badge_present, "Overdue text & alert-circle icon rendered for overdue invoice")

        # 2. Modal hydration: GET /finance/client-invoices/<pk>/edit/?format=json
        resp_json = self.client.get(f'/finance/client-invoices/{inv_active.pk}/edit/?format=json')
        json_valid = False
        json_fields_ok = False
        try:
            data = json.loads(resp_json.content.decode('utf-8'))
            json_valid = (resp_json.status_code == 200 and resp_json['Content-Type'] == 'application/json')
            required_keys = ['id', 'invoice_number', 'client', 'project', 'site', 'issue_date', 'due_date',
                             'currency', 'subtotal', 'tax_rate_percent', 'tax_amount', 'discount_amount',
                             'total_amount', 'status', 'notes']
            json_fields_ok = all(k in data for k in required_keys) and data['invoice_number'] == 'INV-CHALL-ACTIVE-001'
        except Exception as e:
            data = str(e)

        self.record("Client Invoices: Modal Hydration JSON Response", json_valid and json_fields_ok,
                    f"Status {resp_json.status_code}, fields verified: {json_fields_ok}")

        # 3. Add Line Item via POST to /finance/client-invoices/<pk>/items/create/
        # Test 3a: Submitting exact modal payload as rendered by templates/finance/client_invoices.html
        # Note: Template form provides line_type, description, quantity, unit_of_measure, unit_price (NO invoice field)
        template_item_payload = {
            'line_type': 'EQUIPMENT_RENTAL',
            'description': 'Hydraulic Power Unit Rental 5 Days',
            'quantity': '5.00',
            'unit_of_measure': 'DAY',
            'unit_price': '400.00',
        }
        resp_template = self.client.post(f'/finance/client-invoices/{inv_active.pk}/items/create/', data=template_item_payload)
        inv_active.refresh_from_db()
        template_payload_succeeded = (inv_active.line_items.filter(description='Hydraulic Power Unit Rental 5 Days').exists())
        self.record(
            "Client Invoices: Template Modal Form Submission (without hidden 'invoice' field)",
            template_payload_succeeded,
            "Template modal payload succeeded" if template_payload_succeeded else "BUG CONFIRMED: Form validation failed because 'invoice' is required by InvoiceLineItemForm but omitted in modal template"
        )

        # Test 3b: Submitting with 'invoice' foreign key in POST data
        fixed_item_payload = dict(template_item_payload)
        fixed_item_payload['invoice'] = inv_active.pk
        resp_add = self.client.post(f'/finance/client-invoices/{inv_active.pk}/items/create/', data=fixed_item_payload)
        item_created = (resp_add.status_code == 302)
        inv_active.refresh_from_db()

        # Expected:
        # line item total = 5 * 400 = 2000.00
        # subtotal = 2000.00
        # tax = 2000 * 0.14 = 280.00
        # total = 2000 + 280 - 50 = 2230.00
        expected_subtotal = Decimal('2000.00')
        expected_tax = Decimal('280.00')
        expected_total = Decimal('2230.00')

        subtotal_ok = (inv_active.subtotal == expected_subtotal)
        tax_ok = (inv_active.tax_amount == expected_tax)
        total_ok = (inv_active.total_amount == expected_total)
        recalc_ok = item_created and subtotal_ok and tax_ok and total_ok

        self.record("Client Invoices: Line Item Backend Recalculation (with invoice in POST)", recalc_ok,
                    f"Subtotal: {inv_active.subtotal} (exp {expected_subtotal}), Tax: {inv_active.tax_amount} (exp {expected_tax}), Total: {inv_active.total_amount} (exp {expected_total})")

        # 4. Multi-item Recalculation: Add second line item
        item2_post_data = {
            'invoice': inv_active.pk,
            'line_type': 'SPARE_PARTS',
            'description': 'Gate Valve Seals',
            'quantity': '2.00',
            'unit_of_measure': 'EACH',
            'unit_price': '350.00',
        }
        self.client.post(f'/finance/client-invoices/{inv_active.pk}/items/create/', data=item2_post_data)
        inv_active.refresh_from_db()
        # New subtotal = 2000 + 700 = 2700.00
        # tax = 2700 * 0.14 = 378.00
        # total = 2700 + 378 - 50 = 3028.00
        exp2_subtotal = Decimal('2700.00')
        exp2_total = Decimal('3028.00')
        recalc2_ok = (inv_active.subtotal == exp2_subtotal and inv_active.total_amount == exp2_total)
        self.record("Client Invoices: Multi-item Recalculation", recalc2_ok,
                    f"Subtotal: {inv_active.subtotal} (exp {exp2_subtotal}), Total: {inv_active.total_amount} (exp {exp2_total})")

        # 4b. Line item deletion test
        item_to_delete = inv_active.line_items.filter(description='Gate Valve Seals').first()
        if item_to_delete:
            del_resp = self.client.post(f'/finance/client-invoices/items/{item_to_delete.pk}/delete/')
            inv_active.refresh_from_db()
            del_recalc_ok = (del_resp.status_code == 302 and inv_active.subtotal == expected_subtotal and inv_active.total_amount == expected_total)
            self.record("Client Invoices: Line Item Delete & Auto-Recalculation", del_recalc_ok,
                        f"Subtotal reverted to {inv_active.subtotal} (exp {expected_subtotal}), Total: {inv_active.total_amount}")

        # 5. Adversarial: Attempt to add item to PAID invoice
        resp_paid_add = self.client.post(f'/finance/client-invoices/{inv_paid.pk}/items/create/', data=fixed_item_payload)
        inv_paid.refresh_from_db()
        items_on_paid = inv_paid.line_items.count()
        paid_blocked = (resp_paid_add.status_code == 302 and items_on_paid == 0)
        self.record("Client Invoices: Add Item Blocked on Paid Invoice", paid_blocked,
                    f"Items on paid invoice: {items_on_paid} (expected 0)")

        # 6. Adversarial: Attempt to delete PAID invoice
        resp_paid_del = self.client.post(f'/finance/client-invoices/{inv_paid.pk}/delete/', data={'action': 'hard_delete'})
        inv_paid_exists = ClientInvoice.objects.filter(pk=inv_paid.pk).exists()
        del_paid_blocked = (resp_paid_del.status_code == 302 and inv_paid_exists)
        self.record("Client Invoices: Delete Blocked on Paid Invoice", del_paid_blocked,
                    f"Paid invoice still exists: {inv_paid_exists}")

    # --------------------------------------------------------------------------
    # STREAM 8: SUPPLIER PAYABLES EMPIRICAL TESTS
    # --------------------------------------------------------------------------
    def test_supplier_payables(self):
        print("\n=== RUNNING STREAM 8: SUPPLIER PAYABLES EMPIRICAL TESTS ===")
        self.client.force_login(self.worker_user)

        # Ensure clean state
        SupplierBill.objects.filter(bill_number__startswith='BILL-CHALL-').delete()

        today = timezone.now().date()
        # Create an active bill (draft, future due date)
        bill_active = SupplierBill.objects.create(
            bill_number='BILL-CHALL-ACTIVE-001',
            supplier=self.supplier_obj,
            project=self.project_obj,
            reference_po='PO-CHALL-9988',
            bill_date=today - timedelta(days=3),
            due_date=today + timedelta(days=27),
            currency='USD',
            subtotal=Decimal('0.00'),
            tax_amount=Decimal('75.00'),
            total_amount=Decimal('75.00'),
            status='DRAFT',
            created_by=self.worker_user
        )

        # Create an overdue bill (past due date, not paid)
        bill_overdue, _ = SupplierBill.objects.get_or_create(
            bill_number='BILL-CHALL-OVERDUE-002',
            defaults={
                'supplier': self.supplier_obj,
                'project': self.project_obj,
                'reference_po': 'PO-CHALL-7766',
                'bill_date': today - timedelta(days=45),
                'due_date': today - timedelta(days=15),
                'currency': 'USD',
                'subtotal': Decimal('800.00'),
                'tax_amount': Decimal('0.00'),
                'total_amount': Decimal('800.00'),
                'status': 'APPROVED',
                'created_by': self.worker_user
            }
        )

        # Create a paid bill
        bill_paid, _ = SupplierBill.objects.get_or_create(
            bill_number='BILL-CHALL-PAID-003',
            defaults={
                'supplier': self.supplier_obj,
                'project': self.project_obj,
                'reference_po': 'PO-CHALL-5544',
                'bill_date': today - timedelta(days=60),
                'due_date': today - timedelta(days=30),
                'currency': 'USD',
                'subtotal': Decimal('1500.00'),
                'tax_amount': Decimal('0.00'),
                'total_amount': Decimal('1500.00'),
                'status': 'PAID',
                'created_by': self.worker_user
            }
        )

        # 1. GET /finance/supplier-payables/ with non-staff user
        resp = self.client.get('/finance/supplier-payables/')
        passed = (resp.status_code == 200)
        self.record("Supplier Payables: Non-Staff GET Status 200", passed, f"Status code: {resp.status_code}")

        html = resp.content.decode('utf-8')
        table_present = '<table' in html and 'BILL-CHALL-ACTIVE-001' in html
        self.record("Supplier Payables: Table Renders with Bill Row", table_present, "Table tag and bill number present")

        # Accordion presence
        accordion_present = 'toggleBill(' in html and 'isExpanded(' in html
        self.record("Supplier Payables: Expandable Accordions Present", accordion_present, "toggleBill and isExpanded found")

        # Aging / Overdue badges presence
        overdue_badge_present = 'Overdue' in html and 'alert-circle' in html
        self.record("Supplier Payables: Overdue Badges Present", overdue_badge_present, "Overdue text & alert-circle icon rendered for overdue bill")

        # 2. Modal hydration: GET /finance/supplier-payables/<pk>/edit/?format=json
        resp_json = self.client.get(f'/finance/supplier-payables/{bill_active.pk}/edit/?format=json')
        json_valid = False
        json_fields_ok = False
        try:
            data = json.loads(resp_json.content.decode('utf-8'))
            json_valid = (resp_json.status_code == 200 and resp_json['Content-Type'] == 'application/json')
            required_keys = ['id', 'bill_number', 'supplier', 'project', 'reference_po', 'bill_date', 'due_date',
                             'currency', 'subtotal', 'tax_amount', 'total_amount', 'status', 'notes']
            json_fields_ok = all(k in data for k in required_keys) and data['bill_number'] == 'BILL-CHALL-ACTIVE-001'
        except Exception as e:
            data = str(e)

        self.record("Supplier Payables: Modal Hydration JSON Response", json_valid and json_fields_ok,
                    f"Status {resp_json.status_code}, fields verified: {json_fields_ok}")

        # 3. Add Expense Item via POST to /finance/supplier-payables/<pk>/items/create/
        # Test 3a: Submitting exact modal payload as rendered by templates/finance/supplier_payables.html
        # Note: Template form provides expense_category, description, quantity, unit_cost (NO bill field)
        template_item_payload = {
            'expense_category': 'EQUIPMENT_SUBLEASE',
            'description': 'Mud Pump Motor Sublease',
            'quantity': '2.00',
            'unit_cost': '1100.00',
        }
        resp_template = self.client.post(f'/finance/supplier-payables/{bill_active.pk}/items/create/', data=template_item_payload)
        bill_active.refresh_from_db()
        template_payload_succeeded = (bill_active.line_items.filter(description='Mud Pump Motor Sublease').exists())
        self.record(
            "Supplier Payables: Template Modal Form Submission (without hidden 'bill' field)",
            template_payload_succeeded,
            "Template modal payload succeeded" if template_payload_succeeded else "BUG CONFIRMED: Form validation failed because 'bill' is required by SupplierBillLineItemForm but omitted in modal template"
        )

        # Test 3b: Submitting with 'bill' foreign key in POST data
        fixed_item_payload = dict(template_item_payload)
        fixed_item_payload['bill'] = bill_active.pk
        resp_add = self.client.post(f'/finance/supplier-payables/{bill_active.pk}/items/create/', data=fixed_item_payload)
        item_created = (resp_add.status_code == 302)
        bill_active.refresh_from_db()

        # Expected:
        # line item total = 2 * 1100 = 2200.00
        # subtotal = 2200.00
        # total_amount = 2200 + 75 = 2275.00
        expected_subtotal = Decimal('2200.00')
        expected_total = Decimal('2275.00')

        subtotal_ok = (bill_active.subtotal == expected_subtotal)
        total_ok = (bill_active.total_amount == expected_total)
        recalc_ok = item_created and subtotal_ok and total_ok

        self.record("Supplier Payables: Expense Item Backend Recalculation (with bill in POST)", recalc_ok,
                    f"Subtotal: {bill_active.subtotal} (exp {expected_subtotal}), Total: {bill_active.total_amount} (exp {expected_total})")

        # 4. Multi-item Recalculation: Add second expense item
        item2_post_data = {
            'bill': bill_active.pk,
            'expense_category': 'FREIGHT_CARRIER',
            'description': 'Overland Heavy Transport',
            'quantity': '1.00',
            'unit_cost': '600.00',
        }
        self.client.post(f'/finance/supplier-payables/{bill_active.pk}/items/create/', data=item2_post_data)
        bill_active.refresh_from_db()
        # New subtotal = 2200 + 600 = 2800.00
        # total = 2800 + 75 = 2875.00
        exp2_subtotal = Decimal('2800.00')
        exp2_total = Decimal('2875.00')
        recalc2_ok = (bill_active.subtotal == exp2_subtotal and bill_active.total_amount == exp2_total)
        self.record("Supplier Payables: Multi-item Recalculation", recalc2_ok,
                    f"Subtotal: {bill_active.subtotal} (exp {exp2_subtotal}), Total: {bill_active.total_amount} (exp {exp2_total})")

        # 4b. Expense line item deletion test
        item_to_delete = bill_active.line_items.filter(description='Overland Heavy Transport').first()
        if item_to_delete:
            del_resp = self.client.post(f'/finance/supplier-payables/items/{item_to_delete.pk}/delete/')
            bill_active.refresh_from_db()
            del_recalc_ok = (del_resp.status_code == 302 and bill_active.subtotal == expected_subtotal and bill_active.total_amount == expected_total)
            self.record("Supplier Payables: Expense Line Delete & Auto-Recalculation", del_recalc_ok,
                        f"Subtotal reverted to {bill_active.subtotal} (exp {expected_subtotal}), Total: {bill_active.total_amount}")

        # 5. Adversarial: Attempt to add item to PAID bill
        resp_paid_add = self.client.post(f'/finance/supplier-payables/{bill_paid.pk}/items/create/', data=fixed_item_payload)
        bill_paid.refresh_from_db()
        items_on_paid = bill_paid.line_items.count()
        paid_blocked = (resp_paid_add.status_code == 302 and items_on_paid == 0)
        self.record("Supplier Payables: Add Item Blocked on Paid Bill", paid_blocked,
                    f"Items on paid bill: {items_on_paid} (expected 0)")

        # 6. Adversarial: Attempt to delete PAID bill
        resp_paid_del = self.client.post(f'/finance/supplier-payables/{bill_paid.pk}/delete/', data={'action': 'hard_delete'})
        bill_paid_exists = SupplierBill.objects.filter(pk=bill_paid.pk).exists()
        del_paid_blocked = (resp_paid_del.status_code == 302 and bill_paid_exists)
        self.record("Supplier Payables: Delete Blocked on Paid Bill", del_paid_blocked,
                    f"Paid bill still exists: {bill_paid_exists}")

    # --------------------------------------------------------------------------
    # SIDEBAR NAVIGATION & DASHBOARD EMPIRICAL TESTS
    # --------------------------------------------------------------------------
    def test_sidebar_and_dashboard(self):
        print("\n=== RUNNING SIDEBAR & DASHBOARD EMPIRICAL TESTS ===")
        self.client.force_login(self.worker_user)

        # 1. Request GET /finance/ and inspect response HTML: verify zero occurrences of /admin/finance/
        resp_dash = self.client.get('/finance/')
        dash_passed = (resp_dash.status_code == 200)
        dash_html = resp_dash.content.decode('utf-8')
        admin_links_in_dash = re.findall(r'/admin/finance/[^\s"\'<>]*', dash_html)
        zero_admin_links = (len(admin_links_in_dash) == 0)

        self.record("Dashboard: Non-Staff GET Status 200", dash_passed, f"Status code: {resp_dash.status_code}")
        self.record("Dashboard: Zero /admin/finance/ Occurrences in Response HTML", zero_admin_links,
                    f"Found {len(admin_links_in_dash)} admin links: {admin_links_in_dash}")

        # Check action buttons in Dashboard
        has_new_inv_btn = 'finance/client-invoices/' in dash_html
        has_new_bill_btn = 'finance/supplier-payables/' in dash_html
        has_rental_btn = 'finance/equipment-rentals/' in dash_html
        has_parts_btn = 'finance/spare-parts/' in dash_html
        action_btns_ok = has_new_inv_btn and has_new_bill_btn and has_rental_btn and has_parts_btn
        self.record("Dashboard: Action Bar Direct Frontend Routes", action_btns_ok,
                    "Invoices, Bills, Rental, Spare Parts buttons all link to frontend routes")

        # Check KPI cards and Domain Workflow cards
        has_maintenance_link = 'finance/site-maintenance/' in dash_html
        has_contracts_link = 'operations/contracts/' in dash_html
        domain_cards_ok = has_maintenance_link and has_contracts_link
        self.record("Dashboard: Domain Cards & KPI Manage Links Direct Frontend", domain_cards_ok,
                    "Maintenance and Contract links verified")

        # 2. Request GET / (or any authenticated page) and inspect sidebar HTML
        # Verify all 8 financial service streams render links for standard workers and no {% if request.user.is_staff %} hides them
        resp_root = self.client.get('/')
        root_html = resp_root.content.decode('utf-8')

        stream_routes = [
            ('/finance/', "Finance Command"),
            ('/finance/equipment-rentals/', "Equipment Rental"),
            ('/finance/manpower-supply/', "Manpower Supply"),
            ('/finance/transport-trips/', "Transport by Trip"),
            ('/finance/liquid-hauling/', "Liquid Hauling by KM"),
            ('/finance/site-maintenance/', "Site Maintenance"),
            ('/finance/spare-parts/', "Spare Parts Drop-Ship"),
            ('/finance/client-invoices/', "Client Invoices"),
            ('/finance/supplier-payables/', "Supplier Payables"),
            ('/operations/contracts/', "Contract Scope Schedules"),
        ]

        all_streams_in_sidebar = True
        missing_streams = []
        for route, name in stream_routes:
            if route not in root_html:
                all_streams_in_sidebar = False
                missing_streams.append(f"{name} ({route})")

        self.record("Sidebar: All 8 Financial Streams Render for Non-Staff Worker", all_streams_in_sidebar,
                    "All 8 streams + Finance Command + Contracts found" if all_streams_in_sidebar else f"Missing: {missing_streams}")

        # Verify that non-staff user is not seeing staff-gated admin links under Financial Management
        # Specifically verify Financial Management header is rendered
        fin_section_present = 'Financial Management' in root_html and 'ERP Finance' in root_html
        self.record("Sidebar: Financial Management Section Rendered for Non-Staff", fin_section_present,
                    "Financial Management and ERP Finance badge visible to non-staff user")

    def run_all(self):
        self.test_client_invoices()
        self.test_supplier_payables()
        self.test_sidebar_and_dashboard()

        print("\n=== SUMMARY OF EMPIRICAL VERIFICATION RESULTS ===")
        total = len(self.results)
        passed = sum(1 for r in self.results if r['passed'])
        failed = total - passed
        print(f"Total: {total} | Passed: {passed} | Failed: {failed}")

        return failed == 0

if __name__ == '__main__':
    verifier = Milestone3EmpiricalVerification()
    success = verifier.run_all()
    sys.exit(0 if success else 1)
