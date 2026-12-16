"""
Milestone 3 Iteration 2 Challenge 1:
Adversarial Verification Suite for Client Invoices Modal Line Item Creation and Recalculation Workflows.
Executed by: teamwork_challenger (critic, specialist).
"""

import os
import sys
import json
from decimal import Decimal
from datetime import date, timedelta

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client as TestClient
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from apps.core.models import Branch
from apps.finance.models import (
    Client as FinanceClient,
    ClientInvoice,
    InvoiceLineItem,
    Project,
    Site,
)

User = get_user_model()


class AdversarialClientInvoiceVerification:
    def __init__(self):
        self.results = []
        self.client = TestClient()
        self.setup_fixtures()

    def record(self, category, test_name, passed, details=""):
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] [{category}] {test_name}: {details}")
        self.results.append({
            'category': category,
            'name': test_name,
            'passed': passed,
            'details': details
        })

    def setup_fixtures(self):
        # 1. Non-staff user
        self.nonstaff_user = User.objects.filter(username='challenger_operator_user').first()
        if not self.nonstaff_user:
            self.nonstaff_user = User.objects.create_user(
                username='challenger_operator_user',
                email='challenger_m3r2_op@nada-oil.test',
                password='Pass123456!',
                is_staff=False,
                is_superuser=False,
            )
        self.nonstaff_user.is_staff = False
        self.nonstaff_user.is_superuser = False
        self.nonstaff_user.save()

        # 2. Staff user
        self.staff_user = User.objects.filter(username='challenger_staff_user').first()
        if not self.staff_user:
            self.staff_user = User.objects.create_user(
                username='challenger_staff_user',
                email='challenger_m3r2_staff@nada-oil.test',
                password='Pass123456!',
                is_staff=True,
                is_superuser=False,
            )
        self.staff_user.is_staff = True
        self.staff_user.is_superuser = False
        self.staff_user.save()

        # 3. Domain fixtures
        self.branch, _ = Branch.objects.get_or_create(
            code='BR-CHALL-01',
            defaults={'name': 'Challenger Operations Branch', 'is_active': True}
        )

        self.client_entity, _ = FinanceClient.objects.get_or_create(
            code='CLI-CHALL-01',
            defaults={
                'name': 'Challenger Energy Client',
                'default_currency': 'USD',
                'payment_terms_days': 30,
                'is_active': True,
                'created_by': self.nonstaff_user
            }
        )

        self.project, _ = Project.objects.get_or_create(
            code='PRJ-CHALL-01',
            defaults={
                'name': 'Challenger Exploration Project',
                'client': self.client_entity,
                'branch': self.branch,
                'start_date': date.today() - timedelta(days=90),
                'status': 'ACTIVE',
                'created_by': self.nonstaff_user
            }
        )

        self.site, _ = Site.objects.get_or_create(
            code='SITE-CHALL-01',
            defaults={
                'name': 'Challenger Rig Delta',
                'project': self.project,
                'client': self.client_entity,
                'region': 'GULF_OF_SUEZ',
                'is_offshore': True,
                'created_by': self.nonstaff_user
            }
        )

    def create_fresh_invoice(self, number_suffix, status='DRAFT', tax_rate=Decimal('14.00'), discount=Decimal('0.00')):
        inv_number = f'INV-CHALL-TEST-{number_suffix}'
        ClientInvoice.objects.filter(invoice_number=inv_number).delete()
        today = date.today()
        invoice = ClientInvoice.objects.create(
            invoice_number=inv_number,
            client=self.client_entity,
            project=self.project,
            site=self.site,
            issue_date=today,
            due_date=today + timedelta(days=30),
            currency='USD',
            tax_rate_percent=tax_rate,
            discount_amount=discount,
            subtotal=Decimal('0.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('0.00'),
            status=status,
            created_by=self.nonstaff_user
        )
        return invoice

    # --------------------------------------------------------------------------
    # TASK 1: Line Item Creation Workflows & Payloads
    # --------------------------------------------------------------------------
    def test_line_item_creation_workflows(self):
        print("\n--- Running Task 1: Line Item Creation Workflows ---")
        self.client.force_login(self.nonstaff_user)

        # 1.1 Template modal payload WITHOUT parent FK
        inv1 = self.create_fresh_invoice('NO-FK')
        payload_no_fk = {
            'line_type': 'EQUIPMENT_RENTAL',
            'description': 'Mud Pump Day-Rate Rental (No FK)',
            'quantity': '3.00',
            'unit_of_measure': 'DAY',
            'unit_price': '500.00',
        }
        resp = self.client.post(f'/finance/client-invoices/{inv1.pk}/items/create/', data=payload_no_fk)
        inv1.refresh_from_db()
        item1 = inv1.line_items.filter(description='Mud Pump Day-Rate Rental (No FK)').first()
        passed_1_1 = (
            resp.status_code == 302 and
            item1 is not None and
            item1.quantity == Decimal('3.00') and
            item1.unit_price == Decimal('500.00') and
            item1.total_price == Decimal('1500.00') and
            item1.invoice_id == inv1.pk and
            inv1.subtotal == Decimal('1500.00')
        )
        self.record(
            "Task 1: Modal Creation",
            "Template Modal Payload (WITHOUT invoice FK)",
            passed_1_1,
            f"Status {resp.status_code}, Item created: {item1 is not None}, Item total: {getattr(item1, 'total_price', None)}, Inv subtotal: {inv1.subtotal}"
        )

        # 1.2 Template modal payload WITH hidden parent FK
        inv2 = self.create_fresh_invoice('WITH-FK')
        payload_with_fk = {
            'invoice': inv2.pk,
            'line_type': 'MANPOWER_SUPPLY',
            'description': 'Rig Crew Personnel (With FK)',
            'quantity': '8.00',
            'unit_of_measure': 'HRS',
            'unit_price': '125.00',
        }
        resp = self.client.post(f'/finance/client-invoices/{inv2.pk}/items/create/', data=payload_with_fk)
        inv2.refresh_from_db()
        item2 = inv2.line_items.filter(description='Rig Crew Personnel (With FK)').first()
        passed_1_2 = (
            resp.status_code == 302 and
            item2 is not None and
            item2.quantity == Decimal('8.00') and
            item2.unit_price == Decimal('125.00') and
            item2.total_price == Decimal('1000.00') and
            item2.invoice_id == inv2.pk and
            inv2.subtotal == Decimal('1000.00')
        )
        self.record(
            "Task 1: Modal Creation",
            "Template Modal Payload (WITH hidden invoice FK)",
            passed_1_2,
            f"Status {resp.status_code}, Item created: {item2 is not None}, Item total: {getattr(item2, 'total_price', None)}, Inv subtotal: {inv2.subtotal}"
        )

        # 1.3 Security / IDOR: Tampered invoice FK in POST data
        # Send item creation to inv1 URL, but inject invoice=inv2.pk in POST body
        payload_tampered = {
            'invoice': inv2.pk,  # Discrepant target
            'line_type': 'SPARE_PARTS',
            'description': 'Tampered FK Target Check Item',
            'quantity': '2.00',
            'unit_of_measure': 'EACH',
            'unit_price': '300.00',
        }
        resp = self.client.post(f'/finance/client-invoices/{inv1.pk}/items/create/', data=payload_tampered)
        inv1.refresh_from_db()
        inv2.refresh_from_db()
        item_on_inv1 = inv1.line_items.filter(description='Tampered FK Target Check Item').first()
        item_on_inv2 = inv2.line_items.filter(description='Tampered FK Target Check Item').first()
        passed_1_3 = (
            resp.status_code == 302 and
            item_on_inv1 is not None and
            item_on_inv2 is None and
            item_on_inv1.invoice_id == inv1.pk
        )
        self.record(
            "Task 1: Modal Creation",
            "Security: Tampered invoice FK securely overridden by URL invoice_pk",
            passed_1_3,
            f"Status {resp.status_code}, Bound to URL invoice {inv1.pk}: {item_on_inv1 is not None}, On POSTed invoice {inv2.pk}: {item_on_inv2 is not None}"
        )

        # 1.4 Immutability Guard: Reject line item creation on APPROVED invoice
        inv_approved = self.create_fresh_invoice('APPROVED-LOCK', status='APPROVED')
        resp = self.client.post(f'/finance/client-invoices/{inv_approved.pk}/items/create/', data=payload_no_fk)
        inv_approved.refresh_from_db()
        items_count_appr = inv_approved.line_items.count()
        passed_1_4 = (resp.status_code == 302 and items_count_appr == 0)
        self.record(
            "Task 1: Modal Creation",
            "Immutability: Line item rejected on APPROVED invoice",
            passed_1_4,
            f"Status {resp.status_code}, Line items created: {items_count_appr}"
        )

        # 1.5 Immutability Guard: Reject line item creation on PAID invoice
        inv_paid = self.create_fresh_invoice('PAID-LOCK', status='PAID')
        resp = self.client.post(f'/finance/client-invoices/{inv_paid.pk}/items/create/', data=payload_no_fk)
        inv_paid.refresh_from_db()
        items_count_paid = inv_paid.line_items.count()
        passed_1_5 = (resp.status_code == 302 and items_count_paid == 0)
        self.record(
            "Task 1: Modal Creation",
            "Immutability: Line item rejected on PAID invoice",
            passed_1_5,
            f"Status {resp.status_code}, Line items created: {items_count_paid}"
        )

        # 1.6 Non-existent invoice pk returns 404
        resp_404 = self.client.post('/finance/client-invoices/999999/items/create/', data=payload_no_fk)
        passed_1_6 = (resp_404.status_code == 404)
        self.record(
            "Task 1: Modal Creation",
            "Non-existent invoice pk returns 404",
            passed_1_6,
            f"Status {resp_404.status_code} (expected 404)"
        )

    # --------------------------------------------------------------------------
    # TASK 1 (Continued): Invalid Payloads & Robustness (Graceful Handling, Zero 500s)
    # --------------------------------------------------------------------------
    def test_invalid_payloads_graceful_handling(self):
        print("\n--- Running Task 1: Invalid Payloads & Robustness (Zero 500s) ---")
        self.client.force_login(self.nonstaff_user)
        inv = self.create_fresh_invoice('INVALID-TEST')

        invalid_cases = [
            ("Empty Payload {}", {}),
            ("Missing Description", {
                'line_type': 'EQUIPMENT_RENTAL',
                'quantity': '1.00',
                'unit_price': '100.00',
            }),
            ("Missing Line Type", {
                'description': 'Missing Line Type Item',
                'quantity': '1.00',
                'unit_price': '100.00',
            }),
            ("Missing Quantity", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': 'Missing Qty Item',
                'unit_price': '100.00',
            }),
            ("Missing Unit Price", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': 'Missing Price Item',
                'quantity': '1.00',
            }),
            ("Invalid Line Type Value", {
                'line_type': 'INVALID_STREAM_NOT_IN_CHOICES',
                'description': 'Invalid Line Type Item',
                'quantity': '1.00',
                'unit_price': '100.00',
            }),
            ("Non-Numeric Quantity ('five')", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': 'Non Numeric Qty Item',
                'quantity': 'five',
                'unit_price': '100.00',
            }),
            ("Non-Numeric Unit Price ('one_hundred')", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': 'Non Numeric Price Item',
                'quantity': '1.00',
                'unit_price': 'one_hundred',
            }),
            ("Extreme Value Overflow Quantity", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': 'Overflow Qty Item',
                'quantity': '9999999999999999999999999999999999999999',
                'unit_price': '100.00',
            }),
            ("Negative Quantity (-5.00)", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': 'Negative Qty Item',
                'quantity': '-5.00',
                'unit_price': '100.00',
            }),
            ("Negative Unit Price (-100.00)", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': 'Negative Price Item',
                'quantity': '5.00',
                'unit_price': '-100.00',
            }),
            ("XSS / Special Characters in Description", {
                'line_type': 'EQUIPMENT_RENTAL',
                'description': '<script>alert("XSS")</script> & "quotes" \' test',
                'quantity': '1.00',
                'unit_price': '50.00',
            }),
        ]

        for case_name, payload in invalid_cases:
            resp = self.client.post(f'/finance/client-invoices/{inv.pk}/items/create/', data=payload)
            # Critical requirement: Server MUST NOT return 500!
            no_500 = (resp.status_code != 500)
            is_redirect = (resp.status_code == 302)
            passed = no_500 and is_redirect
            self.record(
                "Task 1: Robustness (Zero 500s)",
                f"Payload: {case_name}",
                passed,
                f"Status: {resp.status_code} (Graceful redirect without 500: {passed})"
            )

        # Cleanup invalid test invoice
        inv.line_items.all().delete()
        inv.delete()

    # --------------------------------------------------------------------------
    # TASK 2: Subtotal, Tax Rate, Tax Amount, Discount, and Total Recalculations
    # --------------------------------------------------------------------------
    def test_recalculation_engine(self):
        print("\n--- Running Task 2: Recalculation Engine Verification ---")
        self.client.force_login(self.nonstaff_user)

        # 2.1 Single Item Calculation with standard 14% tax and discount
        inv = self.create_fresh_invoice('RECALC-01', tax_rate=Decimal('14.00'), discount=Decimal('50.00'))
        payload1 = {
            'line_type': 'EQUIPMENT_RENTAL',
            'description': 'Drill String Assembly 4 Days',
            'quantity': '4.00',
            'unit_of_measure': 'DAY',
            'unit_price': '500.00',  # line total = 2000.00
        }
        self.client.post(f'/finance/client-invoices/{inv.pk}/items/create/', data=payload1)
        inv.refresh_from_db()

        # Expected:
        # subtotal = 2000.00
        # tax_amount = 2000.00 * 0.14 = 280.00
        # discount = 50.00
        # total_amount = 2000.00 + 280.00 - 50.00 = 2230.00
        passed_2_1 = (
            inv.subtotal == Decimal('2000.00') and
            inv.tax_amount == Decimal('280.00') and
            inv.total_amount == Decimal('2230.00')
        )
        self.record(
            "Task 2: Recalculation",
            "Single Item Recalculation (Subtotal, 14% Tax, Discount, Total)",
            passed_2_1,
            f"Subtotal: {inv.subtotal} (exp 2000.00), Tax: {inv.tax_amount} (exp 280.00), Total: {inv.total_amount} (exp 2230.00)"
        )

        # 2.2 Multi-Item Addition & Aggregation across multiple streams
        payload2 = {
            'line_type': 'MANPOWER_SUPPLY',
            'description': 'Senior Mud Engineer Shift',
            'quantity': '10.00',
            'unit_of_measure': 'HRS',
            'unit_price': '100.00',  # line total = 1000.00
        }
        self.client.post(f'/finance/client-invoices/{inv.pk}/items/create/', data=payload2)

        payload3 = {
            'line_type': 'SPARE_PARTS',
            'description': 'O-Ring Replacements Kit',
            'quantity': '5.00',
            'unit_of_measure': 'EACH',
            'unit_price': '50.50',  # line total = 252.50
        }
        self.client.post(f'/finance/client-invoices/{inv.pk}/items/create/', data=payload3)
        inv.refresh_from_db()

        # Expected:
        # subtotal = 2000.00 + 1000.00 + 252.50 = 3252.50
        # tax_amount = (3252.50 * 0.14) = 455.35
        # discount = 50.00
        # total_amount = 3252.50 + 455.35 - 50.00 = 3657.85
        passed_2_2 = (
            inv.subtotal == Decimal('3252.50') and
            inv.tax_amount == Decimal('455.35') and
            inv.total_amount == Decimal('3657.85') and
            inv.line_items.count() == 3
        )
        self.record(
            "Task 2: Recalculation",
            "Multi-Item Aggregation (3 streams: Rentals, Manpower, Parts)",
            passed_2_2,
            f"Subtotal: {inv.subtotal} (exp 3252.50), Tax: {inv.tax_amount} (exp 455.35), Total: {inv.total_amount} (exp 3657.85)"
        )

        # 2.3 Item Deletion Recalculation
        item_to_delete = inv.line_items.filter(description='Senior Mud Engineer Shift').first()
        resp_del = self.client.post(f'/finance/client-invoices/items/{item_to_delete.pk}/delete/')
        inv.refresh_from_db()

        # After deleting 1000.00 item:
        # subtotal = 3252.50 - 1000.00 = 2252.50
        # tax_amount = 2252.50 * 0.14 = 315.35
        # discount = 50.00
        # total_amount = 2252.50 + 315.35 - 50.00 = 2517.85
        passed_2_3 = (
            resp_del.status_code == 302 and
            inv.line_items.count() == 2 and
            inv.subtotal == Decimal('2252.50') and
            inv.tax_amount == Decimal('315.35') and
            inv.total_amount == Decimal('2517.85')
        )
        self.record(
            "Task 2: Recalculation",
            "Line Item Deletion & Immediate Downward Recalculation",
            passed_2_3,
            f"Subtotal: {inv.subtotal} (exp 2252.50), Tax: {inv.tax_amount} (exp 315.35), Total: {inv.total_amount} (exp 2517.85)"
        )

        # 2.4 Underflow Protection: Discount exceeding Subtotal + Tax
        inv.discount_amount = Decimal('5000.00')  # Exceeds 2567.85
        inv.recalculate_totals()
        inv.refresh_from_db()
        passed_2_4 = (inv.total_amount == Decimal('0.00'))
        self.record(
            "Task 2: Recalculation",
            "Underflow Protection: Total floors at 0.00 when Discount > Subtotal + Tax",
            passed_2_4,
            f"Total amount floored to: {inv.total_amount} (calc was negative)"
        )

        # 2.5 Zero Tax Rate handling
        inv.tax_rate_percent = Decimal('0.00')
        inv.discount_amount = Decimal('100.00')
        inv.recalculate_totals()
        inv.refresh_from_db()
        # subtotal = 2252.50, tax = 0.00, total = 2152.50
        passed_2_5 = (
            inv.tax_amount == Decimal('0.00') and
            inv.total_amount == Decimal('2152.50')
        )
        self.record(
            "Task 2: Recalculation",
            "Zero Tax Rate (tax_amount == 0.00, total == subtotal - discount)",
            passed_2_5,
            f"Tax: {inv.tax_amount} (exp 0.00), Total: {inv.total_amount} (exp 2152.50)"
        )

        # 2.6 Fractional Tax Rate (5.5% with Decimal Quantization)
        inv.tax_rate_percent = Decimal('5.50')
        inv.discount_amount = Decimal('0.00')
        inv.recalculate_totals()
        inv.refresh_from_db()
        # subtotal = 2252.50 * 0.055 = 123.8875 -> 123.89
        # total = 2252.50 + 123.89 = 2376.39
        passed_2_6 = (
            inv.tax_amount == Decimal('123.89') and
            inv.total_amount == Decimal('2376.39')
        )
        self.record(
            "Task 2: Recalculation",
            "Fractional Tax Rate Quantization (5.5% on 2252.50 -> 123.89)",
            passed_2_6,
            f"Tax: {inv.tax_amount} (exp 123.89), Total: {inv.total_amount} (exp 2376.39)"
        )

        # 2.7 Null Field Resilience (tax_rate_percent=None, discount_amount=None)
        inv.tax_rate_percent = None
        inv.discount_amount = None
        inv.recalculate_totals()
        inv.refresh_from_db()
        passed_2_7 = (
            inv.tax_amount == Decimal('0.00') and
            inv.total_amount == Decimal('2252.50')
        )
        self.record(
            "Task 2: Recalculation",
            "Null Field Resilience (None for tax_rate and discount handled without error)",
            passed_2_7,
            f"Tax: {inv.tax_amount} (exp 0.00), Total: {inv.total_amount} (exp 2252.50)"
        )

        # 2.8 Deletion of all items reduces subtotal and total to 0.00
        for item in list(inv.line_items.all()):
            self.client.post(f'/finance/client-invoices/items/{item.pk}/delete/')
        inv.refresh_from_db()
        passed_2_8 = (
            inv.line_items.count() == 0 and
            inv.subtotal == Decimal('0.00') and
            inv.tax_amount == Decimal('0.00') and
            inv.total_amount == Decimal('0.00')
        )
        self.record(
            "Task 2: Recalculation",
            "Empty Line Items Resets Subtotal, Tax, and Total to 0.00",
            passed_2_8,
            f"Items: {inv.line_items.count()}, Subtotal: {inv.subtotal}, Tax: {inv.tax_amount}, Total: {inv.total_amount}"
        )

        # Clean up
        inv.delete()

    # --------------------------------------------------------------------------
    # TASK 3: Zero Admin Redirects for Unauthenticated and Non-Staff Requests
    # --------------------------------------------------------------------------
    def test_zero_admin_redirects_and_auth(self):
        print("\n--- Running Task 3: Zero Admin Redirects & Auth Verification ---")

        # 3.1 Unauthenticated requests
        unauth_client = TestClient()
        dummy_inv = self.create_fresh_invoice('AUTH-CHECK')
        item_dummy = InvoiceLineItem.objects.create(
            invoice=dummy_inv,
            line_type='EQUIPMENT_RENTAL',
            description='Auth Item',
            quantity=Decimal('1.00'),
            unit_price=Decimal('100.00'),
            total_price=Decimal('100.00')
        )

        unauth_endpoints = [
            ("GET List View", "/finance/client-invoices/"),
            ("POST Item Create View", f"/finance/client-invoices/{dummy_inv.pk}/items/create/"),
            ("POST Item Delete View", f"/finance/client-invoices/items/{item_dummy.pk}/delete/"),
            ("GET Modal Edit JSON", f"/finance/client-invoices/{dummy_inv.pk}/edit/?format=json"),
        ]

        for ep_name, url in unauth_endpoints:
            if "POST" in ep_name:
                resp = unauth_client.post(url, data={'line_type': 'EQUIPMENT_RENTAL'})
            else:
                resp = unauth_client.get(url)

            is_redirect = (resp.status_code == 302)
            location = resp.headers.get('Location', '')
            no_admin = ('/admin/' not in location)
            to_app_login = ('/accounts/login/' in location)
            passed = is_redirect and no_admin and to_app_login
            self.record(
                "Task 3: Zero Admin Redirects (Unauthenticated)",
                f"Unauth {ep_name}",
                passed,
                f"Status: {resp.status_code}, Location: {location} (Contains /admin/: {'/admin/' in location})"
            )

        # 3.2 Authenticated Non-Staff Operator (is_staff=False)
        self.client.force_login(self.nonstaff_user)

        # GET List
        resp_list = self.client.get('/finance/client-invoices/')
        passed_3_2_list = (resp_list.status_code == 200 and '/admin/' not in resp_list.content.decode('utf-8'))
        self.record(
            "Task 3: Zero Admin Redirects (Non-Staff)",
            "Non-Staff GET /finance/client-invoices/ (Status 200, Zero Admin Redirect)",
            passed_3_2_list,
            f"Status: {resp_list.status_code}"
        )

        # GET JSON Prefill
        resp_json = self.client.get(f'/finance/client-invoices/{dummy_inv.pk}/edit/?format=json')
        passed_3_2_json = (resp_json.status_code == 200 and resp_json['Content-Type'] == 'application/json')
        self.record(
            "Task 3: Zero Admin Redirects (Non-Staff)",
            "Non-Staff GET Modal JSON Prefill (Status 200, Zero Admin Redirect)",
            passed_3_2_json,
            f"Status: {resp_json.status_code}"
        )

        # POST Item Create
        resp_create = self.client.post(f'/finance/client-invoices/{dummy_inv.pk}/items/create/', data={
            'line_type': 'EQUIPMENT_RENTAL',
            'description': 'Non-Staff Test Item',
            'quantity': '1.00',
            'unit_of_measure': 'EACH',
            'unit_price': '100.00',
        })
        passed_3_2_create = (
            resp_create.status_code == 302 and
            '/admin/' not in resp_create.headers.get('Location', '') and
            '/finance/client-invoices/' in resp_create.headers.get('Location', '')
        )
        self.record(
            "Task 3: Zero Admin Redirects (Non-Staff)",
            "Non-Staff POST Item Create (Redirects to /finance/client-invoices/, Zero Admin Redirect)",
            passed_3_2_create,
            f"Status: {resp_create.status_code}, Location: {resp_create.headers.get('Location', '')}"
        )

        # POST Item Delete
        created_item = dummy_inv.line_items.filter(description='Non-Staff Test Item').first()
        resp_del = self.client.post(f'/finance/client-invoices/items/{created_item.pk}/delete/')
        passed_3_2_del = (
            resp_del.status_code == 302 and
            '/admin/' not in resp_del.headers.get('Location', '') and
            '/finance/client-invoices/' in resp_del.headers.get('Location', '')
        )
        self.record(
            "Task 3: Zero Admin Redirects (Non-Staff)",
            "Non-Staff POST Item Delete (Redirects to /finance/client-invoices/, Zero Admin Redirect)",
            passed_3_2_del,
            f"Status: {resp_del.status_code}, Location: {resp_del.headers.get('Location', '')}"
        )

        # 3.3 Authenticated Staff Operator (is_staff=True)
        self.client.force_login(self.staff_user)

        resp_staff_list = self.client.get('/finance/client-invoices/')
        passed_3_3_list = (resp_staff_list.status_code == 200)
        self.record(
            "Task 3: Zero Admin Redirects (Staff)",
            "Staff GET /finance/client-invoices/ (Status 200, Zero Admin Redirect)",
            passed_3_3_list,
            f"Status: {resp_staff_list.status_code}"
        )

        # Cleanup dummy invoice
        dummy_inv.line_items.all().delete()
        dummy_inv.delete()

    def run_all(self):
        print("==================================================================")
        print("STARTING MILITARY-GRADE EMPIRICAL CHALLENGER VERIFICATION")
        print("Target: Client Invoices Modal Line Item Creation & Recalculations")
        print("==================================================================")

        self.test_line_item_creation_workflows()
        self.test_invalid_payloads_graceful_handling()
        self.test_recalculation_engine()
        self.test_zero_admin_redirects_and_auth()

        total = len(self.results)
        passed = sum(1 for r in self.results if r['passed'])
        failed = total - passed

        print("\n==================================================================")
        print(f"VERIFICATION SUMMARY: {passed}/{total} PASSED ({failed} FAILED)")
        print("==================================================================")

        return failed == 0


if __name__ == '__main__':
    challenger = AdversarialClientInvoiceVerification()
    success = challenger.run_all()
    sys.exit(0 if success else 1)
