"""
Automated Unit and Integration Test Suite for Operations & Master Data Standalone Frontend CRUD.
Covers:
- Base class with non-staff worker authentication and strict admin-redirect guardrails.
- Contracts & Rate Schedules CRUD (ContractSchedule + ContractScheduleItem).
- Suppliers & Vendors CRUD (Supplier).
- Drivers & Heavy Fleet CRUD (Driver + Vehicle).
- Petroleum Operators / Clients CRUD (Client).
- Field Concessions & Rig Sites CRUD (Site).
- Operations Data Entry Hub (zero admin links & backward compatibility).

Target App: apps.core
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
)
from apps.logistics_freight.models import Driver, Vehicle

User = get_user_model()


# ==============================================================================
# Shared Base Test Case
# ==============================================================================

class OperationsCRUDTestCaseBase(TestCase):
    """
    Base test case for dedicated Operations & Master Data frontend CRUD workflows.
    Enforces non-staff standard worker setup and provides strict assertions
    verifying zero admin redirects or hyperlinks.
    """

    def setUp(self):
        super().setUp()
        self.client = TestClient()

        # Operational Branch
        self.branch = Branch.objects.create(
            code='CAI-OPS-01',
            name='Cairo Operations & Free Zone Hub',
            phone='+20 2 2450 0000',
            is_active=True,
        )

        # Standard Field Worker (NOT staff, NOT superuser)
        self.worker = User.objects.create_user(
            username='ops_standard_worker',
            email='ops_worker@alnadaoil.com',
            password='WorkerPassword123!',
            role=User.Role.ACCOUNTANT,
            branch=self.branch,
            is_staff=False,
            is_superuser=False,
        )

        # Admin user for comparison and privilege boundary verification
        self.admin_user = User.objects.create_superuser(
            username='ops_sys_admin',
            email='admin@alnadaoil.com',
            password='AdminPassword123!',
        )

    def login_worker(self):
        """Helper to authenticate as the standard non-staff operations worker."""
        login_success = self.client.login(username='ops_standard_worker', password='WorkerPassword123!')
        self.assertTrue(login_success, "Standard worker failed to authenticate.")

    def login_admin(self):
        """Helper to authenticate as the system administrator."""
        login_success = self.client.login(username='ops_sys_admin', password='AdminPassword123!')
        self.assertTrue(login_success, "Admin user failed to authenticate.")

    def assert_no_admin_links_or_redirects(self, response):
        """
        Core Invariance Assertion:
        1. 3xx redirect targets must never start with or contain '/admin/'.
        2. 200 OK responses must contain zero 'href=\"/admin/' or 'action=\"/admin/' elements.
        """
        # Check 1: Redirect target validation
        if response.status_code in (301, 302, 303, 307, 308):
            redirect_url = getattr(response, 'url', '')
            self.assertFalse(
                redirect_url.startswith('/admin/'),
                f"Worker redirected to Django Admin URL: {redirect_url}"
            )
            self.assertNotIn(
                '/admin/',
                redirect_url,
                f"Worker redirect target contains '/admin/': {redirect_url}"
            )

        # Check 2: Rendered HTML content validation
        elif response.status_code == 200:
            content = response.content.decode('utf-8')
            self.assertNotIn('href="/admin/', content, "Rendered page contains forbidden href link pointing to Django Admin")
            self.assertNotIn("href='/admin/", content, "Rendered page contains forbidden href link pointing to Django Admin")
            self.assertNotIn('action="/admin/', content, "Rendered page contains forbidden form action pointing to Django Admin")
            self.assertNotIn("action='/admin/", content, "Rendered page contains forbidden form action pointing to Django Admin")


# ==============================================================================
# 1. Contracts & Rate Schedules CRUD Tests
# ==============================================================================

class OperationsContractsCRUDTest(OperationsCRUDTestCaseBase):
    """
    Tests for ContractSchedule and ContractScheduleItem standalone frontend CRUD.
    URL: /operations/contracts/
    """

    def setUp(self):
        super().setUp()
        self.operator = OperatorClient.objects.create(
            code='CLI-BP-01',
            name='BP Exploration Egypt',
            default_currency='USD',
            payment_terms_days=45,
            is_active=True,
            created_by=self.worker,
        )
        self.project = Project.objects.create(
            code='PRJ-WND-2026',
            name='West Nile Delta Gas Field Phase 3',
            client=self.operator,
            branch=self.branch,
            start_date=timezone.now().date(),
            status='ACTIVE',
            created_by=self.worker,
        )
        self.contract = ContractSchedule.objects.create(
            schedule_number='SCH-2026-BP-01',
            contract_reference='CNT-BP-EGY-2026-001',
            client=self.operator,
            project=self.project,
            title='Authorized Downhole Tubulars & Rental Schedule',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + datetime.timedelta(days=365),
            ceiling_budget_usd=Decimal('750000.00'),
            is_active=True,
            created_by=self.worker,
            updated_by=self.worker,
        )
        self.line_item = ContractScheduleItem.objects.create(
            schedule=self.contract,
            item_code='TOOL-DP-500',
            description='5-inch Heavy Drill Pipe Rental (S-135)',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('1250.00'),
            max_authorized_quantity=Decimal('100.00'),
            consumed_quantity=Decimal('10.00'),
            unit_of_measure='DAY',
            is_active=True,
        )

    def test_unauthenticated_access_redirects_to_login(self):
        """Unauthenticated GET on contracts redirects to /accounts/login/, never /admin/login/."""
        url = reverse('core:operations_contracts')
        response = self.client.get(url)
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        self.assert_no_admin_links_or_redirects(response)

    def test_get_contracts_list_authenticated_with_brand_elements(self):
        """Standard worker can view contracts list with brand badges and zero admin links."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_contracts'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'SCH-2026-BP-01')
        self.assertContains(response, 'BP Exploration Egypt')
        self.assertContains(response, 'Authorized Downhole Tubulars')
        # Brand styling & UI badge verification
        self.assertContains(response, 'oil-800')
        self.assert_no_admin_links_or_redirects(response)

    def test_get_contracts_search_filters_records(self):
        """Search query filters contract schedules by schedule number or title."""
        self.login_worker()
        # Matched search
        resp_match = self.client.get(f"{reverse('core:operations_contracts')}?q=SCH-2026-BP")
        self.assertEqual(resp_match.status_code, 200)
        self.assertContains(resp_match, 'SCH-2026-BP-01')

        # Unmatched search
        resp_nomatch = self.client.get(f"{reverse('core:operations_contracts')}?q=NONEXISTENT_SCHEDULE")
        self.assertEqual(resp_nomatch.status_code, 200)
        self.assertNotContains(resp_nomatch, 'SCH-2026-BP-01')

    def test_post_create_contract_schedule_success_sets_audit(self):
        """Standard worker creates a new contract schedule; created_by and updated_by are set."""
        self.login_worker()
        payload = {
            'schedule_number': 'SCH-2026-ENI-02',
            'contract_reference': 'CNT-ENI-ZOHR-002',
            'client': self.operator.pk,
            'project': self.project.pk,
            'title': 'Zohr Offshore Deepwater Surface Equipment Schedule',
            'start_date': str(timezone.now().date()),
            'end_date': str(timezone.now().date() + datetime.timedelta(days=180)),
            'ceiling_budget_usd': '450000.00',
            'is_active': True,
        }
        create_url = reverse('core:operations_contract_create')
        response = self.client.post(create_url, data=payload)
        self.assertRedirects(response, reverse('core:operations_contracts'))
        self.assert_no_admin_links_or_redirects(response)

        # Database verification
        new_cs = ContractSchedule.objects.get(schedule_number='SCH-2026-ENI-02')
        self.assertEqual(new_cs.title, 'Zohr Offshore Deepwater Surface Equipment Schedule')
        self.assertEqual(new_cs.created_by, self.worker)
        self.assertEqual(new_cs.updated_by, self.worker)
        self.assertTrue(new_cs.is_active)

    def test_post_create_contract_schedule_invalid_data_returns_200(self):
        """POST with duplicate schedule_number re-renders form with HTTP 200 and errors."""
        self.login_worker()
        duplicate_payload = {
            'schedule_number': 'SCH-2026-BP-01',  # Duplicate unique number
            'contract_reference': 'CNT-DUP-01',
            'client': self.operator.pk,
            'title': 'Duplicate Schedule Attempt',
            'start_date': str(timezone.now().date()),
            'end_date': str(timezone.now().date() + datetime.timedelta(days=100)),
        }
        create_url = reverse('core:operations_contract_create')
        response = self.client.post(create_url, data=duplicate_payload)
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)
        # Ensure database count has not increased
        self.assertEqual(ContractSchedule.objects.filter(schedule_number='SCH-2026-BP-01').count(), 1)

    def test_post_edit_contract_schedule_success_sets_audit(self):
        """Standard worker edits an existing contract schedule; updated_by is assigned."""
        self.login_worker()
        edit_url = reverse('core:operations_contract_edit', kwargs={'pk': self.contract.pk})
        update_payload = {
            'schedule_number': 'SCH-2026-BP-01',
            'contract_reference': 'CNT-BP-EGY-REVISED-2026',
            'client': self.operator.pk,
            'project': self.project.pk,
            'title': 'Authorized Downhole Tubulars (REVISED SCOPE)',
            'start_date': str(self.contract.start_date),
            'end_date': str(self.contract.end_date),
            'ceiling_budget_usd': '900000.00',
            'is_active': True,
        }
        response = self.client.post(edit_url, data=update_payload)
        self.assertRedirects(response, reverse('core:operations_contracts'))
        self.assert_no_admin_links_or_redirects(response)

        self.contract.refresh_from_db()
        self.assertEqual(self.contract.title, 'Authorized Downhole Tubulars (REVISED SCOPE)')
        self.assertEqual(self.contract.ceiling_budget_usd, Decimal('900000.00'))
        self.assertEqual(self.contract.updated_by, self.worker)

    def test_post_delete_contract_schedule_soft_deletes(self):
        """Standard worker deletes a contract schedule; sets is_active=False."""
        self.login_worker()
        delete_url = reverse('core:operations_contract_delete', kwargs={'pk': self.contract.pk})
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('core:operations_contracts'))
        self.assert_no_admin_links_or_redirects(response)

        self.contract.refresh_from_db()
        self.assertFalse(self.contract.is_active)

    def test_post_create_contract_schedule_item_success(self):
        """Standard worker adds a line item to a contract schedule."""
        self.login_worker()
        item_create_url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        item_payload = {
            'item_code': 'TOOL-HWDP-350',
            'description': '3.5-inch Heavy Weight Drill Pipe (Spiral)',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '850.00',
            'max_authorized_quantity': '50.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(item_create_url, data=item_payload)
        self.assertRedirects(response, reverse('core:operations_contracts'))
        self.assert_no_admin_links_or_redirects(response)

        self.assertTrue(ContractScheduleItem.objects.filter(schedule=self.contract, item_code='TOOL-HWDP-350').exists())

    def test_post_edit_contract_schedule_item_success(self):
        """Standard worker edits a contract schedule line item rate and quantity."""
        self.login_worker()
        item_edit_url = reverse('core:operations_contract_item_edit', kwargs={'pk': self.line_item.pk})
        item_payload = {
            'item_code': 'TOOL-DP-500',
            'description': '5-inch Heavy Drill Pipe Rental (Premium Tier)',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1350.00',
            'max_authorized_quantity': '120.00',
            'consumed_quantity': '10.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(item_edit_url, data=item_payload)
        self.assertRedirects(response, reverse('core:operations_contracts'))
        self.assert_no_admin_links_or_redirects(response)

        self.line_item.refresh_from_db()
        self.assertEqual(self.line_item.agreed_unit_rate, Decimal('1350.00'))
        self.assertEqual(self.line_item.max_authorized_quantity, Decimal('120.00'))

    def test_post_delete_contract_schedule_item_soft_deletes(self):
        """Standard worker deactivates a contract schedule line item."""
        self.login_worker()
        item_delete_url = reverse('core:operations_contract_item_delete', kwargs={'pk': self.line_item.pk})
        response = self.client.post(item_delete_url)
        self.assertRedirects(response, reverse('core:operations_contracts'))
        self.assert_no_admin_links_or_redirects(response)

        self.line_item.refresh_from_db()
        self.assertFalse(self.line_item.is_active)

    # --------------------------------------------------------------------------
    # ContractScheduleItem Regression Guards & Frontend Rendering Tests
    # --------------------------------------------------------------------------

    def test_post_create_contract_schedule_item_duplicate_code_returns_200_form_error(self):
        """
        Submitting an existing item_code on the same contract returns HTTP 200 with clear
        form validation error, NOT an unhandled HTTP 500 error.
        Regression guard for Defect 1.
        """
        self.login_worker()
        item_create_url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        
        # self.line_item has item_code='TOOL-DP-500'
        duplicate_payload = {
            'item_code': 'TOOL-DP-500',
            'description': 'Attempting duplicate tool code entry',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '950.00',
            'max_authorized_quantity': '50.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(item_create_url, data=duplicate_payload)

        # 1. Invariant: never crash with HTTP 500
        self.assertNotEqual(response.status_code, 500, "View crashed with unhandled HTTP 500 IntegrityError!")

        # 2. HTTP 200 form re-render assertion
        self.assertEqual(
            response.status_code, 200,
            f"Expected HTTP 200 re-rendering form errors, got status {response.status_code}"
        )

        # 3. Explicit error message assertion
        content = response.content.decode('utf-8')
        expected_msg = "Item code 'TOOL-DP-500' is already registered for this schedule."
        escaped_msg = "Item code &#x27;TOOL-DP-500&#x27; is already registered for this schedule."
        self.assertTrue(
            expected_msg in content or escaped_msg in content or "already registered for this schedule" in content,
            f"Expected error message '{expected_msg}' not found in rendered content."
        )

        # 4. Zero admin link leakage
        self.assert_no_admin_links_or_redirects(response)

        # 5. Database state guard: item count must NOT increase
        self.assertEqual(
            ContractScheduleItem.objects.filter(schedule=self.contract, item_code='TOOL-DP-500').count(),
            1,
            "Duplicate item was mistakenly saved to the database!"
        )

    def test_post_create_contract_schedule_item_duplicate_code_case_insensitive(self):
        """
        Submitting a case-variant existing item_code (e.g. 'tool-dp-500') returns HTTP 200
        with validation error.
        """
        self.login_worker()
        item_create_url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        duplicate_payload = {
            'item_code': 'tool-dp-500',  # Lowercase variant of 'TOOL-DP-500'
            'description': 'Attempting lowercase duplicate tool code',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '950.00',
            'max_authorized_quantity': '50.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(item_create_url, data=duplicate_payload)
        self.assertNotEqual(response.status_code, 500)
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertTrue(
            "already registered for this schedule" in content or "TOOL-DP-500" in content,
            "Expected duplicate validation error on case-insensitive match."
        )
        self.assertEqual(
            ContractScheduleItem.objects.filter(schedule=self.contract, item_code__iexact='tool-dp-500').count(),
            1
        )

    def test_post_create_contract_schedule_item_same_code_different_contract_succeeds(self):
        """
        Submitting the same item_code to a DIFFERENT contract schedule succeeds,
        confirming unique_together is correctly scoped to (schedule, item_code).
        """
        self.login_worker()
        contract2 = ContractSchedule.objects.create(
            schedule_number='SCH-2026-ENI-99',
            contract_reference='CNT-ENI-99',
            client=self.operator,
            title='Second Contract Schedule',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + datetime.timedelta(days=180),
            created_by=self.worker,
            is_active=True,
        )
        item_create_url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': contract2.pk})
        payload = {
            'item_code': 'TOOL-DP-500',  # Same item code as on self.contract!
            'description': 'Identical tool code under separate contract schedule',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1400.00',
            'max_authorized_quantity': '30.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(item_create_url, data=payload)
        self.assertRedirects(response, reverse('core:operations_contracts'))
        self.assert_no_admin_links_or_redirects(response)

        # Verify exists under contract2
        self.assertTrue(
            ContractScheduleItem.objects.filter(schedule=contract2, item_code='TOOL-DP-500').exists()
        )
        # Verify still exists under self.contract
        self.assertTrue(
            ContractScheduleItem.objects.filter(schedule=self.contract, item_code='TOOL-DP-500').exists()
        )

    def test_get_contracts_page_renders_schedule_item_lines(self):
        """
        Contracts page renders associated ContractScheduleItem rows with item details
        (item_code, description, category, unit rate, UOM).
        Regression guard for Defect 2.
        """
        self.login_worker()
        response = self.client.get(reverse('core:operations_contracts'))
        self.assertEqual(response.status_code, 200)

        # 1. Assert Contract Schedule details are rendered
        self.assertContains(response, self.contract.schedule_number)

        # 2. Assert Contract Schedule Item line details are rendered
        self.assertContains(response, 'TOOL-DP-500')
        self.assertContains(response, '5-inch Heavy Drill Pipe Rental (S-135)')
        self.assertContains(response, 'DRILLING_TOOL')
        self.assertContains(response, 'DAY')
        content = response.content.decode('utf-8')
        self.assertTrue(
            '1,250' in content or '1250' in content,
            "Line item unit rate not rendered in table"
        )

        # 3. Assert zero admin links
        self.assert_no_admin_links_or_redirects(response)

    def test_get_contracts_page_renders_schedule_item_modals_and_actions(self):
        """
        Contracts page renders modal triggers and Alpine.js modal containers for
        adding, editing, and deleting ContractScheduleItem records directly on the frontend.
        Regression guard for Defect 2 and Acceptance Criteria AC 37.
        """
        self.login_worker()
        response = self.client.get(reverse('core:operations_contracts'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # 1. Assert Add Scope Item action / trigger exists
        self.assertTrue(
            'Add Scope Item' in content or '+ Add Scope Item' in content or 'addScopeItemModal' in content or 'addItemModalOpen' in content,
            "Frontend lacks '+ Add Scope Item' action trigger or modal state"
        )

        # 2. Assert Edit Scope Item action / trigger exists
        self.assertTrue(
            'editItem' in content or 'openEditItem' in content or 'editItemModalOpen' in content or 'Edit Item' in content,
            "Frontend lacks Edit Scope Item action trigger or modal state"
        )

        # 3. Assert Delete Scope Item action / trigger exists
        self.assertTrue(
            'deleteItem' in content or 'openDeleteItem' in content or 'deleteItemModalOpen' in content or 'Delete Item' in content,
            "Frontend lacks Delete Scope Item action trigger or modal state"
        )

        # 4. Assert Add Item Form endpoint markup is wired
        item_create_url_pattern = f"/operations/contracts/{self.contract.pk}/items/create/"
        self.assertTrue(
            item_create_url_pattern in content or 'operations_contract_item_create' in content or '/items/create/' in content,
            "Frontend modal does not target item create URL endpoint"
        )

        # 5. Assert CSRF token exists
        self.assertContains(response, 'csrfmiddlewaretoken')

        # 6. Assert zero admin leaks
        self.assert_no_admin_links_or_redirects(response)

    def test_get_contracts_page_contract_with_zero_items_renders_cleanly(self):
        """
        Contracts with zero scope items render empty state or add action cleanly
        without template syntax errors or broken table structure.
        """
        self.login_worker()
        ContractSchedule.objects.create(
            schedule_number='SCH-2026-EMPTY-01',
            contract_reference='CNT-EMPTY-001',
            client=self.operator,
            title='Empty Contract Schedule with Zero Scope Items',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + datetime.timedelta(days=90),
            created_by=self.worker,
            is_active=True,
        )
        response = self.client.get(reverse('core:operations_contracts'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'SCH-2026-EMPTY-01')
        self.assert_no_admin_links_or_redirects(response)

    def test_zero_admin_links_across_contracts_pages(self):
        """Rendered contracts page contains zero /admin/ links."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_contracts'))
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)


# ==============================================================================
# 2. Suppliers & Vendors CRUD Tests
# ==============================================================================

class OperationsSuppliersCRUDTest(OperationsCRUDTestCaseBase):
    """
    Tests for Supplier standalone frontend CRUD.
    URL: /operations/suppliers/
    """

    def setUp(self):
        super().setUp()
        self.supplier = Supplier.objects.create(
            code='SUP-VAL-01',
            name='Vallourec Oil & Gas France',
            supplier_type='MANUFACTURER',
            contact_person='Jean-Luc Picard',
            email='jean.picard@vallourec.com',
            phone='+33 1 4909 3000',
            tax_id='FR-VAT-99887766',
            payment_terms_days=60,
            is_active=True,
            created_by=self.worker,
            updated_by=self.worker,
        )

    def test_unauthenticated_access_redirects_to_login(self):
        """Unauthenticated GET on suppliers redirects to /accounts/login/."""
        url = reverse('core:operations_suppliers')
        response = self.client.get(url)
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        self.assert_no_admin_links_or_redirects(response)

    def test_get_suppliers_list_authenticated_with_brand_elements(self):
        """Standard worker can view suppliers list with brand elements."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_suppliers'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'SUP-VAL-01')
        self.assertContains(response, 'Vallourec Oil &amp; Gas France')
        self.assertContains(response, 'Jean-Luc Picard')
        self.assert_no_admin_links_or_redirects(response)

    def test_get_suppliers_search_filters_records(self):
        """Search query filters suppliers by code, name, or contact person."""
        self.login_worker()
        resp_match = self.client.get(f"{reverse('core:operations_suppliers')}?q=Vallourec")
        self.assertEqual(resp_match.status_code, 200)
        self.assertContains(resp_match, 'SUP-VAL-01')

        resp_nomatch = self.client.get(f"{reverse('core:operations_suppliers')}?q=UnknownSupplier")
        self.assertEqual(resp_nomatch.status_code, 200)
        self.assertNotContains(resp_nomatch, 'SUP-VAL-01')

    def test_post_create_supplier_success_sets_audit(self):
        """Standard worker creates a new supplier; audit fields are recorded."""
        self.login_worker()
        payload = {
            'code': 'SUP-SLB-01',
            'name': 'Schlumberger Technical Services',
            'supplier_type': 'SERVICE_CONTRACTOR',
            'contact_person': 'Hany Mansour',
            'email': 'hmansour@slb.com',
            'phone': '+20 100 123 4567',
            'tax_id': 'EG-TAX-100200',
            'payment_terms_days': 45,
            'is_active': True,
        }
        create_url = reverse('core:operations_supplier_create')
        response = self.client.post(create_url, data=payload)
        self.assertRedirects(response, reverse('core:operations_suppliers'))
        self.assert_no_admin_links_or_redirects(response)

        new_sup = Supplier.objects.get(code='SUP-SLB-01')
        self.assertEqual(new_sup.name, 'Schlumberger Technical Services')
        self.assertEqual(new_sup.created_by, self.worker)
        self.assertEqual(new_sup.updated_by, self.worker)

    def test_post_create_supplier_invalid_data_returns_200(self):
        """POST with duplicate code re-renders with HTTP 200 and validation error."""
        self.login_worker()
        payload = {
            'code': 'SUP-VAL-01',  # Duplicate code
            'name': 'Duplicate Supplier Corp',
            'supplier_type': 'LOCAL_VENDOR',
        }
        create_url = reverse('core:operations_supplier_create')
        response = self.client.post(create_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)
        self.assertEqual(Supplier.objects.filter(code='SUP-VAL-01').count(), 1)

    def test_post_edit_supplier_success_sets_audit(self):
        """Standard worker updates an existing supplier; updated_by is assigned."""
        self.login_worker()
        edit_url = reverse('core:operations_supplier_edit', kwargs={'pk': self.supplier.pk})
        update_payload = {
            'code': 'SUP-VAL-01',
            'name': 'Vallourec Middle East Tubulars',
            'supplier_type': 'MANUFACTURER',
            'contact_person': 'Jean-Luc Picard - Regional Director',
            'email': 'jean.picard@vallourec.com',
            'phone': '+33 1 4909 3000',
            'tax_id': 'FR-VAT-99887766',
            'payment_terms_days': 90,
            'is_active': True,
        }
        response = self.client.post(edit_url, data=update_payload)
        self.assertRedirects(response, reverse('core:operations_suppliers'))
        self.assert_no_admin_links_or_redirects(response)

        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.name, 'Vallourec Middle East Tubulars')
        self.assertEqual(self.supplier.payment_terms_days, 90)
        self.assertEqual(self.supplier.updated_by, self.worker)

    def test_post_delete_supplier_soft_deletes(self):
        """Standard worker deactivates a supplier record."""
        self.login_worker()
        delete_url = reverse('core:operations_supplier_delete', kwargs={'pk': self.supplier.pk})
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('core:operations_suppliers'))
        self.assert_no_admin_links_or_redirects(response)

        self.supplier.refresh_from_db()
        self.assertFalse(self.supplier.is_active)

    def test_zero_admin_links_in_suppliers_html(self):
        """Rendered suppliers page contains zero /admin/ links."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_suppliers'))
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)


# ==============================================================================
# 3. Drivers & Heavy Fleet CRUD Tests
# ==============================================================================

class OperationsDriversAndVehiclesCRUDTest(OperationsCRUDTestCaseBase):
    """
    Tests for Driver and Vehicle standalone frontend CRUD.
    URL: /operations/drivers/
    """

    def setUp(self):
        super().setUp()
        self.driver = Driver.objects.create(
            name='Mahmoud El-Sayed',
            phone='+20 111 222 3333',
            national_id='29001011234567',
            license_number='DL-CAI-998877',
            carrier_company='Al Nada Transport Fleet',
            is_active=True,
            notes='Certified hazardous cargo driver',
            created_by=self.worker,
            updated_by=self.worker,
        )
        self.vehicle = Vehicle.objects.create(
            plate_number='TRK-9821-CAI',
            vehicle_type=Vehicle.VehicleType.FLATBED,
            carrier_company='Al Nada Transport Fleet',
            capacity='45 Tons',
            assigned_driver=self.driver,
            is_active=True,
            notes='Lowbed heavy transport trailer',
            created_by=self.worker,
            updated_by=self.worker,
        )

    def test_unauthenticated_access_redirects_to_login(self):
        """Unauthenticated GET on drivers & vehicles redirects to /accounts/login/."""
        url = reverse('core:operations_drivers')
        response = self.client.get(url)
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        self.assert_no_admin_links_or_redirects(response)

    def test_get_drivers_and_vehicles_list_authenticated_with_brand_elements(self):
        """Standard worker can view drivers and vehicles on the unified fleet page."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_drivers'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mahmoud El-Sayed')
        self.assertContains(response, 'TRK-9821-CAI')
        self.assertContains(response, '45 Tons')
        self.assert_no_admin_links_or_redirects(response)

    def test_get_drivers_and_vehicles_search_filters_records(self):
        """Search query filters both drivers and vehicles."""
        self.login_worker()
        # Search by driver name
        resp_driver = self.client.get(f"{reverse('core:operations_drivers')}?q=Mahmoud")
        self.assertEqual(resp_driver.status_code, 200)
        self.assertContains(resp_driver, 'Mahmoud El-Sayed')

        # Search by vehicle plate
        resp_plate = self.client.get(f"{reverse('core:operations_drivers')}?q=TRK-9821")
        self.assertEqual(resp_plate.status_code, 200)
        self.assertContains(resp_plate, 'TRK-9821-CAI')

        # Search with no match
        resp_none = self.client.get(f"{reverse('core:operations_drivers')}?q=GhostTruck999")
        self.assertEqual(resp_none.status_code, 200)
        self.assertNotContains(resp_none, 'TRK-9821-CAI')

    def test_post_create_driver_success_sets_audit(self):
        """Standard worker creates a new driver; audit fields are set."""
        self.login_worker()
        payload = {
            'name': 'Tarek Mostafa',
            'phone': '+20 115 444 7777',
            'national_id': '29505051234567',
            'license_number': 'DL-ALX-554433',
            'carrier_company': 'PetroHaul Fleet Services',
            'is_active': True,
            'notes': 'Experienced in Western Desert oilfield routes',
        }
        create_url = reverse('core:operations_driver_create')
        response = self.client.post(create_url, data=payload)
        self.assertRedirects(response, reverse('core:operations_drivers'))
        self.assert_no_admin_links_or_redirects(response)

        new_driver = Driver.objects.get(name='Tarek Mostafa')
        self.assertEqual(new_driver.carrier_company, 'PetroHaul Fleet Services')
        self.assertEqual(new_driver.created_by, self.worker)
        self.assertEqual(new_driver.updated_by, self.worker)

    def test_post_create_driver_invalid_data_returns_200(self):
        """POST driver with missing name re-renders form with HTTP 200."""
        self.login_worker()
        payload = {
            'name': '',  # Required field empty
            'phone': '+20 100 000 0000',
        }
        create_url = reverse('core:operations_driver_create')
        response = self.client.post(create_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)

    def test_post_edit_driver_success_sets_audit(self):
        """Standard worker edits an existing driver; updated_by is assigned."""
        self.login_worker()
        edit_url = reverse('core:operations_driver_edit', kwargs={'pk': self.driver.pk})
        update_payload = {
            'name': 'Mahmoud El-Sayed (Lead Driver)',
            'phone': '+20 111 999 8888',
            'national_id': self.driver.national_id,
            'license_number': self.driver.license_number,
            'carrier_company': 'Al Nada Transport Fleet',
            'is_active': True,
            'notes': 'Promoted to Lead Convoy Captain',
        }
        response = self.client.post(edit_url, data=update_payload)
        self.assertRedirects(response, reverse('core:operations_drivers'))
        self.assert_no_admin_links_or_redirects(response)

        self.driver.refresh_from_db()
        self.assertEqual(self.driver.name, 'Mahmoud El-Sayed (Lead Driver)')
        self.assertEqual(self.driver.phone, '+20 111 999 8888')
        self.assertEqual(self.driver.updated_by, self.worker)

    def test_post_delete_driver_soft_deletes(self):
        """Standard worker deactivates a driver."""
        self.login_worker()
        delete_url = reverse('core:operations_driver_delete', kwargs={'pk': self.driver.pk})
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('core:operations_drivers'))
        self.assert_no_admin_links_or_redirects(response)

        self.driver.refresh_from_db()
        self.assertFalse(self.driver.is_active)

    def test_post_create_vehicle_success_sets_audit(self):
        """Standard worker creates a new vehicle; audit fields are set."""
        self.login_worker()
        payload = {
            'plate_number': 'TNK-4512-SUZ',
            'vehicle_type': Vehicle.VehicleType.CRUDE_OIL_TANKER,
            'carrier_company': 'Al Nada Transport Fleet',
            'capacity': '70 BBL',
            'assigned_driver': self.driver.pk,
            'is_active': True,
            'notes': 'Certified crude tanker for Ras Gharib route',
        }
        create_url = reverse('core:operations_vehicle_create')
        response = self.client.post(create_url, data=payload)
        self.assertRedirects(response, reverse('core:operations_drivers'))
        self.assert_no_admin_links_or_redirects(response)

        new_veh = Vehicle.objects.get(plate_number='TNK-4512-SUZ')
        self.assertEqual(new_veh.vehicle_type, Vehicle.VehicleType.CRUDE_OIL_TANKER)
        self.assertEqual(new_veh.created_by, self.worker)
        self.assertEqual(new_veh.updated_by, self.worker)

    def test_post_create_vehicle_duplicate_plate_returns_200(self):
        """POST vehicle with existing plate returns HTTP 200 and validation error."""
        self.login_worker()
        payload = {
            'plate_number': 'TRK-9821-CAI',  # Duplicate plate
            'vehicle_type': Vehicle.VehicleType.FLATBED,
        }
        create_url = reverse('core:operations_vehicle_create')
        response = self.client.post(create_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)
        self.assertEqual(Vehicle.objects.filter(plate_number='TRK-9821-CAI').count(), 1)

    def test_post_edit_vehicle_success_sets_audit(self):
        """Standard worker edits a vehicle; updated_by is assigned."""
        self.login_worker()
        edit_url = reverse('core:operations_vehicle_edit', kwargs={'pk': self.vehicle.pk})
        update_payload = {
            'plate_number': 'TRK-9821-CAI',
            'vehicle_type': Vehicle.VehicleType.LOWBED_TRAILER,
            'carrier_company': 'Al Nada Transport Fleet',
            'capacity': '60 Tons (Upgraded Axles)',
            'assigned_driver': self.driver.pk,
            'is_active': True,
            'notes': 'Axles upgraded for heavy drilling rig moves',
        }
        response = self.client.post(edit_url, data=update_payload)
        self.assertRedirects(response, reverse('core:operations_drivers'))
        self.assert_no_admin_links_or_redirects(response)

        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.vehicle_type, Vehicle.VehicleType.LOWBED_TRAILER)
        self.assertEqual(self.vehicle.capacity, '60 Tons (Upgraded Axles)')
        self.assertEqual(self.vehicle.updated_by, self.worker)

    def test_post_delete_vehicle_soft_deletes(self):
        """Standard worker deactivates a vehicle."""
        self.login_worker()
        delete_url = reverse('core:operations_vehicle_delete', kwargs={'pk': self.vehicle.pk})
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('core:operations_drivers'))
        self.assert_no_admin_links_or_redirects(response)

        self.vehicle.refresh_from_db()
        self.assertFalse(self.vehicle.is_active)

    def test_zero_admin_links_in_drivers_and_vehicles_html(self):
        """Rendered drivers page contains zero /admin/ links."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_drivers'))
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)


# ==============================================================================
# 4. Petroleum Operators / Clients CRUD Tests
# ==============================================================================

class OperationsClientsCRUDTest(OperationsCRUDTestCaseBase):
    """
    Tests for Client standalone frontend CRUD.
    URL: /operations/clients/
    """

    def setUp(self):
        super().setUp()
        self.operator = OperatorClient.objects.create(
            code='CLI-AGIBA-01',
            name='Agiba Petroleum Company',
            contact_person='Eng. Tamer Refaat',
            email='tamer.refaat@agiba.com',
            phone='+20 2 2700 1122',
            billing_address='New Maadi, Sector 4, Cairo, Egypt',
            tax_id='EG-TAX-112233',
            default_currency='USD',
            payment_terms_days=60,
            is_active=True,
            created_by=self.worker,
            updated_by=self.worker,
        )

    def test_unauthenticated_access_redirects_to_login(self):
        """Unauthenticated GET on clients redirects to /accounts/login/."""
        url = reverse('core:operations_clients')
        response = self.client.get(url)
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        self.assert_no_admin_links_or_redirects(response)

    def test_get_clients_list_authenticated_with_brand_elements(self):
        """Standard worker can view clients list with brand badges."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_clients'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CLI-AGIBA-01')
        self.assertContains(response, 'Agiba Petroleum Company')
        self.assertContains(response, 'Eng. Tamer Refaat')
        self.assert_no_admin_links_or_redirects(response)

    def test_get_clients_search_filters_records(self):
        """Search query filters clients by code, name, or contact person."""
        self.login_worker()
        resp_match = self.client.get(f"{reverse('core:operations_clients')}?q=Agiba")
        self.assertEqual(resp_match.status_code, 200)
        self.assertContains(resp_match, 'CLI-AGIBA-01')

        resp_nomatch = self.client.get(f"{reverse('core:operations_clients')}?q=NonExistentOperator")
        self.assertEqual(resp_nomatch.status_code, 200)
        self.assertNotContains(resp_nomatch, 'CLI-AGIBA-01')

    def test_post_create_client_success_sets_audit(self):
        """Standard worker creates a new client; audit fields are set."""
        self.login_worker()
        payload = {
            'code': 'CLI-BAPETCO-01',
            'name': 'Badr Petroleum Company (BAPETCO)',
            'contact_person': 'Khaled Nour',
            'email': 'khaled.nour@bapetco.sim',
            'phone': '+20 2 2456 7890',
            'billing_address': 'Nasr City, Cairo',
            'tax_id': 'EG-TAX-334455',
            'default_currency': 'USD',
            'payment_terms_days': 45,
            'is_active': True,
        }
        create_url = reverse('core:operations_client_create')
        response = self.client.post(create_url, data=payload)
        self.assertRedirects(response, reverse('core:operations_clients'))
        self.assert_no_admin_links_or_redirects(response)

        new_cli = OperatorClient.objects.get(code='CLI-BAPETCO-01')
        self.assertEqual(new_cli.name, 'Badr Petroleum Company (BAPETCO)')
        self.assertEqual(new_cli.created_by, self.worker)
        self.assertEqual(new_cli.updated_by, self.worker)

    def test_post_create_client_duplicate_code_returns_200(self):
        """POST client with duplicate code returns HTTP 200 and validation error."""
        self.login_worker()
        payload = {
            'code': 'CLI-AGIBA-01',  # Duplicate code
            'name': 'Duplicate Agiba Corp',
        }
        create_url = reverse('core:operations_client_create')
        response = self.client.post(create_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)
        self.assertEqual(OperatorClient.objects.filter(code='CLI-AGIBA-01').count(), 1)

    def test_post_edit_client_success_sets_audit(self):
        """Standard worker edits an existing client; updated_by is assigned."""
        self.login_worker()
        edit_url = reverse('core:operations_client_edit', kwargs={'pk': self.operator.pk})
        update_payload = {
            'code': 'CLI-AGIBA-01',
            'name': 'Agiba Petroleum Operating Company',
            'contact_person': 'Eng. Tamer Refaat - General Manager',
            'email': 'tamer.refaat@agiba.com',
            'phone': '+20 2 2700 1122',
            'billing_address': 'New Maadi, Sector 4, Cairo, Egypt',
            'tax_id': 'EG-TAX-112233',
            'default_currency': 'USD',
            'payment_terms_days': 90,
            'is_active': True,
        }
        response = self.client.post(edit_url, data=update_payload)
        self.assertRedirects(response, reverse('core:operations_clients'))
        self.assert_no_admin_links_or_redirects(response)

        self.operator.refresh_from_db()
        self.assertEqual(self.operator.name, 'Agiba Petroleum Operating Company')
        self.assertEqual(self.operator.contact_person, 'Eng. Tamer Refaat - General Manager')
        self.assertEqual(self.operator.payment_terms_days, 90)
        self.assertEqual(self.operator.updated_by, self.worker)

    def test_post_delete_client_soft_deletes(self):
        """Standard worker deactivates a client."""
        self.login_worker()
        delete_url = reverse('core:operations_client_delete', kwargs={'pk': self.operator.pk})
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('core:operations_clients'))
        self.assert_no_admin_links_or_redirects(response)

        self.operator.refresh_from_db()
        self.assertFalse(self.operator.is_active)

    def test_zero_admin_links_in_clients_html(self):
        """Rendered clients page contains zero /admin/ links."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_clients'))
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)


# ==============================================================================
# 5. Field Concessions & Rig Sites CRUD Tests
# ==============================================================================

class OperationsSitesCRUDTest(OperationsCRUDTestCaseBase):
    """
    Tests for Site standalone frontend CRUD.
    URL: /operations/sites/
    """

    def setUp(self):
        super().setUp()
        self.operator = OperatorClient.objects.create(
            code='CLI-GUPCO-01',
            name='Gulf of Suez Petroleum Company',
            default_currency='USD',
            is_active=True,
            created_by=self.worker,
        )
        self.project = Project.objects.create(
            code='PRJ-MORGAN-2026',
            name='Morgan Field Offshore Development',
            client=self.operator,
            branch=self.branch,
            start_date=timezone.now().date(),
            created_by=self.worker,
        )
        self.site = Site.objects.create(
            code='STE-MRG-101',
            name='Morgan Marine Rig Platform 101',
            project=self.project,
            client=self.operator,
            region='GULF_OF_SUEZ',
            coordinates='28.1833, 33.3667',
            is_offshore=True,
            created_by=self.worker,
            updated_by=self.worker,
        )

    def test_unauthenticated_access_redirects_to_login(self):
        """Unauthenticated GET on sites redirects to /accounts/login/."""
        url = reverse('core:operations_sites')
        response = self.client.get(url)
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        self.assert_no_admin_links_or_redirects(response)

    def test_get_sites_list_authenticated_with_brand_elements(self):
        """Standard worker can view sites list with brand badges."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_sites'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'STE-MRG-101')
        self.assertContains(response, 'Morgan Marine Rig Platform 101')
        self.assertContains(response, 'Gulf of Suez')
        self.assert_no_admin_links_or_redirects(response)

    def test_get_sites_search_filters_records(self):
        """Search query filters sites by code, name, or region."""
        self.login_worker()
        resp_match = self.client.get(f"{reverse('core:operations_sites')}?q=Platform 101")
        self.assertEqual(resp_match.status_code, 200)
        self.assertContains(resp_match, 'STE-MRG-101')

        resp_nomatch = self.client.get(f"{reverse('core:operations_sites')}?q=DeepSahara")
        self.assertEqual(resp_nomatch.status_code, 200)
        self.assertNotContains(resp_nomatch, 'STE-MRG-101')

    def test_post_create_site_success_sets_audit(self):
        """Standard worker creates a new site; audit fields are set."""
        self.login_worker()
        payload = {
            'code': 'STE-WD-BED-3',
            'name': 'Badr El Din Concession Well #3',
            'project': self.project.pk,
            'client': self.operator.pk,
            'region': 'WESTERN_DESERT',
            'coordinates': '29.5000, 27.8000',
            'is_offshore': False,
        }
        create_url = reverse('core:operations_site_create')
        response = self.client.post(create_url, data=payload)
        self.assertRedirects(response, reverse('core:operations_sites'))
        self.assert_no_admin_links_or_redirects(response)

        new_site = Site.objects.get(code='STE-WD-BED-3')
        self.assertEqual(new_site.name, 'Badr El Din Concession Well #3')
        self.assertEqual(new_site.region, 'WESTERN_DESERT')
        self.assertEqual(new_site.created_by, self.worker)
        self.assertEqual(new_site.updated_by, self.worker)

    def test_post_create_site_missing_fields_returns_200(self):
        """POST site with missing name returns HTTP 200 and validation error."""
        self.login_worker()
        payload = {
            'code': 'STE-ERR-01',
            'name': '',  # Missing required name
            'region': 'WESTERN_DESERT',
        }
        create_url = reverse('core:operations_site_create')
        response = self.client.post(create_url, data=payload)
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)
        self.assertFalse(Site.objects.filter(code='STE-ERR-01').exists())

    def test_post_edit_site_success_sets_audit(self):
        """Standard worker edits a site; updated_by is assigned."""
        self.login_worker()
        edit_url = reverse('core:operations_site_edit', kwargs={'pk': self.site.pk})
        update_payload = {
            'code': 'STE-MRG-101',
            'name': 'Morgan Marine Rig Platform 101 - Upgraded',
            'project': self.project.pk,
            'client': self.operator.pk,
            'region': 'GULF_OF_SUEZ',
            'coordinates': '28.1833, 33.3667',
            'is_offshore': True,
        }
        response = self.client.post(edit_url, data=update_payload)
        self.assertRedirects(response, reverse('core:operations_sites'))
        self.assert_no_admin_links_or_redirects(response)

        self.site.refresh_from_db()
        self.assertEqual(self.site.name, 'Morgan Marine Rig Platform 101 - Upgraded')
        self.assertEqual(self.site.updated_by, self.worker)

    def test_post_delete_site_hard_deletes_when_unreferenced(self):
        """Standard worker deletes an unreferenced site; record is removed."""
        self.login_worker()
        unreferenced_site = Site.objects.create(
            code='STE-TEMP-DELETE',
            name='Temporary Exploratory Pad',
            region='WESTERN_DESERT',
            created_by=self.worker,
        )
        delete_url = reverse('core:operations_site_delete', kwargs={'pk': unreferenced_site.pk})
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('core:operations_sites'))
        self.assert_no_admin_links_or_redirects(response)
        self.assertFalse(Site.objects.filter(pk=unreferenced_site.pk).exists())

    def test_post_delete_site_handles_protected_error_gracefully(self):
        """Deleting a site referenced by a SiteCustodyFloat redirects gracefully with message, not 500."""
        self.login_worker()
        # Create inbound PROTECT relation
        SiteCustodyFloat.objects.create(
            float_number='CST-2026-TEST-01',
            custodian=self.worker,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('5000.00'),
            advance_date=timezone.now().date(),
            currency='USD',
            created_by=self.worker,
        )
        delete_url = reverse('core:operations_site_delete', kwargs={'pk': self.site.pk})
        # Must catch ProtectedError gracefully and return a 302 redirect with user-friendly error
        response = self.client.post(delete_url)
        self.assertRedirects(response, reverse('core:operations_sites'))
        self.assert_no_admin_links_or_redirects(response)
        # Verify site still exists in database
        self.assertTrue(Site.objects.filter(pk=self.site.pk).exists())

    def test_zero_admin_links_in_sites_html(self):
        """Rendered sites page contains zero /admin/ links."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_sites'))
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)


# ==============================================================================
# 6. Operations Data Entry Hub Tests
# ==============================================================================

class OperationsDataEntryHubTest(OperationsCRUDTestCaseBase):
    """
    Tests for Central Data Entry Hub.
    Verifies purge of all /admin/ links and maintains 100% backward compatibility
    with existing baseline test `test_operations_data_entry_view`.
    URL: /operations/data-entry/
    """

    def test_unauthenticated_access_redirects_to_login(self):
        """Unauthenticated GET on data entry hub redirects to /accounts/login/."""
        url = reverse('core:operations_data_entry')
        response = self.client.get(url)
        self.assertRedirects(response, f"/accounts/login/?next={url}")
        self.assert_no_admin_links_or_redirects(response)

    def test_hub_renders_all_tabs_and_preserves_backward_compatibility(self):
        """Verify Hub renders with all tabs, counts, and critical string 'Data Entry Hub'."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_data_entry'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Data Entry Hub')
        self.assertContains(response, 'Master Operations Hub')
        self.assert_no_admin_links_or_redirects(response)

        # Tab parameter backward compatibility test
        for tab in ['contracts', 'suppliers', 'drivers', 'vehicles', 'clients', 'sites']:
            tab_resp = self.client.get(f"{reverse('core:operations_data_entry')}?tab={tab}")
            self.assertEqual(tab_resp.status_code, 200)
            self.assertEqual(tab_resp.context['active_tab'], tab)
            self.assert_no_admin_links_or_redirects(tab_resp)

    def test_hub_search_filters_records(self):
        """Search query on data entry hub filters records without crashing."""
        self.login_worker()
        resp = self.client.get(f"{reverse('core:operations_data_entry')}?q=Gulf")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['search_query'], 'Gulf')
        self.assert_no_admin_links_or_redirects(resp)

    def test_hub_contains_zero_admin_links(self):
        """Verify that all 19 previous /admin/... links have been completely purged from the hub."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_data_entry'))
        self.assertEqual(response.status_code, 200)
        self.assert_no_admin_links_or_redirects(response)
        self.assertNotContains(response, 'href="/admin/')
        self.assertNotContains(response, 'action="/admin/')

    def test_hub_links_to_standalone_operations_crud_pages(self):
        """Verify Hub cards and action buttons link to dedicated standalone frontend pages."""
        self.login_worker()
        response = self.client.get(reverse('core:operations_data_entry'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('core:operations_contracts'))
        self.assertContains(response, reverse('core:operations_suppliers'))
        self.assertContains(response, reverse('core:operations_drivers'))
        self.assertContains(response, reverse('core:operations_clients'))
        self.assertContains(response, reverse('core:operations_sites'))
        self.assertContains(response, reverse('core:operations_projects'))
        self.assert_no_admin_links_or_redirects(response)


# ==============================================================================
# 8. Projects Standalone CRUD Tests (Master Data)
# ==============================================================================

class OperationsProjectsCRUDTest(OperationsCRUDTestCaseBase):
    """
    Tests for Project standalone frontend CRUD workflows in Master Data.
    URL: /operations/projects/
    """
    def setUp(self):
        super().setUp()
        self.client_operator = OperatorClient.objects.create(
            code='CLI-AGIBA-01',
            name='Agiba Petroleum Company',
            is_active=True,
            created_by=self.worker,
        )
        self.project1 = Project.objects.create(
            code='PRJ-AGIBA-DEAL-01',
            name='Agiba Western Desert Drilling Campaign',
            client=self.client_operator,
            branch=self.branch,
            start_date=datetime.date(2026, 1, 1),
            budget_usd=Decimal('500000.00'),
            status='ACTIVE',
            created_by=self.worker,
        )

    def test_project_list_renders_with_zero_admin_redirects(self):
        self.login_worker()
        response = self.client.get(reverse('core:operations_projects'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Petroleum Client Projects')
        self.assertContains(response, 'PRJ-AGIBA-DEAL-01')
        self.assertContains(response, 'Agiba Western Desert Drilling Campaign')
        self.assertContains(response, 'Agiba Petroleum Company')
        self.assert_no_admin_links_or_redirects(response)

    def test_project_create_success(self):
        self.login_worker()
        payload = {
            'code': 'PRJ-NEW-2026',
            'name': 'New Concession Campaign',
            'client': str(self.client_operator.pk),
            'branch': str(self.branch.pk),
            'status': 'ACTIVE',
            'budget_usd': '750000.00',
            'start_date': '2026-01-01',
            'end_date': '2026-12-31',
            'description': 'Created via frontend modal',
        }
        response = self.client.post(reverse('core:operations_project_create'), payload)
        self.assertRedirects(response, reverse('core:operations_projects'))
        self.assert_no_admin_links_or_redirects(response)

        created = Project.objects.get(code='PRJ-NEW-2026')
        self.assertEqual(created.name, 'New Concession Campaign')
        self.assertEqual(created.budget_usd, Decimal('750000.00'))
        self.assertEqual(created.created_by, self.worker)

    def test_project_edit_json_hydration_and_update(self):
        self.login_worker()
        # 1. JSON hydration
        edit_url = reverse('core:operations_project_edit', kwargs={'pk': self.project1.pk})
        get_resp = self.client.get(edit_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(get_resp.status_code, 200)
        data = get_resp.json()
        self.assertEqual(data['code'], 'PRJ-AGIBA-DEAL-01')
        self.assertEqual(data['name'], 'Agiba Western Desert Drilling Campaign')

        # 2. POST update
        payload = {
            'code': 'PRJ-AGIBA-DEAL-01',
            'name': 'Agiba Western Desert Campaign Updated',
            'client': str(self.client_operator.pk),
            'branch': str(self.branch.pk),
            'status': 'ACTIVE',
            'budget_usd': '600000.00',
            'start_date': '2026-01-01',
            'end_date': '',
            'description': 'Updated via modal',
        }
        post_resp = self.client.post(edit_url, payload)
        self.assertRedirects(post_resp, reverse('core:operations_projects'))
        self.project1.refresh_from_db()
        self.assertEqual(self.project1.name, 'Agiba Western Desert Campaign Updated')
        self.assertEqual(self.project1.budget_usd, Decimal('600000.00'))

    def test_project_delete_success(self):
        self.login_worker()
        unreferenced_proj = Project.objects.create(
            code='PRJ-DEL-ME',
            name='Temporary Project to Delete',
            client=self.client_operator,
            branch=self.branch,
            start_date=datetime.date(2026, 3, 1),
            created_by=self.worker,
        )
        delete_url = reverse('core:operations_project_delete', kwargs={'pk': unreferenced_proj.pk})
        resp = self.client.post(delete_url)
        self.assertRedirects(resp, reverse('core:operations_projects'))
        self.assertFalse(Project.objects.filter(pk=unreferenced_proj.pk).exists())

