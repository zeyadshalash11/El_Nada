"""
Empirical Adversarial Stress Test Suite for Operations & Master Data Standalone Frontend CRUD.
Author: teamwork_challenger
Focus:
- Edge cases, boundary values, extreme payloads
- Protected foreign key deletion handling
- Rapid consecutive batch mutations
- Verification that non-staff workers never experience 500 crashes
- Zero admin leakage under adversarial requests
"""

import datetime
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db.models import ProtectedError
from django.test import TestCase, Client as TestClient
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Branch
from apps.finance.models import (
    Client as OperatorClient,
    ContractSchedule,
    ContractScheduleItem,
    Project,
    Site,
    SiteCustodyFloat,
    Supplier,
    SupplierBill,
)
from apps.logistics_freight.models import Driver, Vehicle

User = get_user_model()


class AdversarialOperationsBase(TestCase):
    def setUp(self):
        super().setUp()
        self.client = TestClient()
        self.branch = Branch.objects.create(
            code='CAI-OPS-ADV',
            name='Cairo Operations Stress Test Hub',
            is_active=True,
        )
        self.worker = User.objects.create_user(
            username='challenger_worker',
            email='challenger@alnadaoil.com',
            password='SecurePass123!',
            role=User.Role.ACCOUNTANT,
            branch=self.branch,
            is_staff=False,
            is_superuser=False,
        )
        self.client.login(username='challenger_worker', password='SecurePass123!')

        # Baseline Client and Project
        self.operator_client = OperatorClient.objects.create(
            code='CLI-ADV-01',
            name='Adversarial Testing Petroleum Corp',
            contact_person='Stress Tester',
            default_currency='USD',
            payment_terms_days=30,
            is_active=True,
        )
        self.project = Project.objects.create(
            code='PRJ-ADV-01',
            name='Adversarial Deep Drilling Campaign',
            client=self.operator_client,
            branch=self.branch,
            start_date=timezone.now().date(),
            budget_usd=Decimal('100000.00'),
            status='ACTIVE',
        )
        self.contract = ContractSchedule.objects.create(
            schedule_number='SCH-ADV-01',
            contract_reference='AGR-ADV-TEST-01',
            client=self.operator_client,
            project=self.project,
            title='Adversarial Master Rate Schedule',
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 12, 31),
            ceiling_budget_usd=Decimal('500000.00'),
            is_active=True,
            created_by=self.worker,
        )
        self.schedule_item = ContractScheduleItem.objects.create(
            schedule=self.contract,
            item_code='ADV-TOOL-001',
            description='Stress Test Drill Pipe 5-inch',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('1200.00'),
            max_authorized_quantity=Decimal('100.00'),
            consumed_quantity=Decimal('10.00'),
            unit_of_measure='DAY',
            is_active=True,
        )

    def assert_never_500(self, response):
        """Invariant: Non-staff worker must NEVER encounter unhandled HTTP 500 error."""
        self.assertNotEqual(
            response.status_code, 500,
            f"Endpoint crashed with unhandled HTTP 500 Internal Server Error: {response}"
        )

    def assert_zero_admin_leak(self, response):
        """Invariant: Response must not leak admin URLs to non-staff worker."""
        if response.status_code in (301, 302, 303, 307, 308):
            redirect_url = getattr(response, 'url', '')
            self.assertFalse(redirect_url.startswith('/admin/'), f"Redirect leaked /admin/: {redirect_url}")
        if response.status_code == 200:
            content = response.content.decode('utf-8', errors='ignore')
            self.assertNotIn('href="/admin/', content)
            self.assertNotIn('action="/admin/', content)


class ContractScheduleAdversarialTests(AdversarialOperationsBase):
    """Stress-test contracts, rate schedules, and line items."""

    def test_create_contract_inverted_dates_returns_200(self):
        """Effective end date before start date must be rejected cleanly with HTTP 200."""
        url = reverse('core:operations_contract_create')
        payload = {
            'schedule_number': 'SCH-INV-DATE',
            'contract_reference': 'REF-INV',
            'client': self.operator_client.pk,
            'title': 'Inverted Date Contract',
            'start_date': '2026-12-31',
            'end_date': '2026-01-01',
            'ceiling_budget_usd': '10000.00',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assert_never_500(response)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ContractSchedule.objects.filter(schedule_number='SCH-INV-DATE').exists())

    def test_create_contract_negative_budget_returns_200(self):
        """Negative ceiling budget must return HTTP 200 validation error."""
        url = reverse('core:operations_contract_create')
        payload = {
            'schedule_number': 'SCH-NEG-BUD',
            'contract_reference': 'REF-NEG',
            'client': self.operator_client.pk,
            'title': 'Negative Budget Contract',
            'start_date': '2026-01-01',
            'end_date': '2026-12-31',
            'ceiling_budget_usd': '-50000.00',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assert_never_500(response)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ContractSchedule.objects.filter(schedule_number='SCH-NEG-BUD').exists())

    def test_create_contract_duplicate_schedule_number_case_insensitive(self):
        """Duplicate schedule number in lowercase must return HTTP 200 validation error."""
        url = reverse('core:operations_contract_create')
        payload = {
            'schedule_number': 'sch-adv-01',  # same as SCH-ADV-01
            'contract_reference': 'REF-DUP',
            'client': self.operator_client.pk,
            'title': 'Duplicate Schedule Contract',
            'start_date': '2026-01-01',
            'end_date': '2026-12-31',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assert_never_500(response)
        self.assertEqual(response.status_code, 200)

    def test_create_contract_schedule_item_duplicate_item_code(self):
        """Adding a duplicate item code to the same contract schedule gracefully returns error (200/302), never 500."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        payload = {
            'item_code': 'ADV-TOOL-001',  # Already exists on self.contract!
            'description': 'Duplicate Tool Code Submission',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1500.00',
            'max_authorized_quantity': '50.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        # Invariant check: view MUST gracefully return 200/302, NEVER crash with IntegrityError
        response = self.client.post(url, data=payload)
        self.assert_never_500(response)
        self.assertIn(response.status_code, (200, 302))
        self.assert_zero_admin_leak(response)
        content = response.content.decode('utf-8')
        self.assertTrue(
            "already registered for this schedule" in content or "ADV-TOOL-001" in content,
            f"Expected duplicate validation error message. Content: {content[:300]}"
        )
        self.assertEqual(
            ContractScheduleItem.objects.filter(schedule=self.contract, item_code='ADV-TOOL-001').count(),
            1
        )

    def test_edit_contract_schedule_item_duplicate_item_code(self):
        """Editing an existing item to duplicate another item code in the same contract."""
        item2 = ContractScheduleItem.objects.create(
            schedule=self.contract,
            item_code='ADV-TOOL-002',
            description='Second Tool',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('800.00'),
            max_authorized_quantity=Decimal('20.00'),
            consumed_quantity=Decimal('0.00'),
            unit_of_measure='DAY',
            is_active=True,
        )
        url = reverse('core:operations_contract_item_edit', kwargs={'pk': item2.pk})
        payload = {
            'item_code': 'ADV-TOOL-001',  # Duplicate of item 1!
            'description': 'Edited to duplicate item 1',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '800.00',
            'max_authorized_quantity': '20.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assert_never_500(response)
        self.assertIn(response.status_code, (200, 302))
        self.assert_zero_admin_leak(response)

    def test_create_contract_schedule_item_empty_and_invalid_fields(self):
        """Empty item code or invalid category must re-render form or redirect with error message, not 500."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        
        # 1. Empty item_code
        resp = self.client.post(url, data={
            'item_code': '',
            'description': 'No code',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '100.00',
            'max_authorized_quantity': '10.00',
        })
        self.assert_never_500(resp)
        self.assertIn(resp.status_code, (200, 302))

        # 2. Invalid service category
        resp = self.client.post(url, data={
            'item_code': 'ADV-BAD-CAT',
            'description': 'Bad category',
            'service_category': 'AEROSPACE_NAVIGATION',
            'agreed_unit_rate': '100.00',
            'max_authorized_quantity': '10.00',
        })
        self.assert_never_500(resp)
        self.assertIn(resp.status_code, (200, 302))

    def test_item_create_with_nonexistent_contract_pk_returns_404(self):
        """Creating an item with valid fields for non-existent contract ID must return 404."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': 999999})
        payload = {
            'item_code': 'ADV-GHOST-01',
            'description': 'Ghost Item',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '100.00',
            'max_authorized_quantity': '10.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assert_never_500(response)
        self.assertEqual(response.status_code, 404)


class ProtectedDeletionAdversarialTests(AdversarialOperationsBase):
    """Stress-test foreign key protection and deactivation fallbacks."""

    def test_site_deletion_with_protected_custody_float(self):
        """Site referenced by SiteCustodyFloat must not raise 500 ProtectedError."""
        site = Site.objects.create(
            code='STE-ADV-PROT',
            name='Offshore Rig Protective Test',
            client=self.operator_client,
            project=self.project,
            region='GULF_OF_SUEZ',
            is_offshore=True,
        )
        # Create dependent SiteCustodyFloat referencing site (on_delete=PROTECT)
        SiteCustodyFloat.objects.create(
            float_number='CST-ADV-001',
            custodian=self.worker,
            project=self.project,
            site=site,
            advance_amount=Decimal('5000.00'),
            advance_date=timezone.now().date(),
            currency='USD',
            status='ACTIVE',
        )
        url = reverse('core:operations_site_delete', kwargs={'pk': site.pk})
        response = self.client.post(url)
        self.assert_never_500(response)
        self.assertEqual(response.status_code, 302)
        self.assert_zero_admin_leak(response)
        # Verify site still exists in database
        self.assertTrue(Site.objects.filter(pk=site.pk).exists())

    def test_client_hard_delete_with_protected_project_deactivates(self):
        """Client with protected projects must catch ProtectedError and soft-delete."""
        url = reverse('core:operations_client_delete', kwargs={'pk': self.operator_client.pk})
        response = self.client.post(url, data={'action': 'hard_delete'})
        self.assert_never_500(response)
        self.assertEqual(response.status_code, 302)
        self.assert_zero_admin_leak(response)
        self.operator_client.refresh_from_db()
        self.assertTrue(OperatorClient.objects.filter(pk=self.operator_client.pk).exists())
        self.assertFalse(self.operator_client.is_active)

    def test_supplier_hard_delete_with_protected_bill_deactivates(self):
        """Supplier with protected AP bill must catch ProtectedError and soft-delete."""
        supplier = Supplier.objects.create(
            code='SUP-ADV-PROT',
            name='Protected Carrier Ltd',
            supplier_type='TRANSPORT_CARRIER',
            is_active=True,
        )
        # Create AP bill with on_delete=PROTECT
        SupplierBill.objects.create(
            bill_number='BIL-ADV-PROT-01',
            supplier=supplier,
            project=self.project,
            bill_date=timezone.now().date(),
            due_date=timezone.now().date(),
            currency='USD',
            status='DRAFT',
        )
        url = reverse('core:operations_supplier_delete', kwargs={'pk': supplier.pk})
        response = self.client.post(url, data={'action': 'hard_delete'})
        self.assert_never_500(response)
        self.assertEqual(response.status_code, 302)
        self.assert_zero_admin_leak(response)
        supplier.refresh_from_db()
        self.assertTrue(Supplier.objects.filter(pk=supplier.pk).exists())
        self.assertFalse(supplier.is_active)


class RapidConsecutiveLifecycleTests(AdversarialOperationsBase):
    """Stress-test rapid sequential creation, update, and deletion across entities."""

    def test_rapid_consecutive_supplier_crud_lifecycle(self):
        """Rapidly create 5 suppliers, edit all, soft-delete all, verify audit attribution."""
        create_url = reverse('core:operations_supplier_create')
        created_ids = []

        for i in range(5):
            code = f'SUP-RAPID-{i:02d}'
            payload = {
                'code': code,
                'name': f'Rapid Supplier Company {i}',
                'supplier_type': 'LOCAL_VENDOR',
                'contact_person': f'Vendor Lead {i}',
                'payment_terms_days': 15 + i,
                'is_active': True,
            }
            resp = self.client.post(create_url, data=payload)
            self.assert_never_500(resp)
            self.assertEqual(resp.status_code, 302)
            sup = Supplier.objects.get(code=code)
            self.assertEqual(sup.created_by, self.worker)
            created_ids.append(sup.pk)

        # Rapidly edit all 5
        for pk in created_ids:
            edit_url = reverse('core:operations_supplier_edit', kwargs={'pk': pk})
            sup = Supplier.objects.get(pk=pk)
            payload = {
                'code': sup.code,
                'name': f"{sup.name} [UPDATED]",
                'supplier_type': sup.supplier_type,
                'payment_terms_days': 45,
                'is_active': True,
            }
            resp = self.client.post(edit_url, data=payload)
            self.assert_never_500(resp)
            self.assertEqual(resp.status_code, 302)
            sup.refresh_from_db()
            self.assertIn('[UPDATED]', sup.name)
            self.assertEqual(sup.updated_by, self.worker)

        # Rapidly deactivate all 5
        for pk in created_ids:
            del_url = reverse('core:operations_supplier_delete', kwargs={'pk': pk})
            resp = self.client.post(del_url, data={'action': 'deactivate'})
            self.assert_never_500(resp)
            self.assertEqual(resp.status_code, 302)
            sup = Supplier.objects.get(pk=pk)
            self.assertFalse(sup.is_active)

    def test_rapid_consecutive_vehicle_and_driver_lifecycle(self):
        """Create driver, assign to 3 vehicles rapidly, edit and soft-delete."""
        driver = Driver.objects.create(
            name='Rapid Test Driver',
            phone='+20 10 9999 8888',
            is_active=True,
        )
        veh_create_url = reverse('core:operations_vehicle_create')
        veh_ids = []

        for i in range(3):
            plate = f'RAPID-TRK-{i}'
            payload = {
                'plate_number': plate,
                'vehicle_type': 'FLATBED',
                'carrier_company': 'Al Nada Logistics',
                'capacity': '60 Tons',
                'assigned_driver': driver.pk,
                'is_active': True,
            }
            resp = self.client.post(veh_create_url, data=payload)
            self.assert_never_500(resp)
            self.assertEqual(resp.status_code, 302)
            veh = Vehicle.objects.get(plate_number=plate)
            self.assertEqual(veh.assigned_driver, driver)
            self.assertEqual(veh.created_by, self.worker)
            veh_ids.append(veh.pk)

        # Soft delete driver
        del_driver_url = reverse('core:operations_driver_delete', kwargs={'pk': driver.pk})
        resp = self.client.post(del_driver_url, data={'action': 'deactivate'})
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 302)
        driver.refresh_from_db()
        self.assertFalse(driver.is_active)


class ExtremeInputBoundaryTests(AdversarialOperationsBase):
    """Stress-test extreme string lengths, Unicode, XSS vectors, and invalid choice keys."""

    def test_unicode_and_special_characters_handling(self):
        """Arabic strings and XSS vector payloads must be handled cleanly without 500."""
        # 1. Site with Arabic script and symbols
        site_url = reverse('core:operations_site_create')
        payload = {
            'code': 'STE-عقد-01',
            'name': 'منصة بترول خليج السويس البحرية #١',
            'client': self.operator_client.pk,
            'region': 'GULF_OF_SUEZ',
            'coordinates': '28°11\'00.0"N 33°22\'00.0"E',
            'is_offshore': True,
        }
        resp = self.client.post(site_url, data=payload)
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Site.objects.filter(code='STE-عقد-01').exists())

        # 2. Vehicle with Arabic plate
        veh_url = reverse('core:operations_vehicle_create')
        payload = {
            'plate_number': 'أ ب ج ٩٨٧٦',
            'vehicle_type': 'LOWBED_TRAILER',
            'carrier_company': '<script>alert("xss")</script>',
            'capacity': '100 Tons',
            'is_active': True,
        }
        resp = self.client.post(veh_url, data=payload)
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Vehicle.objects.filter(plate_number='أ ب ج ٩٨٧٦').exists())

    def test_invalid_choice_fields_return_200(self):
        """Invalid choice options must return HTTP 200 form error, never 500."""
        # Invalid supplier type
        sup_url = reverse('core:operations_supplier_create')
        resp = self.client.post(sup_url, data={
            'code': 'SUP-BAD-CHOICE',
            'name': 'Bad Supplier',
            'supplier_type': 'ASTRONAUT_AGENCY',
        })
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 200)

        # Invalid vehicle type
        veh_url = reverse('core:operations_vehicle_create')
        resp = self.client.post(veh_url, data={
            'plate_number': 'BAD-VTYPE',
            'vehicle_type': 'SPACESHIP',
        })
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 200)

        # Invalid client currency
        cli_url = reverse('core:operations_client_create')
        resp = self.client.post(cli_url, data={
            'code': 'CLI-BAD-CURR',
            'name': 'Bad Currency Client',
            'default_currency': 'BITCOIN',
        })
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 200)

        # Invalid site region
        site_url = reverse('core:operations_site_create')
        resp = self.client.post(site_url, data={
            'code': 'STE-BAD-REG',
            'name': 'Bad Region Rig',
            'region': 'MARS_COLONY',
        })
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 200)


class AjaxAndJsonModalsAdversarialTests(AdversarialOperationsBase):
    """Stress-test JSON format requests and AJAX submissions."""

    def test_ajax_form_validation_failure_returns_400_json(self):
        """Invalid AJAX POST submission must return HTTP 400 with JSON error dict."""
        url = reverse('core:operations_client_create')
        resp = self.client.post(
            url,
            data={'name': ''},  # missing required code, name, default_currency
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 400)
        data = resp.json()
        self.assertEqual(data.get('status'), 'error')
        self.assertIn('errors', data)

    def test_ajax_form_validation_success_returns_200_json(self):
        """Valid AJAX POST submission must return HTTP 200 with JSON success dict."""
        url = reverse('core:operations_client_create')
        resp = self.client.post(
            url,
            data={
                'code': 'CLI-AJAX-01',
                'name': 'Ajax Petroleum Ltd',
                'default_currency': 'USD',
                'payment_terms_days': 30,
                'is_active': True,
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assert_never_500(resp)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get('status'), 'ok')
        self.assertTrue(OperatorClient.objects.filter(code='CLI-AJAX-01').exists())
