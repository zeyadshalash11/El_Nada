from decimal import Decimal
from datetime import date, timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import Branch
from apps.drilling_rentals.models import (
    DrillingTool,
    RentalContract,
    ToolInspectionCert,
    MobilizationTicket,
)
from apps.drilling_rentals.admin import RentalContractAdminForm, MobilizationTicketAdminForm

User = get_user_model()


class DrillingRentalsModelAndLogicTest(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(code='CAI-TEST', name='Test Branch')
        self.user = User.objects.create_user(
            username='tool_admin',
            email='tool_admin@alnada.com',
            password='testpassword',
            role=User.Role.ADMIN,
            branch=self.branch,
            is_staff=True,
            is_superuser=True,
        )
        self.tool = DrillingTool.objects.create(
            serial_number='SN-DP-TEST-001',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50 (4-1/2 IF)',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            inner_diameter=Decimal('4.276'),
            length_feet=Decimal('31.50'),
            cumulative_drilling_hours=Decimal('150.0'),
            status=DrillingTool.ToolStatus.AVAILABLE,
            inspection_expiry_date=date(2027, 1, 1),
            created_by=self.user,
        )

    def test_drilling_tool_str_and_properties(self):
        self.assertIn('SN-DP-TEST-001', str(self.tool))
        self.assertIn('NC50', str(self.tool))
        self.assertTrue(self.tool.is_inspection_valid)

        # Expired tool check
        self.tool.inspection_expiry_date = timezone.now().date() - timedelta(days=10)
        self.tool.save()
        self.assertFalse(self.tool.is_inspection_valid)

    def test_tool_inspection_cert_updates_tool_expiry(self):
        tool = DrillingTool.objects.create(
            serial_number='SN-DC-TEST-002',
            tool_type=DrillingTool.ToolType.DRILL_COLLAR,
            api_connection='6-5/8 REG',
            grade='4145H Mod',
            outer_diameter=Decimal('8.000'),
            status=DrillingTool.ToolStatus.INSPECTION_DUE,
            inspection_expiry_date=date(2025, 1, 1),
        )
        new_expiry = timezone.now().date() + timedelta(days=180)
        cert = ToolInspectionCert.objects.create(
            tool=tool,
            certificate_number='CERT-TEST-999',
            inspection_agency='Tuboscope NOV',
            inspection_type=ToolInspectionCert.InspectionType.NDT,
            test_date=timezone.now().date(),
            expiry_date=new_expiry,
            result=ToolInspectionCert.CertResult.PASSED,
        )
        self.assertIn('CERT-TEST-999', str(cert))
        tool.refresh_from_db()
        self.assertEqual(tool.inspection_expiry_date, new_expiry)
        self.assertEqual(tool.status, DrillingTool.ToolStatus.AVAILABLE)

    def test_rental_contract_day_rate_and_cost_calculations(self):
        start = date(2026, 1, 1)
        end = date(2026, 1, 10)  # 10 inclusive days: Jan 1 to Jan 10
        contract = RentalContract.objects.create(
            contract_number='RNT-TEST-01',
            client_name='GUPCO',
            rig_name='EDC-54',
            well_name='Morgan-14',
            day_rate_usd=Decimal('1500.00'),
            mob_fee_usd=Decimal('10000.00'),
            demob_fee_usd=Decimal('8000.00'),
            start_date=start,
            end_date=end,
            status=RentalContract.ContractStatus.ACTIVE,
        )
        contract.tools.add(self.tool)

        # 10 days inclusive calculation
        self.assertEqual(contract.calculate_rental_days(), 10)
        # Total cost = (10 * 1500) + 10000 + 8000 = 15000 + 18000 = 33000
        expected_total = Decimal('33000.00')
        self.assertEqual(contract.calculate_total_rental_cost(), expected_total)
        self.assertIn('RNT-TEST-01', str(contract))
        self.assertIn('GUPCO', str(contract))

    def test_rental_contract_open_ended_calculation(self):
        start = timezone.now().date() - timedelta(days=4)  # 5 inclusive days: 4 days ago to today
        contract = RentalContract.objects.create(
            contract_number='RNT-TEST-OPEN',
            client_name='Petrobel',
            rig_name='SinoTharwa-12',
            day_rate_usd=Decimal('2000.00'),
            mob_fee_usd=Decimal('5000.00'),
            demob_fee_usd=Decimal('5000.00'),
            start_date=start,
            end_date=None,  # Open-ended
            status=RentalContract.ContractStatus.ACTIVE,
        )
        self.assertEqual(contract.calculate_rental_days(), 5)
        self.assertEqual(contract.calculate_total_rental_cost(), Decimal('20000.00'))

    def test_contract_edge_cases_dates_and_zero(self):
        # 1. Start date after end date (invalid / anomaly case)
        contract_invalid = RentalContract.objects.create(
            contract_number='RNT-EDGE-01',
            client_name='Test Client',
            rig_name='Rig-X',
            day_rate_usd=Decimal('1000.00'),
            mob_fee_usd=Decimal('500.00'),
            demob_fee_usd=Decimal('500.00'),
            start_date=date(2026, 5, 10),
            end_date=date(2026, 5, 1),  # before start date
        )
        self.assertEqual(contract_invalid.calculate_rental_days(), 0)
        self.assertEqual(contract_invalid.calculate_total_rental_cost(), Decimal('1000.00'))  # only mob + demob

        # 2. Single day contract: start == end
        contract_single = RentalContract.objects.create(
            contract_number='RNT-EDGE-02',
            client_name='Test Client',
            rig_name='Rig-Y',
            day_rate_usd=Decimal('1200.00'),
            start_date=date(2026, 5, 1),
            end_date=date(2026, 5, 1),
        )
        self.assertEqual(contract_single.calculate_rental_days(), 1)
        self.assertEqual(contract_single.calculate_total_rental_cost(), Decimal('1200.00'))

        # 3. Zero day rate with zero mob/demob
        contract_zero = RentalContract.objects.create(
            contract_number='RNT-EDGE-03',
            client_name='Test Client',
            rig_name='Rig-Z',
            day_rate_usd=Decimal('0.00'),
            start_date=date(2026, 5, 1),
            end_date=date(2026, 5, 5),
        )
        self.assertEqual(contract_zero.calculate_rental_days(), 5)
        self.assertEqual(contract_zero.calculate_total_rental_cost(), Decimal('0.00'))

    def test_tool_inspection_cert_failed_does_not_update_expiry(self):
        tool = DrillingTool.objects.create(
            serial_number='SN-EDGE-FAIL',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50 (4-1/2 IF)',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            status=DrillingTool.ToolStatus.INSPECTION_DUE,
            inspection_expiry_date=date(2025, 1, 1),
        )
        ToolInspectionCert.objects.create(
            tool=tool,
            certificate_number='CERT-FAIL-001',
            inspection_agency='SGS',
            inspection_type=ToolInspectionCert.InspectionType.MPI,
            test_date=timezone.now().date(),
            expiry_date=timezone.now().date() + timedelta(days=90),
            result=ToolInspectionCert.CertResult.FAILED,
        )
        tool.refresh_from_db()
        # Expiry date should NOT change because result was FAILED
        self.assertEqual(tool.inspection_expiry_date, date(2025, 1, 1))
        self.assertEqual(tool.status, DrillingTool.ToolStatus.INSPECTION_DUE)

    def test_tool_inspection_cert_older_date_does_not_downgrade_expiry(self):
        tool = DrillingTool.objects.create(
            serial_number='SN-EDGE-DOWNGRADE',
            tool_type=DrillingTool.ToolType.HWDP,
            api_connection='NC50 (4-1/2 IF)',
            grade='4145H Mod',
            outer_diameter=Decimal('5.000'),
            status=DrillingTool.ToolStatus.AVAILABLE,
            inspection_expiry_date=date(2028, 1, 1),
        )
        ToolInspectionCert.objects.create(
            tool=tool,
            certificate_number='CERT-OLD-001',
            inspection_agency='TUV',
            inspection_type=ToolInspectionCert.InspectionType.NDT,
            test_date=date(2026, 1, 1),
            expiry_date=date(2026, 12, 31),
            result=ToolInspectionCert.CertResult.PASSED,
        )
        tool.refresh_from_db()
        self.assertEqual(tool.inspection_expiry_date, date(2028, 1, 1))

    def test_rental_contract_as_of_date_with_fixed_end_date(self):
        # Contract Jan 1 to June 30 (181 days total)
        contract = RentalContract.objects.create(
            contract_number='RNT-ASOF-01',
            client_name='Agiba',
            rig_name='El Qaher-1',
            day_rate_usd=Decimal('1000.00'),
            start_date=date(2026, 1, 1),
            end_date=date(2026, 6, 30),
            status=RentalContract.ContractStatus.ACTIVE,
        )
        # Calling calculate_rental_days with as_of_date=Jan 31 must return 31, NOT 181
        days_jan = contract.calculate_rental_days(as_of_date=date(2026, 1, 31))
        self.assertEqual(days_jan, 31)
        cost_jan = contract.calculate_total_rental_cost(as_of_date=date(2026, 1, 31))
        self.assertEqual(cost_jan, Decimal('31000.00'))

    def test_tool_inspection_cert_failed_revokes_available_status_and_expiry(self):
        tool = DrillingTool.objects.create(
            serial_number='SN-FAIL-REVOKE-01',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50 (4-1/2 IF)',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            status=DrillingTool.ToolStatus.AVAILABLE,
            inspection_expiry_date=date(2028, 1, 1),
        )
        self.assertTrue(tool.is_inspection_valid)
        test_d = timezone.now().date()
        ToolInspectionCert.objects.create(
            tool=tool,
            certificate_number='CERT-FAIL-REVOKE',
            inspection_agency='Baker Hughes',
            inspection_type=ToolInspectionCert.InspectionType.NDT,
            test_date=test_d,
            expiry_date=test_d + timedelta(days=90),
            result=ToolInspectionCert.CertResult.FAILED,
        )
        tool.refresh_from_db()
        self.assertEqual(tool.status, DrillingTool.ToolStatus.INSPECTION_DUE)
        self.assertFalse(tool.is_inspection_valid)
        self.assertEqual(tool.inspection_expiry_date, test_d - timedelta(days=1))

    def test_model_validation_invariants(self):
        # 1. DrillingTool ID >= OD
        invalid_tool = DrillingTool(
            serial_number='SN-INV-01',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            inner_diameter=Decimal('5.500'),  # physically impossible
        )
        with self.assertRaises(ValidationError):
            invalid_tool.clean()

        # 2. DrillingTool negative hours
        neg_hours_tool = DrillingTool(
            serial_number='SN-INV-02',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            cumulative_drilling_hours=Decimal('-10.0'),
        )
        with self.assertRaises(ValidationError):
            neg_hours_tool.clean()

        # 3. RentalContract end_date < start_date
        invalid_contract = RentalContract(
            contract_number='RNT-INV-01',
            client_name='Test',
            rig_name='Rig-1',
            day_rate_usd=Decimal('100.00'),
            start_date=date(2026, 6, 1),
            end_date=date(2026, 5, 1),
        )
        with self.assertRaises(ValidationError):
            invalid_contract.clean()

        # 4. ToolInspectionCert expiry <= test_date
        invalid_cert = ToolInspectionCert(
            tool=self.tool,
            certificate_number='CERT-INV-01',
            inspection_agency='TUV',
            test_date=date(2026, 6, 1),
            expiry_date=date(2026, 5, 1),
        )
        with self.assertRaises(ValidationError):
            invalid_cert.clean()

    def test_mobilization_ticket_lifecycle_and_tool_status_sync(self):
        contract = RentalContract.objects.create(
            contract_number='RNT-MOB-TEST',
            client_name='BAPETCO',
            rig_name='Rig BAP-1',
            day_rate_usd=Decimal('1500.00'),
            start_date=date(2026, 1, 1),
            status=RentalContract.ContractStatus.ACTIVE,
        )
        self.assertEqual(self.tool.status, DrillingTool.ToolStatus.AVAILABLE)
        self.assertEqual(self.tool.current_location, 'Cairo Free Zone Logistics Yard')

        # Create mobilization ticket with IN_TRANSIT status
        ticket = MobilizationTicket.objects.create(
            ticket_number='MOB-TEST-SYNC',
            contract=contract,
            origin='Cairo Free Zone Logistics Yard',
            destination='Rig BAP-1 (Western Desert)',
            driver_name='Ahmed Zaki',
            truck_plate='T-1002 / Cairo',
            receiving_engineer='Eng. Aly',
            status=MobilizationTicket.TicketStatus.IN_TRANSIT,
        )
        ticket.tools.add(self.tool)
        self.tool.refresh_from_db()
        self.assertEqual(self.tool.status, DrillingTool.ToolStatus.ON_RENT)
        self.assertEqual(self.tool.current_location, 'Rig BAP-1 (Western Desert)')

        # Demobilize and return ticket
        ticket.status = MobilizationTicket.TicketStatus.RETURNED
        ticket.save()
        self.tool.refresh_from_db()
        self.assertEqual(self.tool.status, DrillingTool.ToolStatus.AVAILABLE)
        self.assertEqual(self.tool.current_location, 'Cairo Free Zone Logistics Yard')

    def test_admin_form_prevents_tool_conflicts_and_expired_tools(self):
        # Tool currently on active contract
        active_contract = RentalContract.objects.create(
            contract_number='RNT-ACT-1',
            client_name='GUPCO',
            rig_name='Rig-1',
            day_rate_usd=Decimal('1000.00'),
            start_date=date(2026, 1, 1),
            status=RentalContract.ContractStatus.ACTIVE,
        )
        active_contract.tools.add(self.tool)

        # Attempt to create second active contract with same tool in admin form
        form = RentalContractAdminForm(data={
            'contract_number': 'RNT-CONFLICT',
            'client_name': 'Petrobel',
            'rig_name': 'Rig-2',
            'day_rate_usd': '1200.00',
            'mob_fee_usd': '0.00',
            'demob_fee_usd': '0.00',
            'start_date': '2026-02-01',
            'status': 'ACTIVE',
            'tools': [self.tool.pk],
        })
        self.assertFalse(form.is_valid())
        self.assertIn('tools', form.errors)
        self.assertIn('already allocated to active contract', form.errors['tools'][0])

        # Test expired tool assignment
        expired_tool = DrillingTool.objects.create(
            serial_number='SN-EXPIRED-TEST',
            tool_type=DrillingTool.ToolType.HWDP,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            status=DrillingTool.ToolStatus.INSPECTION_DUE,
            inspection_expiry_date=date(2025, 1, 1),
        )
        form_expired = RentalContractAdminForm(data={
            'contract_number': 'RNT-EXPIRED',
            'client_name': 'Petrobel',
            'rig_name': 'Rig-3',
            'day_rate_usd': '1200.00',
            'mob_fee_usd': '0.00',
            'demob_fee_usd': '0.00',
            'start_date': '2026-02-01',
            'status': 'ACTIVE',
            'tools': [expired_tool.pk],
        })
        self.assertFalse(form_expired.is_valid())
        self.assertIn('tools', form_expired.errors)
        self.assertIn('NDT inspection expired', form_expired.errors['tools'][0])

    def test_contract_total_logistics_fees_property(self):
        contract = RentalContract(
            contract_number='RNT-FEES',
            client_name='Test',
            rig_name='Rig',
            day_rate_usd=Decimal('1000.00'),
            mob_fee_usd=Decimal('7500.00'),
            demob_fee_usd=Decimal('6500.00'),
            start_date=date(2026, 1, 1),
        )
        self.assertEqual(contract.total_logistics_fees_usd, Decimal('14000.00'))


class DrillingRentalsViewsAndAdminTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.branch = Branch.objects.create(code='CAI-HQ', name='Cairo HQ')
        self.user = User.objects.create_user(
            username='ops_admin',
            email='ops@alnada.com',
            password='securepassword',
            role=User.Role.ADMIN,
            branch=self.branch,
            is_staff=True,
            is_superuser=True,
        )
        self.tool = DrillingTool.objects.create(
            serial_number='SN-DP-VIEW-101',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50 (4-1/2 IF)',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo HQ Logistics Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        self.contract = RentalContract.objects.create(
            contract_number='RNT-VIEW-2026',
            client_name='Belayim Petroleum (Petrobel)',
            rig_name='EDC-54',
            day_rate_usd=Decimal('1850.00'),
            start_date=timezone.now().date(),
            status=RentalContract.ContractStatus.ACTIVE,
        )
        self.contract.tools.add(self.tool)

    def test_contract_list_view_authenticated(self):
        self.client.login(username='ops_admin', password='securepassword')
        response = self.client.get(reverse('drilling_rentals:contract_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'RNT-VIEW-2026')
        self.assertContains(response, 'Belayim Petroleum')
        self.assertContains(response, 'EDC-54')

    def test_contract_search_and_filters_empty_results(self):
        self.client.login(username='ops_admin', password='securepassword')
        # Search non-existent
        response = self.client.get(reverse('drilling_rentals:contract_list'), {'search': 'NON_EXISTENT_OPERATOR'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'No rental contracts found')

        # Filter tools non-existent
        response_tools = self.client.get(reverse('drilling_rentals:tool_list'), {'search': 'UNKNOWN_SERIAL'})
        self.assertEqual(response_tools.status_code, 200)
        self.assertContains(response_tools, 'No drilling tools found')

    def test_contract_detail_view_authenticated(self):
        self.client.login(username='ops_admin', password='securepassword')
        response = self.client.get(reverse('drilling_rentals:contract_detail', args=[self.contract.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'RNT-VIEW-2026')
        self.assertContains(response, 'SN-DP-VIEW-101')
        self.assertContains(response, '1,850.00')

    def test_tool_list_view_authenticated(self):
        self.client.login(username='ops_admin', password='securepassword')
        response = self.client.get(reverse('drilling_rentals:tool_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'SN-DP-VIEW-101')
        self.assertContains(response, 'NC50 (4-1/2 IF)')

    def test_views_require_authentication(self):
        resp_list = self.client.get(reverse('drilling_rentals:contract_list'))
        self.assertEqual(resp_list.status_code, 302)
        resp_detail = self.client.get(reverse('drilling_rentals:contract_detail', args=[self.contract.pk]))
        self.assertEqual(resp_detail.status_code, 302)
        resp_tools = self.client.get(reverse('drilling_rentals:tool_list'))
        self.assertEqual(resp_tools.status_code, 302)

    def test_django_admin_changelist_endpoints(self):
        self.client.login(username='ops_admin', password='securepassword')
        endpoints = [
            '/admin/drilling_rentals/drillingtool/',
            '/admin/drilling_rentals/rentalcontract/',
            '/admin/drilling_rentals/toolinspectioncert/',
            '/admin/drilling_rentals/mobilizationticket/',
        ]
        for url in endpoints:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"Admin endpoint failed: {url}")

    def test_contract_list_pagination(self):
        self.client.login(username='ops_admin', password='securepassword')
        # Create 22 additional contracts so total > 20
        contracts_to_create = [
            RentalContract(
                contract_number=f'RNT-PAGE-{i:03d}',
                client_name='Test Client',
                rig_name=f'Rig-{i}',
                day_rate_usd=Decimal('1000.00'),
                start_date=timezone.now().date(),
            )
            for i in range(22)
        ]
        RentalContract.objects.bulk_create(contracts_to_create)

        response = self.client.get(reverse('drilling_rentals:contract_list'))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['is_paginated'])
        self.assertContains(response, 'Showing')
        self.assertContains(response, 'Page 1 of')
        self.assertContains(response, 'Next')

        # Request page 2
        response_page2 = self.client.get(reverse('drilling_rentals:contract_list'), {'page': 2})
        self.assertEqual(response_page2.status_code, 200)
        self.assertContains(response_page2, 'Previous')
        self.assertContains(response_page2, 'Page 2 of')

    def test_ticket_print_view(self):
        ticket = MobilizationTicket.objects.create(
            ticket_number='MOB-TEST-001',
            contract=self.contract,
            origin='Cairo Free Zone Logistics Hub',
            destination='Rig EDC-54 (Gulf of Suez)',
            driver_name='Ahmed Mansour',
            truck_plate='TRK-9921',
            receiving_engineer='Eng. Tarek Fathi',
            status=MobilizationTicket.TicketStatus.DELIVERED,
        )
        ticket.tools.add(self.tool)

        # Unauthenticated redirect
        resp_unauth = self.client.get(reverse('drilling_rentals:ticket_print', kwargs={'pk': ticket.pk}))
        self.assertEqual(resp_unauth.status_code, 302)

        # Authenticated view
        self.client.login(username='ops_admin', password='securepassword')
        resp = self.client.get(reverse('drilling_rentals:ticket_print', kwargs={'pk': ticket.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'MOB-TEST-001')
        self.assertContains(resp, 'AL NADA OIL SERVICES')
        self.assertContains(resp, 'alnada-logo.png')
        self.assertContains(resp, 'Belayim Petroleum (Petrobel)')
        self.assertContains(resp, 'EDC-54')
        self.assertContains(resp, 'Ahmed Mansour')
        self.assertContains(resp, 'TRK-9921')
        self.assertContains(resp, 'Eng. Tarek Fathi')
        self.assertContains(resp, 'SN-DP-VIEW-101')
        self.assertContains(resp, 'Dispatched By')
        self.assertContains(resp, 'Transport Carrier')
        self.assertContains(resp, 'Received & Accepted By')

    def test_ticket_print_view_with_many_tubulars_no_n_plus_one(self):
        """Ticket print view with 20 tools must render cleanly without N+1 certificate queries."""
        ticket = MobilizationTicket.objects.create(
            ticket_number='MOB-MULTI-20',
            contract=self.contract,
            origin='Cairo Free Zone Hub',
            destination='Rig Petrobel-09',
            driver_name='Mahmoud Transport',
            truck_plate='PLT-8833',
            receiving_engineer='Eng. Amr Salah',
            status=MobilizationTicket.TicketStatus.IN_TRANSIT,
        )
        tools = []
        for i in range(20):
            t = DrillingTool.objects.create(
                serial_number=f'SN-MULTI-{i:03d}',
                tool_type=DrillingTool.ToolType.DRILL_PIPE,
                api_connection='NC50',
                grade='S-135',
                outer_diameter=Decimal('5.000'),
                inspection_expiry_date=date(2028, 1, 1),
                status=DrillingTool.ToolStatus.ON_RENT,
            )
            ToolInspectionCert.objects.create(
                tool=t,
                certificate_number=f'CERT-MULTI-{i:03d}',
                inspection_agency='TUV',
                test_date=date(2026, 1, 1),
                expiry_date=date(2027, 1, 1),
                result=ToolInspectionCert.CertResult.PASSED,
            )
            tools.append(t)
        ticket.tools.set(tools)

        self.client.login(username='ops_admin', password='securepassword')
        with self.assertNumQueries(6):  # session, user, ticket+contract, tools, certs, active_branch
            resp = self.client.get(reverse('drilling_rentals:ticket_print', kwargs={'pk': ticket.pk}))
        self.assertEqual(resp.status_code, 200)

        self.assertContains(resp, 'MOB-MULTI-20')
        self.assertContains(resp, 'Total Dispatched: 20 Item(s)')
        self.assertContains(resp, 'SN-MULTI-019')

    def test_mobilization_ticket_admin_has_print_action(self):
        """MobilizationTicket changelist in admin must have clickable Print manifest action."""
        ticket = MobilizationTicket.objects.create(
            ticket_number='MOB-ADMIN-BTN',
            contract=self.contract,
            origin='Cairo Free Zone Hub',
            destination='Rig EDC-54',
            driver_name='Driver Test',
            truck_plate='PLT-001',
            receiving_engineer='Eng. Test',
            status=MobilizationTicket.TicketStatus.PREPARED,
        )
        self.client.login(username='ops_admin', password='securepassword')
        resp = self.client.get('/admin/drilling_rentals/mobilizationticket/')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f'/rentals/tickets/{ticket.pk}/print/')
        self.assertContains(resp, 'Print')

    def test_tool_list_strictly_scoped_to_active_branch_in_session(self):
        """Tool list must strictly scope tools based on active_branch_id in session."""
        branch_fz = Branch.objects.create(code='CAI-FZ-01', name='Cairo Free Zone Logistics Yard', is_active=True)
        branch_hq = Branch.objects.create(code='CAI-HQ-01', name='Cairo Maadi HQ', is_active=True)

        tool_fz = DrillingTool.objects.create(
            serial_number='SN-TEST-FZ-01',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo Free Zone Logistics Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_hq = DrillingTool.objects.create(
            serial_number='SN-TEST-HQ-02',
            tool_type=DrillingTool.ToolType.HWDP,
            api_connection='NC50',
            grade='4145H Mod',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo Maadi HQ',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')

        # 1. Active branch = Free Zone
        session = self.client.session
        session['active_branch_id'] = branch_fz.pk
        session.save()

        resp_fz = self.client.get(reverse('drilling_rentals:tool_list'))
        self.assertEqual(resp_fz.status_code, 200)
        self.assertEqual(resp_fz.context['active_branch'], branch_fz)
        tools_fz = list(resp_fz.context['tools'])
        serials_fz = [t.serial_number for t in tools_fz]
        self.assertIn('SN-TEST-FZ-01', serials_fz)
        self.assertNotIn('SN-TEST-HQ-02', serials_fz)
        self.assertContains(resp_fz, 'SN-TEST-FZ-01')
        self.assertNotContains(resp_fz, 'SN-TEST-HQ-02')

        # 2. Active branch = HQ (switching session updates the table content)
        session['active_branch_id'] = branch_hq.pk
        session.save()

        resp_hq = self.client.get(reverse('drilling_rentals:tool_list'))
        self.assertEqual(resp_hq.status_code, 200)
        self.assertEqual(resp_hq.context['active_branch'], branch_hq)
        tools_hq = list(resp_hq.context['tools'])
        serials_hq = [t.serial_number for t in tools_hq]
        self.assertIn('SN-TEST-HQ-02', serials_hq)
        self.assertNotIn('SN-TEST-FZ-01', serials_hq)
        self.assertContains(resp_hq, 'SN-TEST-HQ-02')
        self.assertNotContains(resp_hq, 'SN-TEST-FZ-01')

    def test_tool_list_no_toggle_allows_viewing_all_branches(self):
        """No parameter (e.g. in_yard=0, all=1) or control bypasses active branch scoping."""
        branch_fz = Branch.objects.create(code='CAI-FZ-99', name='Cairo Free Zone Yard', is_active=True)
        branch_hq = Branch.objects.create(code='CAI-HQ-99', name='Cairo Maadi HQ', is_active=True)

        tool_fz = DrillingTool.objects.create(
            serial_number='SN-SCOPED-FZ-99',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo Free Zone Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_hq = DrillingTool.objects.create(
            serial_number='SN-SCOPED-HQ-99',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo Maadi HQ',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session
        session['active_branch_id'] = branch_fz.pk
        session.save()

        # Attempt to pass query parameters trying to view all tools
        for attempt_query in [{'in_yard': '0'}, {'all': '1'}, {'scope': 'all'}, {'branch': ''}]:
            resp = self.client.get(reverse('drilling_rentals:tool_list'), attempt_query)
            self.assertEqual(resp.status_code, 200)
            serials = [t.serial_number for t in resp.context['tools']]
            self.assertIn('SN-SCOPED-FZ-99', serials)
            self.assertNotIn('SN-SCOPED-HQ-99', serials)
            self.assertNotContains(resp, 'SN-SCOPED-HQ-99')

    def test_tool_list_single_branch_in_database_filters_strictly(self):
        """When only one branch exists in the database, non-matching tools must still be strictly filtered out."""
        # Ensure only self.branch (Cairo HQ) exists for this check
        Branch.objects.exclude(pk=self.branch.pk).delete()
        self.assertEqual(Branch.objects.count(), 1)

        foreign_tool = DrillingTool.objects.create(
            serial_number='SN-FOREIGN-ALX-001',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Alexandria Port Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        resp = self.client.get(reverse('drilling_rentals:tool_list'))
        self.assertEqual(resp.status_code, 200)
        serials = [t.serial_number for t in resp.context['tools']]
        self.assertIn(self.tool.serial_number, serials)
        self.assertNotIn('SN-FOREIGN-ALX-001', serials)
        self.assertNotContains(resp, 'SN-FOREIGN-ALX-001')

    def test_returned_mobilization_ticket_does_not_leak_to_old_origin_branch(self):
        """A tool returned to Suez Yard must not appear in Cairo Free Zone fleet despite past returned ticket."""
        branch_fz = Branch.objects.create(code='CAI-FZ-HIST', name='Cairo Free Zone Hub', is_active=True)
        branch_suez = Branch.objects.create(code='SUZ-HIST', name='Suez Yard', is_active=True)

        tool = DrillingTool.objects.create(
            serial_number='SN-DEMOB-SUEZ-01',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Suez Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        ticket = MobilizationTicket.objects.create(
            ticket_number='MOB-HIST-001',
            contract=self.contract,
            origin='Cairo Free Zone Hub',
            destination='Rig EDC-54',
            status=MobilizationTicket.TicketStatus.RETURNED,
        )
        ticket.tools.add(tool)
        # Tool is transferred / physically stationed in Suez Yard following return
        tool.current_location = 'Suez Yard'
        tool.status = DrillingTool.ToolStatus.AVAILABLE
        tool.save()
        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # 1. Active branch = Free Zone: tool in Suez must NOT leak into Free Zone
        session['active_branch_id'] = branch_fz.pk
        session.save()
        resp_fz = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_fz = [t.serial_number for t in resp_fz.context['tools']]
        self.assertNotIn('SN-DEMOB-SUEZ-01', serials_fz)
        self.assertNotContains(resp_fz, 'SN-DEMOB-SUEZ-01')

        # 2. Active branch = Suez: tool must properly appear in Suez
        session['active_branch_id'] = branch_suez.pk
        session.save()
        resp_suez = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_suez = [t.serial_number for t in resp_suez.context['tools']]
        self.assertIn('SN-DEMOB-SUEZ-01', serials_suez)
        self.assertContains(resp_suez, 'SN-DEMOB-SUEZ-01')

    def test_custom_named_branch_and_code_scoping(self):
        """Custom-named branch (e.g. Sinai Ras Budran Base) matches tools in yard and on-rent dispatches."""
        branch_sinai = Branch.objects.create(
            code='SIN-BASE',
            name='Sinai Ras Budran Base',
            is_active=True,
        )
        tool_sinai_yard = DrillingTool.objects.create(
            serial_number='SN-SINAI-YARD-01',
            tool_type=DrillingTool.ToolType.DRILL_COLLAR,
            api_connection='6-5/8 REG',
            grade='4145H Mod',
            outer_diameter=Decimal('8.000'),
            current_location='Sinai Ras Budran Base Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_sinai_on_rent = DrillingTool.objects.create(
            serial_number='SN-SINAI-RENT-02',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Offshore Rig Belayim-4',
            status=DrillingTool.ToolStatus.ON_RENT,
        )
        ticket_sinai = MobilizationTicket.objects.create(
            ticket_number='MOB-SINAI-001',
            contract=self.contract,
            origin='Sinai Ras Budran Base Yard',
            destination='Offshore Rig Belayim-4',
            status=MobilizationTicket.TicketStatus.DELIVERED,
        )
        ticket_sinai.tools.add(tool_sinai_on_rent)

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session
        session['active_branch_id'] = branch_sinai.pk
        session.save()

        resp = self.client.get(reverse('drilling_rentals:tool_list'))
        self.assertEqual(resp.status_code, 200)
        serials = [t.serial_number for t in resp.context['tools']]
        self.assertIn('SN-SINAI-YARD-01', serials)
        self.assertIn('SN-SINAI-RENT-02', serials)
        self.assertNotIn(self.tool.serial_number, serials)

    def test_on_rent_tool_location_in_gulf_of_suez_does_not_leak_to_suez_yard(self):
        """A tool dispatched from Free Zone to Rig in Gulf of Suez must belong to Free Zone and not Suez Yard."""
        branch_fz = Branch.objects.create(code='CAI-FZ-SUEZ-TEST', name='Cairo Free Zone Hub', is_active=True)
        branch_suez = Branch.objects.create(code='SUZ-SUEZ-TEST', name='Suez Yard', is_active=True)

        tool_on_rig = DrillingTool.objects.create(
            serial_number='SN-RIG-GULF-OF-SUEZ-01',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Rig EDC-54 (Ras Shukheir Yard, Gulf of Suez)',
            status=DrillingTool.ToolStatus.ON_RENT,
        )
        ticket = MobilizationTicket.objects.create(
            ticket_number='MOB-FZ-GULF-001',
            contract=self.contract,
            origin='Cairo Free Zone Hub',
            destination='Rig EDC-54 (Ras Shukheir Yard, Gulf of Suez)',
            status=MobilizationTicket.TicketStatus.DELIVERED,
        )
        ticket.tools.add(tool_on_rig)

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # 1. Cairo Free Zone: owns the tool and must see it
        session['active_branch_id'] = branch_fz.pk
        session.save()
        resp_fz = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_fz = [t.serial_number for t in resp_fz.context['tools']]
        self.assertIn('SN-RIG-GULF-OF-SUEZ-01', serials_fz)

        # 2. Suez Yard: must NOT see the tool despite rig location string containing 'Gulf of Suez'
        session['active_branch_id'] = branch_suez.pk
        session.save()
        resp_suez = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_suez = [t.serial_number for t in resp_suez.context['tools']]
        self.assertNotIn('SN-RIG-GULF-OF-SUEZ-01', serials_suez)
        self.assertNotContains(resp_suez, 'SN-RIG-GULF-OF-SUEZ-01')

    def test_tool_list_malformed_active_branch_id_in_session_handled_gracefully(self):
        """Malformed or non-numeric active_branch_id in session must not raise ValueError 500."""
        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session
        session['active_branch_id'] = 'invalid_non_numeric_id'
        session.save()

        resp = self.client.get(reverse('drilling_rentals:tool_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['active_branch'], self.branch)

    def test_generic_facility_stop_words_do_not_leak_cross_branch(self):
        """Generic descriptor 'operational' must not leak Suez Operational Yard tools into Ras Gharib Operational Yard."""
        branch_ras = Branch.objects.create(code='RGB-01', name='Ras Gharib Operational Yard', is_active=True)
        branch_suez = Branch.objects.create(code='SUZ-OP-01', name='Suez Operational Yard', is_active=True)

        tool_ras = DrillingTool.objects.create(
            serial_number='SN-RAS-GHARIB-001',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Ras Gharib Operational Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_suez = DrillingTool.objects.create(
            serial_number='SN-SUEZ-OP-002',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Suez Operational Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # 1. Ras Gharib Operational Yard must see tool_ras and NOT tool_suez
        session['active_branch_id'] = branch_ras.pk
        session.save()
        resp_ras = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_ras = [t.serial_number for t in resp_ras.context['tools']]
        self.assertIn('SN-RAS-GHARIB-001', serials_ras)
        self.assertNotIn('SN-SUEZ-OP-002', serials_ras)
        self.assertNotContains(resp_ras, 'SN-SUEZ-OP-002')

        # 2. Suez Operational Yard must see tool_suez and NOT tool_ras
        session['active_branch_id'] = branch_suez.pk
        session.save()
        resp_suez = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_suez = [t.serial_number for t in resp_suez.context['tools']]
        self.assertIn('SN-SUEZ-OP-002', serials_suez)
        self.assertNotIn('SN-RAS-GHARIB-001', serials_suez)
        self.assertNotContains(resp_suez, 'SN-RAS-GHARIB-001')

    def test_generic_port_stop_word_does_not_leak_cross_branch(self):
        """Generic descriptor 'port' must not leak Port Said Base Yard tools into Alexandria Port Base."""
        branch_alx = Branch.objects.create(code='ALX-PORT-01', name='Alexandria Port Base', is_active=True)
        branch_pts = Branch.objects.create(code='PTS-PORT-01', name='Port Said Base Yard', is_active=True)

        tool_alx = DrillingTool.objects.create(
            serial_number='SN-ALX-PORT-001',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Alexandria Port Base',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_pts = DrillingTool.objects.create(
            serial_number='SN-PTS-PORT-002',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Port Said Base Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # 1. Alexandria Port Base must see tool_alx and NOT tool_pts
        session['active_branch_id'] = branch_alx.pk
        session.save()
        resp_alx = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_alx = [t.serial_number for t in resp_alx.context['tools']]
        self.assertIn('SN-ALX-PORT-001', serials_alx)
        self.assertNotIn('SN-PTS-PORT-002', serials_alx)
        self.assertNotContains(resp_alx, 'SN-PTS-PORT-002')

        # 2. Port Said Base Yard must see tool_pts and NOT tool_alx
        session['active_branch_id'] = branch_pts.pk
        session.save()
        resp_pts = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_pts = [t.serial_number for t in resp_pts.context['tools']]
        self.assertIn('SN-PTS-PORT-002', serials_pts)
        self.assertNotIn('SN-ALX-PORT-001', serials_pts)
        self.assertNotContains(resp_pts, 'SN-ALX-PORT-001')

    def test_maintenance_and_inspection_due_tools_strictly_scoped(self):
        """Tools in maintenance or inspection due in yard strictly appear in their yard and not foreign branches."""
        branch_fz = Branch.objects.create(code='CAI-FZ-MAINT', name='Cairo Free Zone Hub', is_active=True)
        branch_suez = Branch.objects.create(code='SUZ-MAINT', name='Suez Yard', is_active=True)

        tool_maint_fz = DrillingTool.objects.create(
            serial_number='SN-FZ-MAINT-01',
            tool_type=DrillingTool.ToolType.ROLLER_REAMER,
            api_connection='4-1/2 IF',
            grade='4145H Mod',
            outer_diameter=Decimal('8.500'),
            current_location='Cairo Free Zone Hub Yard',
            status=DrillingTool.ToolStatus.MAINTENANCE,
        )
        tool_insp_suez = DrillingTool.objects.create(
            serial_number='SN-SUZ-INSP-02',
            tool_type=DrillingTool.ToolType.DRILL_COLLAR,
            api_connection='6-5/8 REG',
            grade='4145H Mod',
            outer_diameter=Decimal('8.000'),
            current_location='Suez Yard',
            status=DrillingTool.ToolStatus.INSPECTION_DUE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # 1. Cairo Free Zone: sees tool_maint_fz, does not see tool_insp_suez
        session['active_branch_id'] = branch_fz.pk
        session.save()
        resp_fz = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_fz = [t.serial_number for t in resp_fz.context['tools']]
        self.assertIn('SN-FZ-MAINT-01', serials_fz)
        self.assertNotIn('SN-SUZ-INSP-02', serials_fz)
        self.assertContains(resp_fz, 'SN-FZ-MAINT-01')
        self.assertNotContains(resp_fz, 'SN-SUZ-INSP-02')

        # 2. Suez Yard: sees tool_insp_suez, does not see tool_maint_fz
        session['active_branch_id'] = branch_suez.pk
        session.save()
        resp_suez = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_suez = [t.serial_number for t in resp_suez.context['tools']]
        self.assertIn('SN-SUZ-INSP-02', serials_suez)
        self.assertNotIn('SN-FZ-MAINT-01', serials_suez)
        self.assertContains(resp_suez, 'SN-SUZ-INSP-02')
        self.assertNotContains(resp_suez, 'SN-FZ-MAINT-01')

    def test_free_zone_branches_do_not_leak_cross_branch(self):
        """Alexandria Free Zone Base must strictly exclude tools located in Cairo Free Zone Hub."""
        branch_alx_fz = Branch.objects.create(code='ALX-FZ-01', name='Alexandria Free Zone Base', is_active=True)
        branch_cai_fz = Branch.objects.create(code='CAI-FZ-DIST', name='Cairo Free Zone Logistics Hub', is_active=True)

        tool_alx = DrillingTool.objects.create(
            serial_number='SN-ALX-FZ-TEST-01',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Alexandria Free Zone Base Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_cai = DrillingTool.objects.create(
            serial_number='SN-CAI-FZ-TEST-02',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo Free Zone Logistics Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # Alexandria Free Zone: sees only tool_alx
        session['active_branch_id'] = branch_alx_fz.pk
        session.save()
        resp_alx = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_alx = [t.serial_number for t in resp_alx.context['tools']]
        self.assertIn('SN-ALX-FZ-TEST-01', serials_alx)
        self.assertNotIn('SN-CAI-FZ-TEST-02', serials_alx)
        self.assertNotContains(resp_alx, 'SN-CAI-FZ-TEST-02')

        # Cairo Free Zone: sees only tool_cai
        session['active_branch_id'] = branch_cai_fz.pk
        session.save()
        resp_cai = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_cai = [t.serial_number for t in resp_cai.context['tools']]
        self.assertIn('SN-CAI-FZ-TEST-02', serials_cai)
        self.assertNotIn('SN-ALX-FZ-TEST-01', serials_cai)
        self.assertNotContains(resp_cai, 'SN-ALX-FZ-TEST-01')

    def test_regional_branches_same_governorate_do_not_leak(self):
        """North Sinai Yard and South Sinai Yard must not leak equipment to each other."""
        branch_ns = Branch.objects.create(code='NS-01', name='North Sinai Yard', is_active=True)
        branch_ss = Branch.objects.create(code='SS-01', name='South Sinai Yard', is_active=True)

        tool_ns = DrillingTool.objects.create(
            serial_number='SN-NS-TEST-01',
            tool_type=DrillingTool.ToolType.HWDP,
            api_connection='NC50',
            grade='4145H Mod',
            outer_diameter=Decimal('5.000'),
            current_location='North Sinai Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_ss = DrillingTool.objects.create(
            serial_number='SN-SS-TEST-02',
            tool_type=DrillingTool.ToolType.HWDP,
            api_connection='NC50',
            grade='4145H Mod',
            outer_diameter=Decimal('5.000'),
            current_location='South Sinai Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # North Sinai
        session['active_branch_id'] = branch_ns.pk
        session.save()
        resp_ns = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_ns = [t.serial_number for t in resp_ns.context['tools']]
        self.assertIn('SN-NS-TEST-01', serials_ns)
        self.assertNotIn('SN-SS-TEST-02', serials_ns)
        self.assertNotContains(resp_ns, 'SN-SS-TEST-02')

        # South Sinai
        session['active_branch_id'] = branch_ss.pk
        session.save()
        resp_ss = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_ss = [t.serial_number for t in resp_ss.context['tools']]
        self.assertIn('SN-SS-TEST-02', serials_ss)
        self.assertNotIn('SN-NS-TEST-01', serials_ss)
        self.assertNotContains(resp_ss, 'SN-NS-TEST-01')

    def test_headquarters_branches_do_not_leak_cross_city(self):
        """Alexandria Headquarters must strictly exclude Cairo Headquarters / Maadi equipment."""
        branch_alx_hq = Branch.objects.create(code='ALX-HQ', name='Alexandria Headquarters', is_active=True)
        branch_cai_hq = Branch.objects.create(code='CAI-HQ-DIST', name='Cairo Headquarters', is_active=True)

        tool_alx_hq = DrillingTool.objects.create(
            serial_number='SN-ALX-HQ-01',
            tool_type=DrillingTool.ToolType.DRILL_COLLAR,
            api_connection='6-5/8 REG',
            grade='4145H Mod',
            outer_diameter=Decimal('8.000'),
            current_location='Alexandria Headquarters Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_cai_hq = DrillingTool.objects.create(
            serial_number='SN-CAI-HQ-02',
            tool_type=DrillingTool.ToolType.DRILL_COLLAR,
            api_connection='6-5/8 REG',
            grade='4145H Mod',
            outer_diameter=Decimal('8.000'),
            current_location='Cairo Maadi HQ',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # Alexandria HQ
        session['active_branch_id'] = branch_alx_hq.pk
        session.save()
        resp_alx = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_alx = [t.serial_number for t in resp_alx.context['tools']]
        self.assertIn('SN-ALX-HQ-01', serials_alx)
        self.assertNotIn('SN-CAI-HQ-02', serials_alx)
        self.assertNotContains(resp_alx, 'SN-CAI-HQ-02')

        # Cairo HQ
        session['active_branch_id'] = branch_cai_hq.pk
        session.save()
        resp_cai = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_cai = [t.serial_number for t in resp_cai.context['tools']]
        self.assertIn('SN-CAI-HQ-02', serials_cai)
        self.assertNotIn('SN-ALX-HQ-01', serials_cai)
        self.assertNotContains(resp_cai, 'SN-ALX-HQ-01')

    def test_distinct_facilities_same_city_do_not_leak(self):
        """Alexandria Abu Qir Base and Alexandria Port Base must not leak tools to each other."""
        branch_abu = Branch.objects.create(code='ALX-ABU-01', name='Alexandria Abu Qir Base', is_active=True)
        branch_port = Branch.objects.create(code='ALX-PORT-TEST', name='Alexandria Port Base', is_active=True)

        tool_abu = DrillingTool.objects.create(
            serial_number='SN-ALX-ABU-01',
            tool_type=DrillingTool.ToolType.STABILIZER,
            api_connection='4-1/2 IF',
            grade='4145H Mod',
            outer_diameter=Decimal('8.500'),
            current_location='Alexandria Abu Qir Base Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool_port = DrillingTool.objects.create(
            serial_number='SN-ALX-PORT-TEST-02',
            tool_type=DrillingTool.ToolType.STABILIZER,
            api_connection='4-1/2 IF',
            grade='4145H Mod',
            outer_diameter=Decimal('8.500'),
            current_location='Alexandria Port Base Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='ops_admin', password='securepassword')
        session = self.client.session

        # Abu Qir Base
        session['active_branch_id'] = branch_abu.pk
        session.save()
        resp_abu = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_abu = [t.serial_number for t in resp_abu.context['tools']]
        self.assertIn('SN-ALX-ABU-01', serials_abu)
        self.assertNotIn('SN-ALX-PORT-TEST-02', serials_abu)
        self.assertNotContains(resp_abu, 'SN-ALX-PORT-TEST-02')

        # Port Base
        session['active_branch_id'] = branch_port.pk
        session.save()
        resp_port = self.client.get(reverse('drilling_rentals:tool_list'))
        serials_port = [t.serial_number for t in resp_port.context['tools']]
        self.assertIn('SN-ALX-PORT-TEST-02', serials_port)
        self.assertNotIn('SN-ALX-ABU-01', serials_port)
        self.assertNotContains(resp_port, 'SN-ALX-ABU-01')





