"""
Empirical Challenge Verification Suite: Iteration 2 Remediation
Author: teamwork_challenger
Focus:
- Exhaustive empirical stress testing of Defect 1 (ContractScheduleItem duplicate handling & IntegrityError prevention)
- Comprehensive functional and UI verification of Defect 2 (operations_contracts.html line items and modals)
- Verification that non-staff workers never encounter HTTP 500 errors
"""

import datetime
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase, Client as TestClient
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Branch
from apps.finance.models import (
    Client as OperatorClient,
    ContractSchedule,
    ContractScheduleItem,
    Project,
)
from apps.core.forms import ContractScheduleItemForm

User = get_user_model()


class Iter2ChallengerDefect1VerificationTest(TestCase):
    """Deep empirical testing of Defect 1: Duplicate ContractScheduleItem validation and crash prevention."""

    def setUp(self):
        super().setUp()
        self.client = TestClient()
        self.branch = Branch.objects.create(
            code='CAI-CHALLENGE-01',
            name='Cairo Challenger Verification Hub',
            is_active=True,
        )
        self.worker = User.objects.create_user(
            username='challenger_worker_iter2',
            email='challenger2@alnadaoil.com',
            password='SecurePassword123!',
            role=User.Role.ACCOUNTANT,
            branch=self.branch,
            is_staff=False,
            is_superuser=False,
        )
        self.client.login(username='challenger_worker_iter2', password='SecurePassword123!')

        self.operator = OperatorClient.objects.create(
            code='CLI-BP-EG',
            name='BP Exploration Egypt',
            contact_person='Drilling Ops Manager',
            default_currency='USD',
            payment_terms_days=45,
            is_active=True,
        )
        self.contract = ContractSchedule.objects.create(
            schedule_number='SCH-2026-CHALLENGE-01',
            contract_reference='CNT-BP-CHALLENGE',
            client=self.operator,
            title='Challenger Master Deep Drilling Agreement',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + datetime.timedelta(days=365),
            ceiling_budget_usd=Decimal('750000.00'),
            is_active=True,
            created_by=self.worker,
        )
        self.existing_item = ContractScheduleItem.objects.create(
            schedule=self.contract,
            item_code='CHALLENGE-TOOL-100',
            description='Challenger Base 5-inch Heavy Drill Pipe',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('1250.00'),
            max_authorized_quantity=Decimal('80.00'),
            consumed_quantity=Decimal('5.00'),
            unit_of_measure='DAY',
            is_active=True,
        )

    def test_duplicate_item_code_exact_returns_200_form_error(self):
        """1. Attempting exact duplicate item_code on the same contract returns HTTP 200 with clear validation error, NEVER 500."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        payload = {
            'item_code': 'CHALLENGE-TOOL-100',
            'description': 'Attempting duplicate tool entry',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1250.00',
            'max_authorized_quantity': '50.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assertNotEqual(response.status_code, 500, "FATAL: View crashed with HTTP 500!")
        self.assertEqual(response.status_code, 200, f"Expected HTTP 200 form re-render, got {response.status_code}")
        
        content = response.content.decode('utf-8')
        expected_error = "Item code 'CHALLENGE-TOOL-100' is already registered for this schedule."
        self.assertTrue(
            expected_error in content or "already registered for this schedule" in content,
            f"Expected validation error not found in response content: {content[:400]}"
        )
        # Database count must remain exactly 1
        self.assertEqual(
            ContractScheduleItem.objects.filter(schedule=self.contract, item_code='CHALLENGE-TOOL-100').count(),
            1
        )

    def test_duplicate_item_code_case_variants_return_200(self):
        """2. Case variants ('challenge-tool-100', 'Challenge-Tool-100') are caught and return HTTP 200."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        for variant in ['challenge-tool-100', 'Challenge-Tool-100', 'cHaLLeNgE-tOoL-100']:
            payload = {
                'item_code': variant,
                'description': f'Case variant test: {variant}',
                'service_category': 'DRILLING_TOOL',
                'agreed_unit_rate': '1100.00',
                'max_authorized_quantity': '20.00',
                'consumed_quantity': '0.00',
                'unit_of_measure': 'DAY',
                'is_active': True,
            }
            resp = self.client.post(url, data=payload)
            self.assertNotEqual(resp.status_code, 500)
            self.assertEqual(resp.status_code, 200)
            content = resp.content.decode('utf-8')
            self.assertIn("already registered for this schedule", content)

    def test_duplicate_item_code_whitespace_stripped(self):
        """3. Item code with leading/trailing spaces ('   CHALLENGE-TOOL-100   ') is stripped and caught as duplicate."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        payload = {
            'item_code': '   CHALLENGE-TOOL-100   ',
            'description': 'Whitespace test',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1100.00',
            'max_authorized_quantity': '20.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        resp = self.client.post(url, data=payload)
        self.assertNotEqual(resp.status_code, 500)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("already registered for this schedule", resp.content.decode('utf-8'))

    def test_duplicate_against_inactive_item_returns_200(self):
        """4. Attempting to add duplicate item_code where existing item is inactive (is_active=False) returns HTTP 200."""
        self.existing_item.is_active = False
        self.existing_item.save()

        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        payload = {
            'item_code': 'CHALLENGE-TOOL-100',
            'description': 'Attempting duplicate against inactive item',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1250.00',
            'max_authorized_quantity': '50.00',
            'unit_of_measure': 'DAY',
        }
        resp = self.client.post(url, data=payload)
        self.assertNotEqual(resp.status_code, 500)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("already registered for this schedule", resp.content.decode('utf-8'))

    def test_ajax_duplicate_item_returns_json_400_not_500(self):
        """5. AJAX POST submission with duplicate item code returns HTTP 400 JSON response, NEVER 500."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        payload = {
            'item_code': 'CHALLENGE-TOOL-100',
            'description': 'AJAX Duplicate Tool Test',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1250.00',
            'max_authorized_quantity': '50.00',
            'unit_of_measure': 'DAY',
        }
        resp = self.client.post(
            url,
            data=payload,
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            HTTP_ACCEPT='application/json',
        )
        self.assertNotEqual(resp.status_code, 500)
        self.assertEqual(resp.status_code, 400)
        data = resp.json()
        self.assertEqual(data.get('status'), 'error')
        self.assertIn('item_code', data.get('errors', {}))

    def test_defense_in_depth_concurrency_race_condition_caught(self):
        """
        6. Defensive test: If a race condition bypasses form clean() and item.save()
        raises IntegrityError, form_valid catches IntegrityError and re-renders form errors
        with HTTP 200 without raising unhandled 500.
        """
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        payload = {
            'item_code': 'CHALLENGE-TOOL-NEW-RACE',
            'description': 'Simulating concurrency race collision',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1300.00',
            'max_authorized_quantity': '30.00',
            'unit_of_measure': 'DAY',
        }
        # Mock item.save() to raise IntegrityError as would happen under concurrent insert
        with patch.object(ContractScheduleItem, 'save', side_effect=IntegrityError("UNIQUE constraint failed: schedule, item_code")):
            resp = self.client.post(url, data=payload)
            self.assertNotEqual(resp.status_code, 500, "View failed to catch IntegrityError in form_valid!")
            self.assertEqual(resp.status_code, 200)
            self.assertIn("already registered for this schedule", resp.content.decode('utf-8'))

    def test_edit_item_duplicate_code_returns_graceful_response(self):
        """7. Editing an item to duplicate another existing item code on the same schedule never crashes with 500."""
        item2 = ContractScheduleItem.objects.create(
            schedule=self.contract,
            item_code='CHALLENGE-TOOL-200',
            description='Second Tool',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('900.00'),
            max_authorized_quantity=Decimal('40.00'),
            consumed_quantity=Decimal('0.00'),
            unit_of_measure='DAY',
            is_active=True,
        )
        url = reverse('core:operations_contract_item_edit', kwargs={'pk': item2.pk})
        # Attempt to rename item2 to item1's code 'CHALLENGE-TOOL-100'
        payload = {
            'item_code': 'CHALLENGE-TOOL-100',
            'description': 'Attempting duplicate rename',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '900.00',
            'max_authorized_quantity': '40.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        resp = self.client.post(url, data=payload)
        self.assertNotEqual(resp.status_code, 500)
        self.assertIn(resp.status_code, (200, 302))
        item2.refresh_from_db()
        self.assertEqual(item2.item_code, 'CHALLENGE-TOOL-200')

    def test_same_item_code_on_different_contract_succeeds(self):
        """8. Same item_code on a distinct contract schedule succeeds completely."""
        contract_other = ContractSchedule.objects.create(
            schedule_number='SCH-2026-CHALLENGE-02',
            contract_reference='CNT-OTHER',
            client=self.operator,
            title='Second Contract',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + datetime.timedelta(days=180),
            is_active=True,
            created_by=self.worker,
        )
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': contract_other.pk})
        payload = {
            'item_code': 'CHALLENGE-TOOL-100',  # Same code as in self.contract
            'description': 'Cross-contract identical code',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1400.00',
            'max_authorized_quantity': '30.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        resp = self.client.post(url, data=payload)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(ContractScheduleItem.objects.filter(schedule=contract_other, item_code='CHALLENGE-TOOL-100').exists())


class Iter2ChallengerDefect2VerificationTest(TestCase):
    """Deep empirical testing of Defect 2: Line items display, Add/Edit/Delete modals functionality."""

    def setUp(self):
        super().setUp()
        self.client = TestClient()
        self.branch = Branch.objects.create(
            code='CAI-CHALLENGE-02',
            name='Cairo Challenger UI Hub',
            is_active=True,
        )
        self.worker = User.objects.create_user(
            username='challenger_worker_ui',
            email='challenger_ui@alnadaoil.com',
            password='SecurePassword123!',
            role=User.Role.ACCOUNTANT,
            branch=self.branch,
            is_staff=False,
            is_superuser=False,
        )
        self.client.login(username='challenger_worker_ui', password='SecurePassword123!')

        self.operator = OperatorClient.objects.create(
            code='CLI-ENI-EG',
            name='IEOC Eni Exploration',
            contact_person='Logistics Superintendent',
            default_currency='USD',
            payment_terms_days=30,
            is_active=True,
        )
        self.contract_with_items = ContractSchedule.objects.create(
            schedule_number='SCH-2026-ENI-101',
            contract_reference='CNT-ENI-ZOHR-101',
            client=self.operator,
            title='Zohr Offshore Tubular Package',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + datetime.timedelta(days=200),
            ceiling_budget_usd=Decimal('600000.00'),
            is_active=True,
            created_by=self.worker,
        )
        self.item1 = ContractScheduleItem.objects.create(
            schedule=self.contract_with_items,
            item_code='ENI-HWDP-350',
            description='3.5 inch Heavy Weight Drill Pipe Spiral',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('1150.00'),
            max_authorized_quantity=Decimal('100.00'),
            consumed_quantity=Decimal('20.00'),
            unit_of_measure='DAY',
            is_active=True,
        )
        self.item2 = ContractScheduleItem.objects.create(
            schedule=self.contract_with_items,
            item_code='ENI-DC-650',
            description='6.5 inch Slick Drill Collar AISI 4145H',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('850.00'),
            max_authorized_quantity=Decimal('50.00'),
            consumed_quantity=Decimal('50.00'),  # Exhausted!
            unit_of_measure='DAY',
            is_active=True,
        )
        self.contract_empty = ContractSchedule.objects.create(
            schedule_number='SCH-2026-EMPTY-001',
            contract_reference='CNT-EMPTY-001',
            client=self.operator,
            title='Empty Scope Rate Schedule',
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + datetime.timedelta(days=100),
            ceiling_budget_usd=Decimal('100000.00'),
            is_active=True,
            created_by=self.worker,
        )

    def test_line_items_rendered_in_template_with_badges_and_quantities(self):
        """1. Verify templates/core/operations_contracts.html displays line items and computed values."""
        response = self.client.get(reverse('core:operations_contracts'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # Item 1 details
        self.assertContains(response, 'ENI-HWDP-350')
        self.assertContains(response, '3.5 inch Heavy Weight Drill Pipe Spiral')
        self.assertContains(response, '1,150')
        self.assertContains(response, '100')
        self.assertContains(response, '20')
        self.assertContains(response, '80')  # Remaining: 100 - 20 = 80
        self.assertContains(response, 'DAY')

        # Item 2 (exhausted cap)
        self.assertContains(response, 'ENI-DC-650')
        self.assertContains(response, 'Exhausted Cap')

        # Badge counter on schedule
        self.assertContains(response, '2 items')

        # Empty schedule placeholder
        self.assertContains(response, 'SCH-2026-EMPTY-001')
        self.assertContains(response, 'No scope items registered for this contract schedule')
        self.assertContains(response, '+ Add First Scope Item')

    def test_alpine_state_and_modals_presence(self):
        """2. Verify Alpine.js state and Add/Edit/Delete Scope Item modals exist in the DOM."""
        response = self.client.get(reverse('core:operations_contracts'))
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # Alpine state properties
        self.assertIn('addItemModalOpen', content)
        self.assertIn('editItemModalOpen', content)
        self.assertIn('deleteItemModalOpen', content)
        self.assertIn('expandedContracts', content)
        self.assertIn('toggleContract', content)

        # Modal titles and headers
        self.assertIn('Add Contract Scope Item', content)
        self.assertIn('Edit Contract Scope Item', content)
        self.assertIn('Remove Scope Line Item?', content)

        # CSRF tokens present
        self.assertIn('csrfmiddlewaretoken', content)

        # Zero admin hyperlinks
        self.assertNotIn('href="/admin/', content)
        self.assertNotIn('action="/admin/', content)

    def test_add_scope_item_modal_functional_submission(self):
        """3. Add Scope Item modal form submits successfully to create a new item."""
        url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract_empty.pk})
        payload = {
            'item_code': 'NEW-JAR-650',
            'description': '6.5-inch Hydraulic Drilling Jar',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1650.00',
            'max_authorized_quantity': '15.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assertRedirects(response, reverse('core:operations_contracts'))

        # Verify database record
        item = ContractScheduleItem.objects.get(schedule=self.contract_empty, item_code='NEW-JAR-650')
        self.assertEqual(item.agreed_unit_rate, Decimal('1650.00'))
        self.assertEqual(item.remaining_quantity, Decimal('15.00'))
        self.assertTrue(item.is_active)

    def test_edit_scope_item_modal_functional_submission(self):
        """4. Edit Scope Item modal form submits successfully to update an existing item."""
        url = reverse('core:operations_contract_item_edit', kwargs={'pk': self.item1.pk})
        payload = {
            'item_code': 'ENI-HWDP-350',
            'description': '3.5 inch Heavy Weight Drill Pipe Spiral (Upgraded Premium)',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '1350.00',
            'max_authorized_quantity': '150.00',
            'consumed_quantity': '25.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        response = self.client.post(url, data=payload)
        self.assertRedirects(response, reverse('core:operations_contracts'))

        # Verify database record updated
        self.item1.refresh_from_db()
        self.assertEqual(self.item1.description, '3.5 inch Heavy Weight Drill Pipe Spiral (Upgraded Premium)')
        self.assertEqual(self.item1.agreed_unit_rate, Decimal('1350.00'))
        self.assertEqual(self.item1.max_authorized_quantity, Decimal('150.00'))
        self.assertEqual(self.item1.consumed_quantity, Decimal('25.00'))

    def test_edit_scope_item_json_api_for_alpine_reactive_population(self):
        """5. Item edit endpoint supports GET ?format=json for Alpine modal data hydration."""
        url = reverse('core:operations_contract_item_edit', kwargs={'pk': self.item1.pk})
        response = self.client.get(f"{url}?format=json")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.get('id'), self.item1.pk)
        self.assertEqual(data.get('item_code'), 'ENI-HWDP-350')
        self.assertEqual(data.get('agreed_unit_rate'), '1150.00')

    def test_delete_scope_item_modal_soft_deactivation(self):
        """6. Delete Scope Item modal with default action='deactivate' soft-deletes the item."""
        url = reverse('core:operations_contract_item_delete', kwargs={'pk': self.item1.pk})
        response = self.client.post(url, data={'action': 'deactivate'})
        self.assertRedirects(response, reverse('core:operations_contracts'))

        self.item1.refresh_from_db()
        self.assertFalse(self.item1.is_active)
        # Record still exists in database
        self.assertTrue(ContractScheduleItem.objects.filter(pk=self.item1.pk).exists())

    def test_delete_scope_item_modal_hard_deletion(self):
        """7. Delete Scope Item modal with action='hard_delete' permanently removes the item."""
        url = reverse('core:operations_contract_item_delete', kwargs={'pk': self.item2.pk})
        response = self.client.post(url, data={'action': 'hard_delete'})
        self.assertRedirects(response, reverse('core:operations_contracts'))

        # Record is permanently removed from DB
        self.assertFalse(ContractScheduleItem.objects.filter(pk=self.item2.pk).exists())
