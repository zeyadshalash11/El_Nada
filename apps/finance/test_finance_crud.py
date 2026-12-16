"""
Comprehensive CRUD and Anti-Admin Test Suite for Al Nada ERP Financial Management.
Tests all 8 standalone commercial service streams from the perspective of standard
non-staff field workers (is_staff=False) and financial accountants:
1. Equipment Rental Invoicing
2. Manpower Supply Billing
3. Transport by Trip Billing (بونات النقل)
4. Liquid Hauling by KM Billing
5. Site Maintenance Billing
6. Spare Parts Drop-Ship Supply (with 100% Warehouse Stock Neutrality)
7. Client Invoicing & Receivables (including Line Item modal binding)
8. Supplier Payables (including Line Item modal binding)
"""

from datetime import date, timedelta
from decimal import Decimal
import json

from django.contrib.auth import get_user_model
from django.test import TestCase, Client as HttpClient
from django.urls import reverse

from apps.core.models import Branch
from apps.inventory_supplies.models import InventoryItem, ItemCategory, WarehouseStock
from apps.finance.models import (
    BackToBackDeal,
    Client,
    ClientInvoice,
    InvoiceLineItem,
    PassThroughSupply,
    Project,
    Site,
    Supplier,
    SupplierBill,
    SupplierBillLineItem,
    TimesheetEntry,
    TripTicket,
)

User = get_user_model()


class FinanceStreamCrudTestCase(TestCase):
    """
    Validates complete frontend CRUD workflows and anti-admin guarantees for all 8 service streams.
    """

    def setUp(self):
        # 1. Standard worker (NOT staff, NOT superuser)
        self.worker_user = User.objects.create_user(
            username='field_operator',
            email='operator@alnada-oil.com',
            password='OperatorPassword123!',
            role=User.Role.SITE_ENGINEER,
            is_staff=False,
            is_superuser=False,
        )

        # 2. Financial accountant user
        self.accountant_user = User.objects.create_user(
            username='fin_accountant',
            email='accountant@alnada-oil.com',
            password='AccountantPassword123!',
            role=User.Role.ACCOUNTANT,
            is_staff=False,
            is_superuser=False,
        )

        self.client_worker = HttpClient()
        self.client_worker.login(username='field_operator', password='OperatorPassword123!')

        # Master Data Fixtures
        self.branch = Branch.objects.create(
            code='CAI-FZ-01',
            name='Cairo Free Zone Logistics Hub',
            is_active=True
        )

        self.client_petrobel = Client.objects.create(
            code='CLI-PETROBEL-01',
            name='Petrobel Belayim Petroleum Co.',
            contact_person='Eng. Sameh Adel',
            email='billing@petrobel.org',
            phone='+20 2 2673 1100',
            default_currency='USD',
            payment_terms_days=30,
            is_active=True,
            created_by=self.worker_user
        )

        self.project_sinai = Project.objects.create(
            code='PRJ-SINAI-2026',
            name='Sinai Onshore Rig Mobilization Campaign',
            client=self.client_petrobel,
            branch=self.branch,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            budget_usd=Decimal('1200000.00'),
            status='ACTIVE',
            created_by=self.worker_user
        )

        self.site_abu_rudeis = Site.objects.create(
            code='STE-ABU-RUDEIS-04',
            name='Abu Rudeis Wellpad 4',
            project=self.project_sinai,
            client=self.client_petrobel,
            region='SINAI',
            coordinates='28.8912, 33.1845',
            is_offshore=False,
            created_by=self.worker_user
        )

        self.supplier_oiltech = Supplier.objects.create(
            code='SUP-OILTECH-01',
            name='OilTech Heavy Equipment Ltd',
            supplier_type='EQUIPMENT_RENTAL',
            contact_person='Mr. Karim Nabil',
            email='rentals@oiltech.com',
            phone='+20 2 2750 9900',
            payment_terms_days=45,
            is_active=True,
            created_by=self.worker_user
        )

        self.category_drilling = ItemCategory.objects.create(
            code='CAT-DRILL',
            name='Drilling Tools & Tubulars'
        )

        self.inventory_item = InventoryItem.objects.create(
            item_code='DRL-PUMP-500',
            name='500HP Triplex Mud Pump Fluid End Spares',
            category=self.category_drilling,
            unit_of_measure='PIECE',
            unit_cost=Decimal('4500.00'),
            is_active=True
        )

        self.stock = WarehouseStock.objects.create(
            inventory_item=self.inventory_item,
            branch=self.branch,
            quantity_on_hand=Decimal('10.00'),
        )

    # ==========================================================================
    # ANTI-ADMIN GUARANTEE & ACCESS PERMISSIONS
    # ==========================================================================

    def test_worker_can_access_all_finance_lists_without_admin_redirects(self):
        """
        Verify that a regular non-staff field worker (is_staff=False) can access
        every single Financial Management list view without getting redirected to /admin/.
        """
        endpoints = [
            reverse('finance:dashboard'),
            reverse('finance:equipment_rentals_list'),
            reverse('finance:manpower_supply_list'),
            reverse('finance:transport_trips_list'),
            reverse('finance:liquid_hauling_list'),
            reverse('finance:site_maintenance_list'),
            reverse('finance:spare_parts_list'),
            reverse('finance:client_invoices_list'),
            reverse('finance:supplier_payables_list'),
        ]

        for url in endpoints:
            response = self.client_worker.get(url)
            self.assertEqual(
                response.status_code, 200,
                f"Non-staff worker could not access {url}. Received status {response.status_code}"
            )
            content = response.content.decode('utf-8')
            # Verify no admin redirection occurred
            self.assertFalse('/admin/login' in content, f"Page at {url} leaked admin login reference.")
            self.assertFalse(response.headers.get('Location', '').startswith('/admin/'), f"Redirected to admin for {url}")

    def test_unauthenticated_user_redirected_to_app_login(self):
        """
        Verify unauthenticated requests are sent to standard /accounts/login/, never /admin/login/.
        """
        anon_client = HttpClient()
        url = reverse('finance:equipment_rentals_list')
        response = anon_client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue('/accounts/login/' in response.headers['Location'])
        self.assertFalse('/admin/' in response.headers['Location'])

    # ==========================================================================
    # STREAM 1: Equipment Rental Invoicing CRUD
    # ==========================================================================

    def test_equipment_rental_crud_lifecycle(self):
        # 1. Create deal
        create_url = reverse('finance:equipment_rentals_create')
        deal_data = {
            'deal_number': 'RNT-2026-TEST-001',
            'title': 'High Pressure BOP Stack Rental (10,000 PSI)',
            'client': self.client_petrobel.pk,
            'supplier': self.supplier_oiltech.pk,
            'project': self.project_sinai.pk,
            'site': self.site_abu_rudeis.pk,
            'client_revenue': '25000.00',
            'supplier_cost': '18000.00',
            'currency': 'USD',
            'status': 'ACTIVE',
            'notes': '30-day test rental spread',
        }
        resp = self.client_worker.post(create_url, data=deal_data)
        self.assertRedirects(resp, reverse('finance:equipment_rentals_list'))

        deal = BackToBackDeal.objects.get(deal_number='RNT-2026-TEST-001')
        self.assertEqual(deal.deal_type, 'EQUIPMENT_SUBLEASE')
        self.assertEqual(deal.client_revenue, Decimal('25000.00'))
        self.assertEqual(deal.supplier_cost, Decimal('18000.00'))
        self.assertEqual(deal.created_by, self.worker_user)

        # 2. JSON Hydration for Modal Edit
        edit_url = reverse('finance:equipment_rentals_edit', kwargs={'pk': deal.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['deal_number'], 'RNT-2026-TEST-001')
        self.assertEqual(data['client_revenue'], '25000.00')

        # 3. Update deal
        update_data = deal_data.copy()
        update_data['client_revenue'] = '28000.00'
        resp_up = self.client_worker.post(edit_url, data=update_data)
        self.assertRedirects(resp_up, reverse('finance:equipment_rentals_list'))
        deal.refresh_from_db()
        self.assertEqual(deal.client_revenue, Decimal('28000.00'))

        # 4. Delete / Cancel deal
        delete_url = reverse('finance:equipment_rentals_delete', kwargs={'pk': deal.pk})
        resp_del = self.client_worker.post(delete_url, data={'action': 'cancel'})
        self.assertRedirects(resp_del, reverse('finance:equipment_rentals_list'))
        deal.refresh_from_db()
        self.assertEqual(deal.status, 'CANCELLED')

    # ==========================================================================
    # STREAM 2: Manpower Supply Billing CRUD
    # ==========================================================================

    def test_manpower_supply_crud_lifecycle(self):
        create_url = reverse('finance:manpower_supply_create')
        ts_data = {
            'entry_number': 'TS-2026-TEST-01',
            'employee_name': 'Eng. Tamer El-Gamal',
            'role_title': 'Senior Wellsite Geologist',
            'date': '2026-05-10',
            'client': self.client_petrobel.pk,
            'project': self.project_sinai.pk,
            'site': self.site_abu_rudeis.pk,
            'hours_regular': '10.00',
            'hours_overtime': '2.00',
            'day_rate': '800.00',
            'hourly_rate': '60.00',
        }
        resp = self.client_worker.post(create_url, data=ts_data)
        self.assertRedirects(resp, reverse('finance:manpower_supply_list'))

        ts = TimesheetEntry.objects.get(entry_number='TS-2026-TEST-01')
        self.assertEqual(ts.employee_name, 'Eng. Tamer El-Gamal')
        # Billable: 800 + (2 hrs * 60 * 1.5 = 180) = 980.00
        self.assertEqual(ts.calculate_billable_amount(), Decimal('980.00'))

        # JSON hydration
        edit_url = reverse('finance:manpower_supply_edit', kwargs={'pk': ts.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['entry_number'], 'TS-2026-TEST-01')

        # Update
        update_data = ts_data.copy()
        update_data['hours_overtime'] = '4.00'
        resp_up = self.client_worker.post(edit_url, data=update_data)
        self.assertRedirects(resp_up, reverse('finance:manpower_supply_list'))
        ts.refresh_from_db()
        self.assertEqual(ts.hours_overtime, Decimal('4.00'))
        # 800 + (4 * 60 * 1.5 = 360) = 1160.00
        self.assertEqual(ts.calculate_billable_amount(), Decimal('1160.00'))

        # Delete
        del_url = reverse('finance:manpower_supply_delete', kwargs={'pk': ts.pk})
        resp_del = self.client_worker.post(del_url, data={'action': 'hard_delete'})
        self.assertRedirects(resp_del, reverse('finance:manpower_supply_list'))
        self.assertFalse(TimesheetEntry.objects.filter(pk=ts.pk).exists())

    # ==========================================================================
    # STREAM 3: Transport by Trip Billing CRUD (بونات النقل)
    # ==========================================================================

    def test_transport_by_trip_crud_lifecycle(self):
        create_url = reverse('finance:transport_trips_create')
        trip_data = {
            'ticket_number': 'BON-2026-TEST-01',
            'client': self.client_petrobel.pk,
            'project': self.project_sinai.pk,
            'site': self.site_abu_rudeis.pk,
            'origin': 'Cairo Free Zone Logistics Yard',
            'destination': 'Abu Rudeis Wellpad 4',
            'departure_date': '2026-06-01',
            'arrival_date': '2026-06-02',
            'cargo_type': 'TUBULARS',
            'truck_plate': 'ط ص ع 5521',
            'driver_name': 'Hassan Mostafa',
            'base_trip_charge': '3200.00',
        }
        resp = self.client_worker.post(create_url, data=trip_data)
        self.assertRedirects(resp, reverse('finance:transport_trips_list'))

        ticket = TripTicket.objects.get(ticket_number='BON-2026-TEST-01')
        self.assertEqual(ticket.base_trip_charge, Decimal('3200.00'))
        self.assertEqual(ticket.distance_km, Decimal('0.00'))

        # JSON hydration
        edit_url = reverse('finance:transport_trips_edit', kwargs={'pk': ticket.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['ticket_number'], 'BON-2026-TEST-01')

        # Update
        update_data = trip_data.copy()
        update_data['base_trip_charge'] = '3500.00'
        resp_up = self.client_worker.post(edit_url, data=update_data)
        self.assertRedirects(resp_up, reverse('finance:transport_trips_list'))
        ticket.refresh_from_db()
        self.assertEqual(ticket.base_trip_charge, Decimal('3500.00'))

        # Delete
        del_url = reverse('finance:transport_trips_delete', kwargs={'pk': ticket.pk})
        resp_del = self.client_worker.post(del_url, data={'action': 'hard_delete'})
        self.assertRedirects(resp_del, reverse('finance:transport_trips_list'))
        self.assertFalse(TripTicket.objects.filter(pk=ticket.pk).exists())

    # ==========================================================================
    # STREAM 4: Liquid Hauling by KM Billing CRUD
    # ==========================================================================

    def test_liquid_hauling_crud_lifecycle(self):
        create_url = reverse('finance:liquid_hauling_create')
        tanker_data = {
            'ticket_number': 'LIQ-2026-TEST-01',
            'client': self.client_petrobel.pk,
            'project': self.project_sinai.pk,
            'site': self.site_abu_rudeis.pk,
            'origin': 'Suez Desalination Plant',
            'destination': 'Abu Rudeis Rig Camp',
            'departure_date': '2026-06-05',
            'arrival_date': '2026-06-05',
            'cargo_type': 'POTABLE_WATER',
            'truck_plate': 'ن ف ل 8892',
            'driver_name': 'Maged Youssef',
            'start_odometer_km': '110200.0',
            'end_odometer_km': '110550.0',
            'distance_km': '350.0',
            'rate_per_km': '4.50',
            'base_trip_charge': '500.00',
        }
        resp = self.client_worker.post(create_url, data=tanker_data)
        self.assertRedirects(resp, reverse('finance:liquid_hauling_list'))

        tanker = TripTicket.objects.get(ticket_number='LIQ-2026-TEST-01')
        self.assertEqual(tanker.distance_km, Decimal('350.0'))
        self.assertEqual(tanker.rate_per_km, Decimal('4.50'))
        # 500 base + (350 * 4.5 = 1575) = 2075.00
        self.assertEqual(tanker.calculate_trip_cost(), Decimal('2075.00'))

        # JSON hydration
        edit_url = reverse('finance:liquid_hauling_edit', kwargs={'pk': tanker.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['ticket_number'], 'LIQ-2026-TEST-01')

        # Update
        update_data = tanker_data.copy()
        update_data['end_odometer_km'] = '110600.0'
        update_data['distance_km'] = '400.0'
        resp_up = self.client_worker.post(edit_url, data=update_data)
        self.assertRedirects(resp_up, reverse('finance:liquid_hauling_list'))
        tanker.refresh_from_db()
        self.assertEqual(tanker.distance_km, Decimal('400.0'))
        # 500 + (400 * 4.5 = 1800) = 2300.00
        self.assertEqual(tanker.calculate_trip_cost(), Decimal('2300.00'))

        # Delete
        del_url = reverse('finance:liquid_hauling_delete', kwargs={'pk': tanker.pk})
        resp_del = self.client_worker.post(del_url, data={'action': 'hard_delete'})
        self.assertRedirects(resp_del, reverse('finance:liquid_hauling_list'))
        self.assertFalse(TripTicket.objects.filter(pk=tanker.pk).exists())

    # ==========================================================================
    # STREAM 5: Site Maintenance Billing CRUD
    # ==========================================================================

    def test_site_maintenance_crud_lifecycle(self):
        create_url = reverse('finance:site_maintenance_create')
        deal_data = {
            'deal_number': 'MNT-2026-TEST-01',
            'title': 'Caterpillar 3512 Rig Generator Major Overhaul (500hr)',
            'client': self.client_petrobel.pk,
            'supplier': self.supplier_oiltech.pk,
            'project': self.project_sinai.pk,
            'site': self.site_abu_rudeis.pk,
            'client_revenue': '19500.00',
            'supplier_cost': '13200.00',
            'currency': 'USD',
            'status': 'ACTIVE',
            'notes': 'Complete top-end overhaul and valve clearance calibration',
        }
        resp = self.client_worker.post(create_url, data=deal_data)
        self.assertRedirects(resp, reverse('finance:site_maintenance_list'))

        deal = BackToBackDeal.objects.get(deal_number='MNT-2026-TEST-01')
        self.assertEqual(deal.client_revenue, Decimal('19500.00'))
        self.assertEqual(deal.supplier_cost, Decimal('13200.00'))
        self.assertEqual(deal.calculate_gross_profit(), Decimal('6300.00'))

        # JSON hydration
        edit_url = reverse('finance:site_maintenance_edit', kwargs={'pk': deal.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['deal_number'], 'MNT-2026-TEST-01')

        # Update
        update_data = deal_data.copy()
        update_data['client_revenue'] = '21000.00'
        resp_up = self.client_worker.post(edit_url, data=update_data)
        self.assertRedirects(resp_up, reverse('finance:site_maintenance_list'))
        deal.refresh_from_db()
        self.assertEqual(deal.client_revenue, Decimal('21000.00'))

        # Delete
        del_url = reverse('finance:site_maintenance_delete', kwargs={'pk': deal.pk})
        resp_del = self.client_worker.post(del_url, data={'action': 'cancel'})
        self.assertRedirects(resp_del, reverse('finance:site_maintenance_list'))
        deal.refresh_from_db()
        self.assertEqual(deal.status, 'CANCELLED')

    # ==========================================================================
    # STREAM 6: Spare Parts Drop-Ship Supply CRUD & Stock Neutrality
    # ==========================================================================

    def test_spare_parts_drop_ship_stock_neutrality(self):
        """
        Critical invariant: Drop-ship transactions MUST NOT affect warehouse inventory quantities.
        90% of Al Nada spare parts operations are pass-through supplier-to-client.
        """
        initial_stock_qty = self.stock.quantity_on_hand

        create_url = reverse('finance:spare_parts_create')
        pts_data = {
            'transaction_number': 'PTS-2026-TEST-01',
            'supplier': self.supplier_oiltech.pk,
            'client': self.client_petrobel.pk,
            'project': self.project_sinai.pk,
            'site': self.site_abu_rudeis.pk,
            'inventory_item': self.inventory_item.pk,
            'item_description': '500HP Triplex Mud Pump Fluid End Valve Assembly',
            'quantity': '4.00',
            'unit_of_measure': 'EA',
            'supplier_unit_cost': '4200.00',
            'client_unit_price': '5800.00',
            'supplier_po_reference': 'PO-TEST-2026-01',
            'client_delivery_ticket': 'DEL-TEST-881',
            'delivery_date': '2026-06-12',
            'status': 'DELIVERED_TO_SITE',
            'notes': 'Direct supplier delivery to rig site',
        }
        resp = self.client_worker.post(create_url, data=pts_data)
        self.assertRedirects(resp, reverse('finance:spare_parts_list'))

        pts = PassThroughSupply.objects.get(transaction_number='PTS-2026-TEST-01')
        self.assertEqual(pts.quantity, Decimal('4.00'))
        self.assertEqual(pts.supplier_total_cost, Decimal('16800.00'))  # 4 * 4200
        self.assertEqual(pts.client_total_price, Decimal('23200.00'))  # 4 * 5800
        self.assertEqual(pts.calculate_gross_profit(), Decimal('6400.00'))

        # INVARIANT: Stock quantity in warehouse MUST be completely untouched!
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity_on_hand, initial_stock_qty)

        # JSON hydration
        edit_url = reverse('finance:spare_parts_edit', kwargs={'pk': pts.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['transaction_number'], 'PTS-2026-TEST-01')

        # Update
        update_data = pts_data.copy()
        update_data['client_unit_price'] = '6000.00'
        resp_up = self.client_worker.post(edit_url, data=update_data)
        self.assertRedirects(resp_up, reverse('finance:spare_parts_list'))
        pts.refresh_from_db()
        self.assertEqual(pts.client_unit_price, Decimal('6000.00'))
        self.assertEqual(pts.client_total_price, Decimal('24000.00'))

        # Delete
        del_url = reverse('finance:spare_parts_delete', kwargs={'pk': pts.pk})
        resp_del = self.client_worker.post(del_url, data={'action': 'hard_delete'})
        self.assertRedirects(resp_del, reverse('finance:spare_parts_list'))
        self.assertFalse(PassThroughSupply.objects.filter(pk=pts.pk).exists())

        # INVARIANT: Stock quantity is still untouched after deletion!
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity_on_hand, initial_stock_qty)

    # ==========================================================================
    # STREAM 7: Client Invoicing & Receivables CRUD + Line Items
    # ==========================================================================

    def test_client_invoices_and_line_items_crud(self):
        create_url = reverse('finance:client_invoices_create')
        inv_data = {
            'invoice_number': 'INV-2026-TEST-01',
            'client': self.client_petrobel.pk,
            'project': self.project_sinai.pk,
            'site': self.site_abu_rudeis.pk,
            'issue_date': '2026-07-01',
            'due_date': '2026-07-31',
            'currency': 'USD',
            'subtotal': '0.00',
            'tax_rate_percent': '0.00',
            'discount_amount': '0.00',
            'status': 'DRAFT',
            'notes': 'Commercial monthly workover billing',
        }
        resp = self.client_worker.post(create_url, data=inv_data)
        self.assertRedirects(resp, reverse('finance:client_invoices_list'))

        inv = ClientInvoice.objects.get(invoice_number='INV-2026-TEST-01')
        self.assertEqual(inv.status, 'DRAFT')

        # Add Line Item via Modal Sub-Route
        item_create_url = reverse('finance:client_invoices_item_create', kwargs={'invoice_pk': inv.pk})
        item_data = {
            'invoice': inv.pk,
            'line_type': 'EQUIPMENT_RENTAL',
            'description': '30-Day Rig Spread High Pressure Pump Rental',
            'quantity': '30.00',
            'unit_of_measure': 'DAY',
            'unit_price': '1500.00',
            'total_price': '45000.00',
            'notes': 'Per tender contract schedule',
        }
        resp_item = self.client_worker.post(item_create_url, data=item_data)
        self.assertRedirects(resp_item, reverse('finance:client_invoices_list'))

        line_item = InvoiceLineItem.objects.get(invoice=inv)
        self.assertEqual(line_item.quantity, Decimal('30.00'))
        self.assertEqual(line_item.unit_price, Decimal('1500.00'))

        # Check recalculation of parent invoice
        inv.refresh_from_db()
        self.assertEqual(inv.subtotal, Decimal('45000.00'))
        self.assertEqual(inv.total_amount, Decimal('45000.00'))

        # JSON hydration
        edit_url = reverse('finance:client_invoices_edit', kwargs={'pk': inv.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['invoice_number'], 'INV-2026-TEST-01')
        self.assertEqual(data['total_amount'], '45000.00')

        # Delete Line Item
        item_del_url = reverse('finance:client_invoices_item_delete', kwargs={'pk': line_item.pk})
        resp_del_item = self.client_worker.post(item_del_url)
        self.assertRedirects(resp_del_item, reverse('finance:client_invoices_list'))
        self.assertFalse(InvoiceLineItem.objects.filter(pk=line_item.pk).exists())

        # Recalculate invoice after item deletion
        inv.refresh_from_db()
        self.assertEqual(inv.subtotal, Decimal('0.00'))

        # Cancel Invoice
        del_url = reverse('finance:client_invoices_delete', kwargs={'pk': inv.pk})
        resp_del = self.client_worker.post(del_url, data={'action': 'cancel'})
        self.assertRedirects(resp_del, reverse('finance:client_invoices_list'))
        inv.refresh_from_db()
        self.assertEqual(inv.status, 'CANCELLED')

    # ==========================================================================
    # STREAM 8: Supplier Payables CRUD + Line Items
    # ==========================================================================

    def test_supplier_payables_and_line_items_crud(self):
        create_url = reverse('finance:supplier_payables_create')
        bill_data = {
            'bill_number': 'BIL-2026-TEST-01',
            'supplier': self.supplier_oiltech.pk,
            'project': self.project_sinai.pk,
            'reference_po': 'PO-SINAI-RENT-001',
            'bill_date': '2026-07-02',
            'due_date': '2026-08-15',
            'currency': 'USD',
            'subtotal': '0.00',
            'tax_amount': '0.00',
            'status': 'DRAFT',
            'notes': 'Vendor monthly rig equipment sublease invoice',
        }
        resp = self.client_worker.post(create_url, data=bill_data)
        self.assertRedirects(resp, reverse('finance:supplier_payables_list'))

        bill = SupplierBill.objects.get(bill_number='BIL-2026-TEST-01')
        self.assertEqual(bill.status, 'DRAFT')

        # Add Line Item via Modal Sub-Route
        item_create_url = reverse('finance:supplier_payables_item_create', kwargs={'bill_pk': bill.pk})
        item_data = {
            'bill': bill.pk,
            'expense_category': 'EQUIPMENT_SUBLEASE',
            'description': 'Sublease charges for high pressure mud manifold',
            'quantity': '1.00',
            'unit_cost': '12500.00',
            'total_cost': '12500.00',
        }
        resp_item = self.client_worker.post(item_create_url, data=item_data)
        self.assertRedirects(resp_item, reverse('finance:supplier_payables_list'))

        line_item = SupplierBillLineItem.objects.get(bill=bill)
        self.assertEqual(line_item.unit_cost, Decimal('12500.00'))

        # Check recalculation of parent bill
        bill.refresh_from_db()
        self.assertEqual(bill.subtotal, Decimal('12500.00'))
        self.assertEqual(bill.total_amount, Decimal('12500.00'))

        # JSON hydration
        edit_url = reverse('finance:supplier_payables_edit', kwargs={'pk': bill.pk})
        json_resp = self.client_worker.get(f"{edit_url}?format=json")
        self.assertEqual(json_resp.status_code, 200)
        data = json.loads(json_resp.content)
        self.assertEqual(data['bill_number'], 'BIL-2026-TEST-01')
        self.assertEqual(data['total_amount'], '12500.00')

        # Delete Line Item
        item_del_url = reverse('finance:supplier_payables_item_delete', kwargs={'pk': line_item.pk})
        resp_del_item = self.client_worker.post(item_del_url)
        self.assertRedirects(resp_del_item, reverse('finance:supplier_payables_list'))
        self.assertFalse(SupplierBillLineItem.objects.filter(pk=line_item.pk).exists())

        # Recalculate bill
        bill.refresh_from_db()
        self.assertEqual(bill.subtotal, Decimal('0.00'))

        # Cancel Bill
        del_url = reverse('finance:supplier_payables_delete', kwargs={'pk': bill.pk})
        resp_del = self.client_worker.post(del_url, data={'action': 'cancel'})
        self.assertRedirects(resp_del, reverse('finance:supplier_payables_list'))
        bill.refresh_from_db()
        self.assertEqual(bill.status, 'CANCELLED')

    # ==========================================================================
    # PRINT INVOICE & DASHBOARD SERVICE SUITE TESTS
    # ==========================================================================

    def test_client_invoice_print_view_and_table_button(self):
        """
        Verify that:
        1. A client invoice can be rendered in the dedicated printable template.
        2. The printable invoice contains all billing lines, Free Zone tax status, and wire info.
        3. The client invoices list table contains the dedicated Print button linking to the print view.
        """
        # Create an invoice with two line items
        inv = ClientInvoice.objects.create(
            invoice_number='INV-PRINT-2026-001',
            client=self.client_petrobel,
            project=self.project_sinai,
            site=self.site_abu_rudeis,
            issue_date=date(2026, 8, 1),
            due_date=date(2026, 8, 31),
            currency='USD',
            tax_rate_percent=Decimal('0.00'),
            created_by=self.worker_user
        )

        InvoiceLineItem.objects.create(
            invoice=inv,
            line_type='EQUIPMENT_RENTAL',
            description='30-Day Heavy Drill Pipe Spread Day Rate',
            quantity=Decimal('30.00'),
            unit_of_measure='DAY',
            unit_price=Decimal('1200.00'),
            total_price=Decimal('36000.00'),
            operational_reference='REF-TICKET-881'
        )
        InvoiceLineItem.objects.create(
            invoice=inv,
            line_type='TIMESHEET',
            description='Directional Drilling Specialist Certified Rig Services',
            quantity=Decimal('14.00'),
            unit_of_measure='DAY',
            unit_price=Decimal('850.00'),
            total_price=Decimal('11900.00'),
            operational_reference='TS-SINAI-01'
        )
        inv.recalculate_totals()

        # 1. Access the dedicated print view
        print_url = reverse('finance:client_invoice_print', kwargs={'pk': inv.pk})
        resp_print = self.client_worker.get(print_url)
        self.assertEqual(resp_print.status_code, 200)

        content = resp_print.content.decode('utf-8')
        self.assertIn('Al Nada Oil Services Free Zone', content)
        self.assertIn('INV-PRINT-2026-001', content)
        self.assertIn('Petrobel Belayim Petroleum Co.', content)
        self.assertIn('30-Day Heavy Drill Pipe Spread Day Rate', content)
        self.assertIn('Directional Drilling Specialist Certified Rig Services', content)
        self.assertIn('47,900.00', content)  # 36000 + 11900
        self.assertIn('window.print()', content)
        self.assertIn('Commercial International Bank', content)
        self.assertIn('Law No. 72 of 2017', content)

        # 2. Verify Print button is present on the Client Invoices list page
        list_url = reverse('finance:client_invoices_list')
        resp_list = self.client_worker.get(list_url)
        self.assertEqual(resp_list.status_code, 200)
        list_content = resp_list.content.decode('utf-8')
        self.assertIn(print_url, list_content)
        self.assertIn('Print', list_content)

    def test_finance_command_dashboard_renders_all_eight_services(self):
        """
        Verify that the Finance Command dashboard renders all 8 dedicated commercial service
        portals with live operational counts and shortcuts.
        """
        dash_url = reverse('finance:dashboard')
        resp = self.client_worker.get(dash_url)
        self.assertEqual(resp.status_code, 200)

        content = resp.content.decode('utf-8')
        # All 8 services must be visibly presented as core portals
        self.assertIn('Equipment Rental Invoicing', content)
        self.assertIn('Manpower Supply Billing', content)
        self.assertIn('Transport by Trip Billing', content)
        self.assertIn('Liquid Hauling by KM', content)
        self.assertIn('Site Maintenance Billing', content)
        self.assertIn('Spare Parts (Drop-Ship)', content)
        self.assertIn('Client Invoices &amp; AR', content)
        self.assertIn('Supplier Payables (AP)', content)

        # All 8 URLs must be linked directly
        self.assertIn(reverse('finance:equipment_rentals_list'), content)
        self.assertIn(reverse('finance:manpower_supply_list'), content)
        self.assertIn(reverse('finance:transport_trips_list'), content)
        self.assertIn(reverse('finance:liquid_hauling_list'), content)
        self.assertIn(reverse('finance:site_maintenance_list'), content)
        self.assertIn(reverse('finance:spare_parts_list'), content)
        self.assertIn(reverse('finance:client_invoices_list'), content)
        self.assertIn(reverse('finance:supplier_payables_list'), content)

