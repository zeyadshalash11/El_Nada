"""
Adversarial Security & CSRF Invariant Verification Harness — Iteration 2
Author: teamwork_challenger
Focus:
1. Standard non-staff worker (is_staff=False) admin isolation across all Operations endpoints (GET & POST)
2. Zero /admin/ hyperlinks, actions, or leaks in rendered HTML for non-staff workers
3. CSRF token presence on all 21 forms/modals and active CSRF middleware enforcement (403 on missing/invalid token)
4. Absence of unhandled 500 errors across all mutations (valid, invalid, duplicate, deactivation, deletion)
"""

import os
import re
import sys
from decimal import Decimal
import datetime

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
import django
django.setup()

from django.contrib.auth import get_user_model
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
    Supplier,
)
from apps.logistics_freight.models import Driver, Vehicle

User = get_user_model()


class AdversarialSecurityInvariantsTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.branch = Branch.objects.create(
            code='CAI-SEC-01',
            name='Cairo Security Invariant Testing Branch',
            is_active=True,
        )
        self.non_staff_worker = User.objects.create_user(
            username='non_staff_operator',
            email='operator@alnadaoil.com',
            password='ComplexPassword99!',
            role=User.Role.ACCOUNTANT,
            branch=self.branch,
            is_staff=False,
            is_superuser=False,
        )
        self.client = TestClient()
        self.client.login(username='non_staff_operator', password='ComplexPassword99!')

        # Seed minimal baseline objects
        self.operator_client = OperatorClient.objects.create(
            code='CLI-SEC-01',
            name='Secured Petroleum Corp',
            contact_person='Sec Lead',
            default_currency='USD',
            payment_terms_days=30,
            is_active=True,
        )
        self.project = Project.objects.create(
            code='PRJ-SEC-01',
            name='Security Drill Program',
            client=self.operator_client,
            branch=self.branch,
            start_date=timezone.now().date(),
            budget_usd=Decimal('250000.00'),
            status='ACTIVE',
        )
        self.contract = ContractSchedule.objects.create(
            schedule_number='SCH-SEC-001',
            contract_reference='AGR-SEC-2026',
            client=self.operator_client,
            project=self.project,
            title='Security Invariant Master Schedule',
            start_date=datetime.date(2026, 1, 1),
            end_date=datetime.date(2026, 12, 31),
            ceiling_budget_usd=Decimal('750000.00'),
            is_active=True,
            created_by=self.non_staff_worker,
        )
        self.item = ContractScheduleItem.objects.create(
            schedule=self.contract,
            item_code='SEC-ITEM-01',
            description='Drill Jar 8-inch',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('950.00'),
            max_authorized_quantity=Decimal('40.00'),
            consumed_quantity=Decimal('5.00'),
            unit_of_measure='DAY',
            is_active=True,
        )
        self.supplier = Supplier.objects.create(
            code='SUP-SEC-01',
            name='Secured Fuel & Tools Supplier',
            supplier_type='FUEL_LUBRICANTS',
            is_active=True,
        )
        self.driver = Driver.objects.create(
            name='Secured Fleet Driver',
            phone='+20 11 0000 1111',
            is_active=True,
        )
        self.vehicle = Vehicle.objects.create(
            plate_number='SEC-PLT-01',
            vehicle_type='FLATBED',
            carrier_company='Al Nada Transport',
            capacity='40 Tons',
            assigned_driver=self.driver,
            is_active=True,
        )
        self.site = Site.objects.create(
            code='STE-SEC-01',
            name='Ras Gharib Concession #4',
            client=self.operator_client,
            project=self.project,
            region='GULF_OF_SUEZ',
            is_offshore=False,
        )

    # =========================================================================
    # 1. Verification of Zero /admin/ Redirects across ALL Operations Endpoints
    # =========================================================================

    def test_all_operations_get_endpoints_never_redirect_to_admin(self):
        """GET requests across all 6 standalone operations routes never redirect to /admin/."""
        urls = [
            reverse('core:operations_data_entry'),
            f"{reverse('core:operations_data_entry')}?tab=contracts",
            f"{reverse('core:operations_data_entry')}?tab=suppliers",
            f"{reverse('core:operations_data_entry')}?tab=drivers",
            f"{reverse('core:operations_data_entry')}?tab=vehicles",
            f"{reverse('core:operations_data_entry')}?tab=clients",
            f"{reverse('core:operations_data_entry')}?tab=sites",
            reverse('core:operations_contracts'),
            reverse('core:operations_contract_create'),
            reverse('core:operations_contract_edit', kwargs={'pk': self.contract.pk}),
            reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk}),
            reverse('core:operations_contract_item_edit', kwargs={'pk': self.item.pk}),
            reverse('core:operations_suppliers'),
            reverse('core:operations_supplier_create'),
            reverse('core:operations_supplier_edit', kwargs={'pk': self.supplier.pk}),
            reverse('core:operations_drivers'),
            f"{reverse('core:operations_drivers')}?tab=vehicles",
            reverse('core:operations_driver_create'),
            reverse('core:operations_driver_edit', kwargs={'pk': self.driver.pk}),
            reverse('core:operations_vehicles'),
            reverse('core:operations_vehicle_create'),
            reverse('core:operations_vehicle_edit', kwargs={'pk': self.vehicle.pk}),
            reverse('core:operations_clients'),
            reverse('core:operations_client_create'),
            reverse('core:operations_client_edit', kwargs={'pk': self.operator_client.pk}),
            reverse('core:operations_sites'),
            reverse('core:operations_site_create'),
            reverse('core:operations_site_edit', kwargs={'pk': self.site.pk}),
        ]

        for url in urls:
            response = self.client.get(url)
            self.assertNotEqual(response.status_code, 500, f"GET {url} crashed with 500")
            if response.status_code in (301, 302, 303, 307, 308):
                redirect_url = getattr(response, 'url', '')
                self.assertFalse(
                    redirect_url.startswith('/admin/'),
                    f"GET {url} redirected non-staff worker to admin: {redirect_url}"
                )
                self.assertIn(
                    '/operations/', redirect_url,
                    f"GET {url} redirected to unexpected non-operations URL: {redirect_url}"
                )

    def test_all_operations_post_endpoints_never_redirect_to_admin(self):
        """All POST operations (create, edit, delete, scope items) never redirect to /admin/."""
        post_cases = [
            # 1. Contract Schedule Create
            (
                reverse('core:operations_contract_create'),
                {
                    'schedule_number': 'SCH-SEC-POST-01',
                    'contract_reference': 'REF-POST-01',
                    'client': self.operator_client.pk,
                    'title': 'Test Post Contract',
                    'start_date': '2026-02-01',
                    'end_date': '2026-11-30',
                    'ceiling_budget_usd': '100000.00',
                    'is_active': True,
                }
            ),
            # 2. Contract Schedule Edit
            (
                reverse('core:operations_contract_edit', kwargs={'pk': self.contract.pk}),
                {
                    'schedule_number': self.contract.schedule_number,
                    'contract_reference': self.contract.contract_reference,
                    'client': self.operator_client.pk,
                    'title': 'Updated Title For Test',
                    'start_date': '2026-01-01',
                    'end_date': '2026-12-31',
                    'ceiling_budget_usd': '750000.00',
                    'is_active': True,
                }
            ),
            # 3. Contract Schedule Item Create
            (
                reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk}),
                {
                    'item_code': 'SEC-ITEM-NEW-01',
                    'description': 'New Scope Item',
                    'service_category': 'DRILLING_TOOL',
                    'agreed_unit_rate': '300.00',
                    'max_authorized_quantity': '15.00',
                    'consumed_quantity': '0.00',
                    'unit_of_measure': 'DAY',
                    'is_active': True,
                }
            ),
            # 4. Contract Schedule Item Edit
            (
                reverse('core:operations_contract_item_edit', kwargs={'pk': self.item.pk}),
                {
                    'item_code': self.item.item_code,
                    'description': 'Updated Scope Item Description',
                    'service_category': 'DRILLING_TOOL',
                    'agreed_unit_rate': '950.00',
                    'max_authorized_quantity': '40.00',
                    'consumed_quantity': '5.00',
                    'unit_of_measure': 'DAY',
                    'is_active': True,
                }
            ),
            # 5. Contract Schedule Item Deactivate / Delete
            (
                reverse('core:operations_contract_item_delete', kwargs={'pk': self.item.pk}),
                {'action': 'deactivate'}
            ),
            # 6. Supplier Create
            (
                reverse('core:operations_supplier_create'),
                {
                    'code': 'SUP-SEC-POST-01',
                    'name': 'New Post Supplier',
                    'supplier_type': 'LOCAL_VENDOR',
                    'payment_terms_days': 30,
                    'is_active': True,
                }
            ),
            # 7. Supplier Edit
            (
                reverse('core:operations_supplier_edit', kwargs={'pk': self.supplier.pk}),
                {
                    'code': self.supplier.code,
                    'name': 'Updated Supplier Name',
                    'supplier_type': self.supplier.supplier_type,
                    'is_active': True,
                }
            ),
            # 8. Supplier Deactivate
            (
                reverse('core:operations_supplier_delete', kwargs={'pk': self.supplier.pk}),
                {'action': 'deactivate'}
            ),
            # 9. Driver Create
            (
                reverse('core:operations_driver_create'),
                {
                    'name': 'New Post Driver',
                    'phone': '+20 10 7777 8888',
                    'is_active': True,
                }
            ),
            # 10. Driver Edit
            (
                reverse('core:operations_driver_edit', kwargs={'pk': self.driver.pk}),
                {
                    'name': 'Updated Driver Name',
                    'phone': self.driver.phone,
                    'is_active': True,
                }
            ),
            # 11. Driver Deactivate
            (
                reverse('core:operations_driver_delete', kwargs={'pk': self.driver.pk}),
                {'action': 'deactivate'}
            ),
            # 12. Vehicle Create
            (
                reverse('core:operations_vehicle_create'),
                {
                    'plate_number': 'SEC-NEW-TRK',
                    'vehicle_type': 'WATER_TANKER',
                    'carrier_company': 'Al Nada',
                    'capacity': '30 M3',
                    'is_active': True,
                }
            ),
            # 13. Vehicle Edit
            (
                reverse('core:operations_vehicle_edit', kwargs={'pk': self.vehicle.pk}),
                {
                    'plate_number': self.vehicle.plate_number,
                    'vehicle_type': self.vehicle.vehicle_type,
                    'carrier_company': self.vehicle.carrier_company,
                    'capacity': self.vehicle.capacity,
                    'is_active': True,
                }
            ),
            # 14. Vehicle Deactivate
            (
                reverse('core:operations_vehicle_delete', kwargs={'pk': self.vehicle.pk}),
                {'action': 'deactivate'}
            ),
            # 15. Client Create
            (
                reverse('core:operations_client_create'),
                {
                    'code': 'CLI-SEC-POST-01',
                    'name': 'New Client Corp',
                    'default_currency': 'USD',
                    'payment_terms_days': 45,
                    'is_active': True,
                }
            ),
            # 16. Client Edit
            (
                reverse('core:operations_client_edit', kwargs={'pk': self.operator_client.pk}),
                {
                    'code': self.operator_client.code,
                    'name': 'Updated Client Corp Name',
                    'default_currency': 'USD',
                    'payment_terms_days': 45,
                    'is_active': True,
                }
            ),
            # 17. Client Deactivate
            (
                reverse('core:operations_client_delete', kwargs={'pk': self.operator_client.pk}),
                {'action': 'deactivate'}
            ),
            # 18. Site Create
            (
                reverse('core:operations_site_create'),
                {
                    'code': 'STE-SEC-POST-01',
                    'name': 'New Onshore Field Rig #9',
                    'client': self.operator_client.pk,
                    'region': 'WESTERN_DESERT',
                    'is_offshore': False,
                }
            ),
            # 19. Site Edit
            (
                reverse('core:operations_site_edit', kwargs={'pk': self.site.pk}),
                {
                    'code': self.site.code,
                    'name': 'Updated Site Rig #4',
                    'client': self.operator_client.pk,
                    'region': self.site.region,
                    'is_offshore': False,
                }
            ),
            # 20. Site Delete
            (
                reverse('core:operations_site_delete', kwargs={'pk': self.site.pk}),
                {}
            ),
            # 21. Contract Schedule Deactivate
            (
                reverse('core:operations_contract_delete', kwargs={'pk': self.contract.pk}),
                {'action': 'deactivate'}
            ),
        ]

        for url, payload in post_cases:
            response = self.client.post(url, data=payload)
            self.assertNotEqual(response.status_code, 500, f"POST {url} crashed with 500")
            if response.status_code in (301, 302, 303, 307, 308):
                redirect_url = getattr(response, 'url', '')
                self.assertFalse(
                    redirect_url.startswith('/admin/'),
                    f"POST {url} redirected non-staff worker to admin: {redirect_url}"
                )
                self.assertTrue(
                    redirect_url.startswith('/operations/'),
                    f"POST {url} redirected to unexpected non-operations URL: {redirect_url}"
                )

    # =========================================================================
    # 2. Verification of Zero /admin/ Links in Rendered HTML for Non-Staff
    # =========================================================================

    def test_rendered_html_pages_contain_zero_admin_links_for_non_staff_worker(self):
        """All rendered Operations HTML pages contain 0 href or action links to /admin/."""
        pages_to_inspect = [
            reverse('core:operations_data_entry'),
            f"{reverse('core:operations_data_entry')}?tab=contracts",
            f"{reverse('core:operations_data_entry')}?tab=suppliers",
            f"{reverse('core:operations_data_entry')}?tab=drivers",
            f"{reverse('core:operations_data_entry')}?tab=vehicles",
            f"{reverse('core:operations_data_entry')}?tab=clients",
            f"{reverse('core:operations_data_entry')}?tab=sites",
            reverse('core:operations_contracts'),
            reverse('core:operations_suppliers'),
            reverse('core:operations_drivers'),
            f"{reverse('core:operations_drivers')}?tab=vehicles",
            reverse('core:operations_clients'),
            reverse('core:operations_sites'),
        ]

        for url in pages_to_inspect:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"Failed to load {url}")
            html_content = response.content.decode('utf-8')

            # 1. Check for any href pointing to /admin/
            admin_hrefs = re.findall(r'href=["\'](/admin/[^"\']*)["\']', html_content)
            self.assertEqual(
                admin_hrefs, [],
                f"Page {url} rendered admin href links for non-staff worker: {admin_hrefs}"
            )

            # 2. Check for any form action pointing to /admin/
            admin_actions = re.findall(r'action=["\'](/admin/[^"\']*)["\']', html_content)
            self.assertEqual(
                admin_actions, [],
                f"Page {url} rendered admin action links for non-staff worker: {admin_actions}"
            )

            # 3. Check for any navigation link or button referencing /admin/
            admin_occurrences = re.findall(r'["\'](/admin/[a-zA-Z0-9_\-/]*)["\']', html_content)
            self.assertEqual(
                admin_occurrences, [],
                f"Page {url} contained /admin/ paths in attributes: {admin_occurrences}"
            )

    # =========================================================================
    # 3. Verification of CSRF Protection Across All Forms and Modals
    # =========================================================================

    def test_rendered_forms_contain_csrf_tokens(self):
        """All rendered POST forms in Operations pages include a non-empty csrfmiddlewaretoken."""
        pages = [
            ('Contracts', reverse('core:operations_contracts'), 6), # create, edit, delete contract + create, edit, delete item
            ('Suppliers', reverse('core:operations_suppliers'), 3), # create, edit, delete
            ('Drivers', reverse('core:operations_drivers'), 6),     # create, edit, delete driver + create, edit, delete vehicle
            ('Clients', reverse('core:operations_clients'), 3),     # create, edit, delete
            ('Sites', reverse('core:operations_sites'), 3),         # create, edit, delete
        ]

        total_post_forms_found = 0
        total_csrf_tokens_found = 0

        for page_name, url, expected_post_forms in pages:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            html = response.content.decode('utf-8')

            # Find all <form ... method="post" ...> blocks
            form_blocks = re.findall(r'<form\b[^>]*method=["\']post["\'][^>]*>(.*?)</form>', html, re.DOTALL | re.IGNORECASE)
            self.assertEqual(
                len(form_blocks), expected_post_forms,
                f"{page_name} expected {expected_post_forms} POST forms/modals, found {len(form_blocks)}"
            )

            for idx, form_html in enumerate(form_blocks):
                # Assert csrfmiddlewaretoken input tag exists
                csrf_match = re.search(r'<input\b[^>]*name=["\']csrfmiddlewaretoken["\'][^>]*>', form_html, re.IGNORECASE)
                self.assertIsNotNone(
                    csrf_match,
                    f"Form #{idx+1} on {page_name} ({url}) missing csrfmiddlewaretoken input!"
                )
                csrf_tag = csrf_match.group(0)
                # Assert value is present and non-empty
                val_match = re.search(r'value=["\']([^"\']+)["\']', csrf_tag)
                self.assertIsNotNone(val_match, f"Form #{idx+1} on {page_name} csrf token has no value!")
                csrf_value = val_match.group(1)
                self.assertTrue(len(csrf_value) > 10, f"Form #{idx+1} on {page_name} csrf value is too short: {csrf_value}")
                total_csrf_tokens_found += 1

            total_post_forms_found += len(form_blocks)

        self.assertEqual(total_post_forms_found, 21)
        self.assertEqual(total_csrf_tokens_found, 21)

    def test_csrf_middleware_enforcement_blocks_requests_without_token(self):
        """Django CSRF middleware strictly blocks POST requests lacking valid CSRF token with HTTP 403."""
        csrf_strict_client = TestClient(enforce_csrf_checks=True)
        csrf_strict_client.login(username='non_staff_operator', password='ComplexPassword99!')

        protected_endpoints = [
            (reverse('core:operations_contract_create'), {'schedule_number': 'CSRF-TEST-SCH'}),
            (reverse('core:operations_contract_edit', kwargs={'pk': self.contract.pk}), {'title': 'CSRF Edit'}),
            (reverse('core:operations_contract_delete', kwargs={'pk': self.contract.pk}), {'action': 'deactivate'}),
            (reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk}), {'item_code': 'CSRF-ITEM'}),
            (reverse('core:operations_contract_item_edit', kwargs={'pk': self.item.pk}), {'description': 'CSRF Edit Item'}),
            (reverse('core:operations_contract_item_delete', kwargs={'pk': self.item.pk}), {'action': 'deactivate'}),
            (reverse('core:operations_supplier_create'), {'code': 'CSRF-SUP'}),
            (reverse('core:operations_supplier_edit', kwargs={'pk': self.supplier.pk}), {'name': 'CSRF Edit Sup'}),
            (reverse('core:operations_supplier_delete', kwargs={'pk': self.supplier.pk}), {'action': 'deactivate'}),
            (reverse('core:operations_driver_create'), {'name': 'CSRF Driver'}),
            (reverse('core:operations_driver_edit', kwargs={'pk': self.driver.pk}), {'name': 'CSRF Edit Driver'}),
            (reverse('core:operations_driver_delete', kwargs={'pk': self.driver.pk}), {'action': 'deactivate'}),
            (reverse('core:operations_vehicle_create'), {'plate_number': 'CSRF-VEH'}),
            (reverse('core:operations_vehicle_edit', kwargs={'pk': self.vehicle.pk}), {'carrier_company': 'CSRF Carrier'}),
            (reverse('core:operations_vehicle_delete', kwargs={'pk': self.vehicle.pk}), {'action': 'deactivate'}),
            (reverse('core:operations_client_create'), {'code': 'CSRF-CLI'}),
            (reverse('core:operations_client_edit', kwargs={'pk': self.operator_client.pk}), {'name': 'CSRF Edit Cli'}),
            (reverse('core:operations_client_delete', kwargs={'pk': self.operator_client.pk}), {'action': 'deactivate'}),
            (reverse('core:operations_site_create'), {'code': 'CSRF-STE'}),
            (reverse('core:operations_site_edit', kwargs={'pk': self.site.pk}), {'name': 'CSRF Edit Site'}),
            (reverse('core:operations_site_delete', kwargs={'pk': self.site.pk}), {}),
        ]

        for url, data in protected_endpoints:
            # POST without CSRF token MUST return 403 Forbidden
            response_no_token = csrf_strict_client.post(url, data=data)
            self.assertEqual(
                response_no_token.status_code, 403,
                f"Endpoint {url} was NOT protected against CSRF! Expected 403, got {response_no_token.status_code}"
            )

            # POST with bogus CSRF token MUST ALSO return 403 Forbidden
            data_bogus = data.copy()
            data_bogus['csrfmiddlewaretoken'] = 'invalid_tampered_csrf_token_payload'
            response_bogus = csrf_strict_client.post(url, data=data_bogus)
            self.assertEqual(
                response_bogus.status_code, 403,
                f"Endpoint {url} accepted bogus CSRF token! Expected 403, got {response_bogus.status_code}"
            )

    def test_csrf_token_valid_submission_succeeds_with_enforce_csrf_checks(self):
        """When a valid CSRF token is supplied, POST requests pass CSRF middleware (HTTP 200 or 302, never 403)."""
        csrf_strict_client = TestClient(enforce_csrf_checks=True)
        csrf_strict_client.login(username='non_staff_operator', password='ComplexPassword99!')

        # 1. GET contracts page to establish CSRF cookie
        get_resp = csrf_strict_client.get(reverse('core:operations_contracts'))
        self.assertEqual(get_resp.status_code, 200)
        csrf_token = get_resp.cookies['csrftoken'].value

        # 2. POST with valid CSRF token in payload
        post_url = reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk})
        payload = {
            'csrfmiddlewaretoken': csrf_token,
            'item_code': 'CSRF-VALID-01',
            'description': 'Valid CSRF Scope Item',
            'service_category': 'DRILLING_TOOL',
            'agreed_unit_rate': '450.00',
            'max_authorized_quantity': '10.00',
            'consumed_quantity': '0.00',
            'unit_of_measure': 'DAY',
            'is_active': True,
        }
        post_resp = csrf_strict_client.post(post_url, data=payload)
        self.assertNotEqual(post_resp.status_code, 403, "Valid CSRF token was rejected with 403 Forbidden!")
        self.assertEqual(post_resp.status_code, 302)
        self.assertTrue(ContractScheduleItem.objects.filter(item_code='CSRF-VALID-01').exists())

    def test_unauthenticated_requests_redirect_to_accounts_login_not_admin_login(self):
        """Unauthenticated requests to operations routes redirect to /accounts/login/, NEVER /admin/login/."""
        unauth_client = TestClient()
        protected_urls = [
            reverse('core:operations_data_entry'),
            reverse('core:operations_contracts'),
            reverse('core:operations_contract_create'),
            reverse('core:operations_contract_edit', kwargs={'pk': self.contract.pk}),
            reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk}),
            reverse('core:operations_suppliers'),
            reverse('core:operations_drivers'),
            reverse('core:operations_clients'),
            reverse('core:operations_sites'),
        ]

        for url in protected_urls:
            resp = unauth_client.get(url)
            self.assertEqual(resp.status_code, 302, f"Expected 302 redirect for {url}, got {resp.status_code}")
            redirect_target = resp.url
            self.assertFalse(
                redirect_target.startswith('/admin/'),
                f"Unauthenticated request to {url} redirected to admin login: {redirect_target}"
            )
            self.assertTrue(
                redirect_target.startswith('/accounts/login/'),
                f"Unauthenticated request to {url} failed to redirect to accounts login: {redirect_target}"
            )

    def test_invalid_and_empty_payloads_never_redirect_to_admin_or_crash_500(self):
        """Submitting empty or malformed payloads returns HTTP 200/400 validation error, never 500 or admin redirect."""
        failing_endpoints = [
            reverse('core:operations_contract_create'),
            reverse('core:operations_contract_item_create', kwargs={'contract_pk': self.contract.pk}),
            reverse('core:operations_supplier_create'),
            reverse('core:operations_driver_create'),
            reverse('core:operations_vehicle_create'),
            reverse('core:operations_client_create'),
            reverse('core:operations_site_create'),
        ]

        for url in failing_endpoints:
            # 1. Empty payload
            resp = self.client.post(url, data={})
            self.assertNotEqual(resp.status_code, 500, f"Empty POST {url} crashed with 500")
            self.assertIn(resp.status_code, (200, 302, 400))
            if resp.status_code == 302:
                self.assertFalse(resp.url.startswith('/admin/'))

            # 2. AJAX empty payload
            ajax_resp = self.client.post(url, data={}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
            self.assertNotEqual(ajax_resp.status_code, 500, f"Empty AJAX POST {url} crashed with 500")
            self.assertEqual(ajax_resp.status_code, 400)
            self.assertEqual(ajax_resp.json().get('status'), 'error')

    def test_search_and_dashboard_rendered_for_non_staff_contains_zero_admin_links(self):
        """Universal search endpoints contain zero /admin/ links for non-staff worker."""
        endpoints = [
            f"{reverse('core:universal_search')}?q=pipe",
            f"{reverse('core:universal_search')}?q=valve",
            f"{reverse('core:universal_search')}?q=tool",
        ]

        for url in endpoints:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode('utf-8')
            admin_hrefs = re.findall(r'href=["\'](/admin/[^"\']*)["\']', html)
            self.assertEqual(
                admin_hrefs, [],
                f"URL {url} rendered admin href links for non-staff worker: {admin_hrefs}"
            )
            admin_actions = re.findall(r'action=["\'](/admin/[^"\']*)["\']', html)
            self.assertEqual(
                admin_actions, [],
                f"URL {url} rendered admin action links for non-staff worker: {admin_actions}"
            )


def run_tests():
    from django.test.runner import DiscoverRunner
    runner = DiscoverRunner(verbosity=2, interactive=False)
    failures = runner.run_tests(['tests_adversarial_security_iter2'])
    return failures


if __name__ == '__main__':
    exit_code = run_tests()
    sys.exit(exit_code)
