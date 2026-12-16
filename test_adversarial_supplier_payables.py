"""
Adversarial Verification Suite for Supplier Payables Modal Expense Line Workflows.
Target: Milestone 3 Iteration 2 Challenge 2
Author: teamwork_challenger (teamwork_challenger_m3_r2_2)

Validates:
1. POST /finance/supplier-payables/<pk>/items/create/ with:
   - Template modal payload (without parent FK)
   - Template modal payload (with hidden parent FK)
   - Anti-tampering check: URL pk vs POST body pk
   - Invalid payloads (missing fields, zero/negative qty, malformed strings, huge numbers) -> no 500s
2. Subtotal, tax amount, and total recalculations on SupplierBill
3. Locked/PAID bills reject line additions/deletions cleanly
4. Zero admin redirects for unauthenticated and non-staff requests
"""

import os
import sys
import json
import re
from decimal import Decimal
from datetime import date, timedelta

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from django.test import Client as TestClient
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Branch
from apps.finance.models import (
    Supplier,
    SupplierBill,
    SupplierBillLineItem,
    Project,
    Site,
    Client as FinanceClient,
)

User = get_user_model()


class AdversarialSupplierPayablesTester:
    def __init__(self):
        self.client = TestClient()
        self.results = []
        self.setup_fixtures()

    def record(self, test_name, passed, details=""):
        status = "PASS" if passed else "FAIL"
        print(f"[{status}] {test_name}: {details}")
        self.results.append({
            'name': test_name,
            'passed': passed,
            'details': details
        })

    def setup_fixtures(self):
        # Create non-staff worker user
        self.worker_user, _ = User.objects.get_or_create(
            username='challenger_ap_worker',
            defaults={
                'email': 'challenger_ap@nada-oil.com',
                'is_staff': False,
                'is_superuser': False,
                'role': 'ACCOUNTANT' if hasattr(User, 'Role') and hasattr(User.Role, 'ACCOUNTANT') else 'OPERATOR'
            }
        )
        self.worker_user.set_password('SecretPassword123!')
        self.worker_user.is_staff = False
        self.worker_user.is_superuser = False
        self.worker_user.save()

        # Branch
        self.branch, _ = Branch.objects.get_or_create(
            code='CHALL-AP-BR01',
            defaults={'name': 'Challenger AP Test Branch', 'is_active': True}
        )

        # Supplier
        self.supplier, _ = Supplier.objects.get_or_create(
            code='SUP-CHALL-001',
            defaults={
                'name': 'Adversarial Test Supplier Ltd',
                'supplier_type': 'MANUFACTURER',
                'payment_terms_days': 30,
                'is_active': True,
                'created_by': self.worker_user
            }
        )

        # Client & Project
        self.fin_client, _ = FinanceClient.objects.get_or_create(
            code='CLI-CHALL-001',
            defaults={
                'name': 'Challenger Client Ltd',
                'default_currency': 'USD',
                'payment_terms_days': 30,
                'is_active': True,
                'created_by': self.worker_user
            }
        )
        self.project, _ = Project.objects.get_or_create(
            code='PRJ-CHALL-001',
            defaults={
                'name': 'Challenger AP Project',
                'client': self.fin_client,
                'branch': self.branch,
                'start_date': date.today() - timedelta(days=30),
                'budget_usd': Decimal('500000.00'),
                'status': 'ACTIVE',
                'created_by': self.worker_user
            }
        )

    def clean_test_bills(self):
        SupplierBill.objects.filter(bill_number__startswith='BILL-ADV-').delete()

    def test_post_modal_payloads(self):
        print("\n--- TASK 1: POST Modal Payloads (Template vs Hidden FK vs Anti-Tampering) ---")
        self.client.force_login(self.worker_user)
        self.clean_test_bills()

        today = timezone.now().date()
        bill = SupplierBill.objects.create(
            bill_number='BILL-ADV-001',
            supplier=self.supplier,
            project=self.project,
            reference_po='PO-ADV-101',
            bill_date=today - timedelta(days=2),
            due_date=today + timedelta(days=28),
            currency='USD',
            subtotal=Decimal('0.00'),
            tax_amount=Decimal('50.00'),
            total_amount=Decimal('50.00'),
            status='DRAFT',
            created_by=self.worker_user
        )

        other_bill = SupplierBill.objects.create(
            bill_number='BILL-ADV-OTHER-002',
            supplier=self.supplier,
            project=self.project,
            reference_po='PO-ADV-OTHER',
            bill_date=today - timedelta(days=2),
            due_date=today + timedelta(days=28),
            currency='USD',
            subtotal=Decimal('0.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('0.00'),
            status='DRAFT',
            created_by=self.worker_user
        )

        # 1.1 Template modal payload (WITHOUT parent FK)
        template_payload = {
            'expense_category': 'EQUIPMENT_SUBLEASE',
            'description': 'Downhole Drilling Assembly Rental',
            'quantity': '2.00',
            'unit_cost': '750.00',
        }
        resp = self.client.post(f'/finance/supplier-payables/{bill.pk}/items/create/', data=template_payload, follow=True)
        item1 = bill.line_items.filter(description='Downhole Drilling Assembly Rental').first()
        passed_1_1 = (resp.status_code == 200 and item1 is not None and item1.total_cost == Decimal('1500.00'))
        self.record("1.1 POST modal payload WITHOUT parent FK", passed_1_1,
                    f"Status: {resp.status_code}, Item created: {item1 is not None}, Item total: {getattr(item1, 'total_cost', None)}")

        # 1.2 Template modal payload (WITH hidden parent FK)
        hidden_fk_payload = {
            'bill': bill.pk,
            'expense_category': 'FREIGHT_CARRIER',
            'description': 'Heavy Haul Rig Transit',
            'quantity': '1.00',
            'unit_cost': '1200.00',
        }
        resp = self.client.post(f'/finance/supplier-payables/{bill.pk}/items/create/', data=hidden_fk_payload, follow=True)
        item2 = bill.line_items.filter(description='Heavy Haul Rig Transit').first()
        passed_1_2 = (resp.status_code == 200 and item2 is not None and item2.total_cost == Decimal('1200.00'))
        self.record("1.2 POST modal payload WITH hidden parent FK", passed_1_2,
                    f"Status: {resp.status_code}, Item created: {item2 is not None}, Item total: {getattr(item2, 'total_cost', None)}")

        # 1.3 Anti-tampering check: URL bill_pk vs POST body bill FK mismatch
        # Submitting to bill.pk, but specifying other_bill.pk in POST body
        tampered_payload = {
            'bill': other_bill.pk,
            'expense_category': 'SITE_SERVICES',
            'description': 'Tampered Service Line',
            'quantity': '1.00',
            'unit_cost': '400.00',
        }
        resp = self.client.post(f'/finance/supplier-payables/{bill.pk}/items/create/', data=tampered_payload, follow=True)
        tampered_item = bill.line_items.filter(description='Tampered Service Line').first()
        other_item = other_bill.line_items.filter(description='Tampered Service Line').first()
        anti_tamper_ok = (tampered_item is not None and other_item is None and tampered_item.bill == bill)
        self.record("1.3 Anti-Tampering: URL PK overrides POST body FK", anti_tamper_ok,
                    f"Bound to URL bill ({bill.bill_number}): {tampered_item is not None}, Bound to POST body bill: {other_item is not None}")

    def test_invalid_payloads(self):
        print("\n--- TASK 1b: Invalid Payloads & Error Handling (Zero 500s) ---")
        self.client.force_login(self.worker_user)
        today = timezone.now().date()
        bill = SupplierBill.objects.create(
            bill_number='BILL-ADV-INVALID-003',
            supplier=self.supplier,
            project=self.project,
            reference_po='PO-ADV-ERR',
            bill_date=today,
            due_date=today + timedelta(days=30),
            currency='USD',
            subtotal=Decimal('0.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('0.00'),
            status='DRAFT',
            created_by=self.worker_user
        )

        invalid_scenarios = [
            ("Missing description", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'quantity': '1.00',
                'unit_cost': '500.00'
            }),
            ("Missing expense_category", {
                'description': 'No category line',
                'quantity': '1.00',
                'unit_cost': '500.00'
            }),
            ("Missing quantity", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'No quantity line',
                'unit_cost': '500.00'
            }),
            ("Missing unit_cost", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'No cost line',
                'quantity': '1.00'
            }),
            ("Completely empty payload", {}),
            ("Zero quantity", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'Zero quantity item',
                'quantity': '0.00',
                'unit_cost': '500.00'
            }),
            ("Negative quantity", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'Negative quantity item',
                'quantity': '-5.00',
                'unit_cost': '100.00'
            }),
            ("Negative unit_cost", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'Negative unit cost item',
                'quantity': '2.00',
                'unit_cost': '-100.00'
            }),
            ("Malformed non-numeric quantity", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'Non-numeric quantity',
                'quantity': 'abc',
                'unit_cost': '50.00'
            }),
            ("Malformed non-numeric unit_cost", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'Non-numeric unit cost',
                'quantity': '1.00',
                'unit_cost': 'NaN'
            }),
            ("Overflow numerical value", {
                'expense_category': 'EQUIPMENT_SUBLEASE',
                'description': 'Overflow value',
                'quantity': '99999999999999999999999999999999',
                'unit_cost': '100.00'
            }),
        ]

        for name, payload in invalid_scenarios:
            initial_count = bill.line_items.count()
            resp = self.client.post(f'/finance/supplier-payables/{bill.pk}/items/create/', data=payload)
            bill.refresh_from_db()
            no_500 = (resp.status_code != 500)
            redirect_ok = (resp.status_code == 302 and resp['Location'] == reverse('finance:supplier_payables_list'))
            # Check flash messages exist for validation failures
            follow_resp = self.client.get(resp['Location'])
            messages = list(get_messages(follow_resp.wsgi_request))
            has_error_message = any(m.level_tag == 'error' for m in messages)
            passed = no_500 and redirect_ok
            self.record(f"Invalid Payload: {name}", passed,
                        f"Status: {resp.status_code}, Redirect: {resp.get('Location', '')}, Handled gracefully without 500")

        # Non-existent bill PK check
        resp_404 = self.client.post('/finance/supplier-payables/999999/items/create/', data={
            'expense_category': 'EQUIPMENT_SUBLEASE',
            'description': 'Phantom bill item',
            'quantity': '1.00',
            'unit_cost': '100.00'
        })
        is_404 = (resp_404.status_code == 404)
        self.record("Non-existent Bill PK returns 404 cleanly", is_404, f"Status code: {resp_404.status_code}")

    def test_recalculation_engine(self):
        print("\n--- TASK 2: Subtotal, Tax Amount, and Total Recalculations ---")
        self.client.force_login(self.worker_user)
        today = timezone.now().date()
        bill = SupplierBill.objects.create(
            bill_number='BILL-ADV-RECALC-004',
            supplier=self.supplier,
            project=self.project,
            reference_po='PO-ADV-CALC',
            bill_date=today,
            due_date=today + timedelta(days=30),
            currency='USD',
            subtotal=Decimal('0.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('0.00'),
            status='DRAFT',
            created_by=self.worker_user
        )

        # Step 1: Initial state
        init_ok = (bill.subtotal == Decimal('0.00') and bill.total_amount == Decimal('0.00'))
        self.record("2.1 Bill Initial Totals Zero", init_ok, f"Subtotal: {bill.subtotal}, Total: {bill.total_amount}")

        # Step 2: Add Line 1 (2.00 @ 500.00 = 1000.00)
        self.client.post(f'/finance/supplier-payables/{bill.pk}/items/create/', data={
            'expense_category': 'EQUIPMENT_SUBLEASE',
            'description': 'Rotary Table Motor',
            'quantity': '2.00',
            'unit_cost': '500.00'
        })
        bill.refresh_from_db()
        step2_ok = (bill.subtotal == Decimal('1000.00') and bill.total_amount == Decimal('1000.00'))
        self.record("2.2 Single Line Recalculation (Subtotal 1000, Total 1000)", step2_ok,
                    f"Subtotal: {bill.subtotal}, Total: {bill.total_amount}")

        # Step 3: Set Tax Amount = 140.00 (e.g. 14% VAT) and trigger recalculation
        bill.tax_amount = Decimal('140.00')
        bill.save()
        bill.recalculate_totals()
        bill.refresh_from_db()
        step3_ok = (bill.subtotal == Decimal('1000.00') and bill.tax_amount == Decimal('140.00') and bill.total_amount == Decimal('1140.00'))
        self.record("2.3 Tax Amount Addition Recalculation (Subtotal 1000 + Tax 140 = Total 1140)", step3_ok,
                    f"Subtotal: {bill.subtotal}, Tax: {bill.tax_amount}, Total: {bill.total_amount}")

        # Step 4: Add Line 2 (3.50 @ 200.00 = 700.00)
        self.client.post(f'/finance/supplier-payables/{bill.pk}/items/create/', data={
            'expense_category': 'FREIGHT_CARRIER',
            'description': 'Pipe Transit Subcontract',
            'quantity': '3.50',
            'unit_cost': '200.00'
        })
        bill.refresh_from_db()
        # New subtotal = 1000 + 700 = 1700.00. Total = 1700 + 140 = 1840.00
        step4_ok = (bill.subtotal == Decimal('1700.00') and bill.total_amount == Decimal('1840.00'))
        self.record("2.4 Multi-Line Recalculation (Subtotal 1700 + Tax 140 = Total 1840)", step4_ok,
                    f"Subtotal: {bill.subtotal}, Total: {bill.total_amount}")

        # Step 5: Fractional cents rounding line (1.33 @ 10.15 = 13.4995 -> 13.50)
        self.client.post(f'/finance/supplier-payables/{bill.pk}/items/create/', data={
            'expense_category': 'SPARE_PARTS_PROCUREMENT',
            'description': 'Small Brass Washers',
            'quantity': '1.33',
            'unit_cost': '10.15'
        })
        bill.refresh_from_db()
        item3 = bill.line_items.filter(description='Small Brass Washers').first()
        rounding_item_ok = (item3 is not None and item3.total_cost == Decimal('13.50'))
        # Subtotal = 1700.00 + 13.50 = 1713.50. Total = 1713.50 + 140 = 1853.50
        rounding_bill_ok = (bill.subtotal == Decimal('1713.50') and bill.total_amount == Decimal('1853.50'))
        self.record("2.5 Fractional Cents Quantization (1.33 * 10.15 -> 13.50)", rounding_item_ok and rounding_bill_ok,
                    f"Item Total: {getattr(item3, 'total_cost', None)}, Bill Subtotal: {bill.subtotal}, Total: {bill.total_amount}")

        # Step 6: Delete Line 2 and verify automatic downward recalculation
        item2 = bill.line_items.filter(description='Pipe Transit Subcontract').first()
        del_resp = self.client.post(f'/finance/supplier-payables/items/{item2.pk}/delete/')
        bill.refresh_from_db()
        # Subtotal should revert to 1713.50 - 700.00 = 1013.50. Total = 1013.50 + 140 = 1153.50
        step6_ok = (del_resp.status_code == 302 and bill.subtotal == Decimal('1013.50') and bill.total_amount == Decimal('1153.50'))
        self.record("2.6 Item Deletion Downward Recalculation (Subtotal reverted to 1013.50)", step6_ok,
                    f"Status: {del_resp.status_code}, Subtotal: {bill.subtotal}, Total: {bill.total_amount}")

        # Step 7: Delete all remaining lines
        for item in bill.line_items.all():
            self.client.post(f'/finance/supplier-payables/items/{item.pk}/delete/')
        bill.refresh_from_db()
        # Subtotal should be 0.00. Total should equal tax_amount (140.00)
        step7_ok = (bill.line_items.count() == 0 and bill.subtotal == Decimal('0.00') and bill.total_amount == Decimal('140.00'))
        self.record("2.7 Zero Lines Recalculation (Subtotal 0.00, Total equals Tax 140.00)", step7_ok,
                    f"Count: {bill.line_items.count()}, Subtotal: {bill.subtotal}, Total: {bill.total_amount}")

    def test_locked_paid_bill_guards(self):
        print("\n--- TASK 3: Locked / PAID Bill Invariants ---")
        self.client.force_login(self.worker_user)
        today = timezone.now().date()

        # Create a paid bill with an existing item
        bill_paid = SupplierBill.objects.create(
            bill_number='BILL-ADV-PAID-005',
            supplier=self.supplier,
            project=self.project,
            reference_po='PO-ADV-PAID',
            bill_date=today - timedelta(days=20),
            due_date=today - timedelta(days=5),
            currency='USD',
            subtotal=Decimal('2500.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('2500.00'),
            status='PAID',
            created_by=self.worker_user
        )
        existing_item = SupplierBillLineItem.objects.create(
            bill=bill_paid,
            expense_category='MANPOWER_SUBCONTRACT',
            description='Certified Rig Welder Shift',
            quantity=Decimal('1.00'),
            unit_cost=Decimal('2500.00'),
            total_cost=Decimal('2500.00')
        )

        # 3.1 Attempt to add item to PAID bill
        add_resp = self.client.post(f'/finance/supplier-payables/{bill_paid.pk}/items/create/', data={
            'expense_category': 'EQUIPMENT_SUBLEASE',
            'description': 'Adversarial Intruder Item',
            'quantity': '1.00',
            'unit_cost': '1000.00'
        }, follow=True)
        bill_paid.refresh_from_db()
        items_count = bill_paid.line_items.count()
        messages = [m.message for m in get_messages(add_resp.wsgi_request)]
        expected_msg = "Cannot add items to a bill that has already been paid."
        add_blocked = (items_count == 1 and expected_msg in messages and bill_paid.subtotal == Decimal('2500.00'))
        self.record("3.1 Line Addition Rejected on PAID Bill", add_blocked,
                    f"Items count: {items_count} (exp 1), Flash message: '{expected_msg}' in messages: {expected_msg in messages}")

        # 3.2 Attempt to delete item from PAID bill
        del_resp = self.client.post(f'/finance/supplier-payables/items/{existing_item.pk}/delete/', follow=True)
        bill_paid.refresh_from_db()
        item_exists = SupplierBillLineItem.objects.filter(pk=existing_item.pk).exists()
        messages_del = [m.message for m in get_messages(del_resp.wsgi_request)]
        expected_del_msg = "Cannot remove items from a bill that has already been paid."
        del_blocked = (item_exists and expected_del_msg in messages_del and bill_paid.subtotal == Decimal('2500.00'))
        self.record("3.2 Line Deletion Rejected on PAID Bill", del_blocked,
                    f"Item still exists: {item_exists}, Flash message: '{expected_del_msg}' in messages: {expected_del_msg in messages_del}")

        # 3.3 Attempt to delete PAID bill itself
        del_bill_resp = self.client.post(f'/finance/supplier-payables/{bill_paid.pk}/delete/', data={'action': 'hard_delete'}, follow=True)
        bill_still_exists = SupplierBill.objects.filter(pk=bill_paid.pk).exists()
        messages_bill = [m.message for m in get_messages(del_bill_resp.wsgi_request)]
        expected_bill_msg = f"Cannot delete bill '{bill_paid.bill_number}' because it is marked as Paid."
        bill_del_blocked = (bill_still_exists and expected_bill_msg in messages_bill)
        self.record("3.3 Bill Deletion Rejected on PAID Bill", bill_del_blocked,
                    f"Bill still exists: {bill_still_exists}, Message verified: {expected_bill_msg in messages_bill}")

    def test_auth_and_zero_admin_redirects(self):
        print("\n--- TASK 4: Authentication & Zero Admin Redirects ---")
        today = timezone.now().date()
        bill = SupplierBill.objects.create(
            bill_number='BILL-ADV-AUTH-006',
            supplier=self.supplier,
            project=self.project,
            reference_po='PO-ADV-AUTH',
            bill_date=today,
            due_date=today + timedelta(days=30),
            currency='USD',
            subtotal=Decimal('100.00'),
            tax_amount=Decimal('0.00'),
            total_amount=Decimal('100.00'),
            status='DRAFT',
            created_by=self.worker_user
        )
        item = SupplierBillLineItem.objects.create(
            bill=bill,
            expense_category='OTHER',
            description='Test item for auth',
            quantity=Decimal('1.00'),
            unit_cost=Decimal('100.00'),
            total_cost=Decimal('100.00')
        )

        # 4.1 Unauthenticated requests
        self.client.logout()
        unauth_endpoints = [
            ("GET List", 'GET', '/finance/supplier-payables/', {}),
            ("GET Edit JSON", 'GET', f'/finance/supplier-payables/{bill.pk}/edit/?format=json', {}),
            ("POST Item Create", 'POST', f'/finance/supplier-payables/{bill.pk}/items/create/', {'description': 'x'}),
            ("POST Item Delete", 'POST', f'/finance/supplier-payables/items/{item.pk}/delete/', {}),
            ("POST Bill Delete", 'POST', f'/finance/supplier-payables/{bill.pk}/delete/', {}),
        ]

        all_unauth_redirect_to_accounts = True
        for label, method, path, data in unauth_endpoints:
            if method == 'GET':
                resp = self.client.get(path)
            else:
                resp = self.client.post(path, data=data)

            is_redirect = (resp.status_code == 302)
            location = resp.get('Location', '')
            admin_free = '/admin/' not in location
            accounts_target = '/accounts/login' in location
            endpoint_ok = is_redirect and admin_free and accounts_target
            if not endpoint_ok:
                all_unauth_redirect_to_accounts = False
            self.record(f"4.1 Unauth {label}: redirects to /accounts/login/ (no /admin/)", endpoint_ok,
                        f"Status: {resp.status_code}, Target: {location}")

        # 4.2 Authenticated non-staff user
        self.client.force_login(self.worker_user)
        resp_list = self.client.get('/finance/supplier-payables/')
        list_ok = (resp_list.status_code == 200)
        self.record("4.2 Non-staff worker GET /finance/supplier-payables/ returns 200", list_ok,
                    f"Status: {resp_list.status_code}")

        html = resp_list.content.decode('utf-8')
        admin_links = re.findall(r'/admin/finance/[^\s"\'<>]*', html)
        zero_admin = (len(admin_links) == 0)
        self.record("4.3 Zero /admin/finance/ links in rendered supplier payables page", zero_admin,
                    f"Found {len(admin_links)} admin links: {admin_links}")

        # 4.4 Verify modal template markup
        has_modal_form = f"/finance/supplier-payables/' + addItem.bill_id + '/items/create/'" in html
        has_hidden_bill_input = '<input type="hidden" name="bill" :value="addItem.bill_id">' in html
        has_category_select = 'name="expense_category"' in html
        has_description_input = 'name="description"' in html
        has_quantity_input = 'name="quantity"' in html
        has_unit_cost_input = 'name="unit_cost"' in html

        modal_markup_ok = (
            has_modal_form and has_hidden_bill_input and
            has_category_select and has_description_input and
            has_quantity_input and has_unit_cost_input
        )
        self.record("4.4 Modal form markup contains hidden bill input and all required fields", modal_markup_ok,
                    f"Form action: {has_modal_form}, Hidden bill input: {has_hidden_bill_input}, Fields present: {has_category_select and has_description_input and has_quantity_input and has_unit_cost_input}")

    def run_all(self):
        print("================================================================================")
        print("STARTING ADVERSARIAL CHALLENGE SUITE: SUPPLIER PAYABLES WORKFLOWS")
        print("================================================================================")
        self.test_post_modal_payloads()
        self.test_invalid_payloads()
        self.test_recalculation_engine()
        self.test_locked_paid_bill_guards()
        self.test_auth_and_zero_admin_redirects()

        print("\n================================================================================")
        print("SUMMARY OF ADVERSARIAL CHALLENGE RESULTS")
        print("================================================================================")
        total = len(self.results)
        passed = sum(1 for r in self.results if r['passed'])
        failed = total - passed
        print(f"Total: {total} | Passed: {passed} | Failed: {failed}")
        for r in self.results:
            tag = "PASS" if r['passed'] else "FAIL"
            if not r['passed']:
                print(f"  [{tag}] {r['name']}: {r['details']}")
        return failed == 0


if __name__ == '__main__':
    tester = AdversarialSupplierPayablesTester()
    success = tester.run_all()
    sys.exit(0 if success else 1)
