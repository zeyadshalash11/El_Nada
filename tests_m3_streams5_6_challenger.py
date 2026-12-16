"""
Empirical Verification Test Suite — Milestone 3 (Streams 5 & 6)
Focus: Site Maintenance (Stream 5) and Spare Parts Drop-Ship (Stream 6)
Verifies:
1. HTTP 200 rendering for authenticated non-staff users
2. Presence of operational tables, Alpine.js modals, and brand styling tokens
3. Modal dynamic JSON hydration endpoints (GET ?format=json)
4. Full CRUD operations (Create, Edit, Delete/Cancel) via frontend endpoints
5. Strict Warehouse Stock Neutrality Invariant for Drop-Ship Supply
6. Zero redirects to /admin/ and complete absence of admin links in templates and DOM
"""

import os
import sys
import json
from datetime import date
from decimal import Decimal

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
import django
django.setup()

from django.contrib.auth import get_user_model
from django.test import TestCase, Client as DjangoTestClient
from django.test.runner import DiscoverRunner
from django.urls import reverse

from apps.core.models import Branch
from apps.inventory_supplies.models import InventoryItem, ItemCategory, StockMovement, WarehouseStock
from apps.finance.models import (
    BackToBackDeal,
    Client,
    PassThroughSupply,
    Project,
    Site,
    Supplier,
)

User = get_user_model()


class Streams5And6EmpiricalChallengeTestCase(TestCase):
    """
    Adversarial Empirical Verification for Milestone 3:
    Streams 5 & 6 Templates, Endpoints, Modals, Hydration, and Invariants.
    """

    def setUp(self):
        # 1. Standard non-staff user (standard operator)
        self.standard_user = User.objects.create_user(
            username='standard_operator',
            email='operator@nada-oil.com',
            password='OperatorPassword123!',
            role=User.Role.ACCOUNTANT,
            is_staff=False,
            is_superuser=False,
        )

        # 2. Master Data Fixtures
        self.branch = Branch.objects.create(
            code='BR-SUZ-01',
            name='Suez Logistics Marine Base',
            is_active=True,
        )

        self.client_gupco = Client.objects.create(
            code='CLI-GUPCO-M3',
            name='Gulf of Suez Petroleum Company (GUPCO)',
            contact_person='Eng. Tarek Hegazy',
            email='finance@gupco.net',
            phone='+20 2 2706 3000',
            default_currency='USD',
            payment_terms_days=45,
            is_active=True,
            created_by=self.standard_user,
        )

        self.project_morgan = Project.objects.create(
            code='PRJ-MORGAN-M3',
            name='Morgan Marine Concession Workover',
            client=self.client_gupco,
            branch=self.branch,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            budget_usd=Decimal('850000.00'),
            status='ACTIVE',
            created_by=self.standard_user,
        )

        self.site_morgan_14 = Site.objects.create(
            code='STE-MRG-14-M3',
            name='Morgan Marine Platform 14',
            project=self.project_morgan,
            client=self.client_gupco,
            region='GULF_OF_SUEZ',
            coordinates='28.1833, 33.3667',
            is_offshore=True,
            created_by=self.standard_user,
        )

        self.supplier_vallourec = Supplier.objects.create(
            code='SUP-VAL-M3',
            name='Vallourec Oil & Gas France',
            supplier_type='MANUFACTURER',
            contact_person='Jean-Luc Dupont',
            email='orders@vallourec.com',
            phone='+33 1 49 09 35 00',
            payment_terms_days=60,
            is_active=True,
            created_by=self.standard_user,
        )

        # 3. Inventory Master Data & Warehouse Stock Baseline
        self.category = ItemCategory.objects.create(
            name='Downhole Completion Equipment',
            code='CAT-COMPL-01',
            description='Downhole casing collars, centralizers, and guide shoes',
        )

        self.inventory_item = InventoryItem.objects.create(
            item_code='SKU-VAL-CSG-550',
            name='5-1/2" Casing Float Collar & Guide Shoe Assembly',
            category=self.category,
            unit_of_measure='SET',
            minimum_reorder_level=Decimal('5.00'),
            is_active=True,
        )

        self.warehouse_stock = WarehouseStock.objects.create(
            inventory_item=self.inventory_item,
            branch=self.branch,
            quantity_on_hand=Decimal('100.00'),
        )

        self.stock_movement = StockMovement.objects.create(
            movement_type='STOCK_IN',
            inventory_item=self.inventory_item,
            destination_branch=self.branch,
            quantity=Decimal('100.00'),
            reference_number='GRN-2026-BASELINE',
            notes='Baseline initial stock',
            created_by=self.standard_user,
        )

        # 4. Test Clients
        self.auth_client = DjangoTestClient()
        self.auth_client.force_login(self.standard_user)

        self.anon_client = DjangoTestClient()

    # =========================================================================
    # 1. Authentication & Zero Admin Redirects
    # =========================================================================

    def test_site_maintenance_unauthenticated_redirects_to_login_not_admin(self):
        """Unauthenticated GET /finance/site-maintenance/ redirects to /accounts/login/, never /admin/."""
        resp = self.anon_client.get('/finance/site-maintenance/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp.headers['Location'])
        self.assertNotIn('/admin/', resp.headers['Location'])

    def test_spare_parts_unauthenticated_redirects_to_login_not_admin(self):
        """Unauthenticated GET /finance/spare-parts/ redirects to /accounts/login/, never /admin/."""
        resp = self.anon_client.get('/finance/spare-parts/')
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/accounts/login/', resp.headers['Location'])
        self.assertNotIn('/admin/', resp.headers['Location'])

    def test_authenticated_non_staff_site_maintenance_has_zero_admin_redirects(self):
        """Authenticated non-staff operator gets 200 OK without any redirects or admin references."""
        resp = self.auth_client.get('/finance/site-maintenance/')
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode('utf-8')
        self.assertNotIn('/admin/finance/', content)

    def test_authenticated_non_staff_spare_parts_has_zero_admin_redirects(self):
        """Authenticated non-staff operator gets 200 OK without any redirects or admin references."""
        resp = self.auth_client.get('/finance/spare-parts/')
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode('utf-8')
        self.assertNotIn('/admin/finance/', content)

    # =========================================================================
    # 2. Stream 5: Site Maintenance Template, Table, Modals & Brand Styling
    # =========================================================================

    def test_site_maintenance_rendering_and_brand_elements(self):
        """Verify presence of table, KPI deck, modals, and brand palette in site_maintenance.html."""
        resp = self.auth_client.get('/finance/site-maintenance/')
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode('utf-8')

        # 1. Headline and Table
        self.assertIn('Rig Site Maintenance', content)
        self.assertIn('x-data="{', content)
        self.assertIn('addModalOpen', content)
        self.assertIn('editModalOpen', content)
        self.assertIn('deleteModalOpen', content)

        # 2. Alpine.js reactive calculators
        self.assertIn('calculateAdd()', content)
        self.assertIn('calculateEdit()', content)

        # 3. Brand styling tokens
        self.assertIn('#253D4A', content)  # Petrol Navy
        self.assertIn('#CC3333', content)  # Crimson Red
        self.assertIn('#2E88C0', content)  # Cyan
        self.assertIn('#FDCE16', content)  # Energy Gold

        # 4. Modals and action triggers
        self.assertIn('openAdd()', content)
        self.assertIn('openEdit(', content)
        self.assertIn('openDelete(', content)

        # 5. Form action routes
        self.assertIn(reverse('finance:site_maintenance_create'), content)

    def test_site_maintenance_modal_hydration_endpoint(self):
        """Verify GET /finance/site-maintenance/<pk>/edit/?format=json returns complete, valid JSON data."""
        deal = BackToBackDeal.objects.create(
            deal_number='MNT-2026-HYDRA',
            deal_type='EQUIPMENT_SUBLEASE',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            project=self.project_morgan,
            site=self.site_morgan_14,
            title='Rig 14 Drawworks 500-Hr Overhaul Package',
            client_revenue=Decimal('28500.00'),
            supplier_cost=Decimal('16500.00'),
            currency='USD',
            status='ACTIVE',
            notes='Complete hydraulic pack rebuild and brake shoe relining',
            created_by=self.standard_user,
        )

        url = f'/finance/site-maintenance/{deal.pk}/edit/?format=json'
        resp = self.auth_client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/json')

        data = json.loads(resp.content.decode('utf-8'))
        self.assertEqual(data['id'], deal.pk)
        self.assertEqual(data['deal_number'], 'MNT-2026-HYDRA')
        self.assertEqual(data['title'], 'Rig 14 Drawworks 500-Hr Overhaul Package')
        self.assertEqual(data['client'], self.client_gupco.pk)
        self.assertEqual(data['supplier'], self.supplier_vallourec.pk)
        self.assertEqual(data['project'], self.project_morgan.pk)
        self.assertEqual(data['site'], self.site_morgan_14.pk)
        self.assertEqual(data['deal_type'], 'EQUIPMENT_SUBLEASE')
        self.assertEqual(data['client_revenue'], '28500.00')
        self.assertEqual(data['supplier_cost'], '16500.00')
        self.assertEqual(data['currency'], 'USD')
        self.assertEqual(data['status'], 'ACTIVE')
        self.assertEqual(data['notes'], 'Complete hydraulic pack rebuild and brake shoe relining')
        self.assertEqual(data['gross_profit'], '12000.00')
        # Margin: (12000 / 28500) * 100 = 42.105... -> quantize to 42.11
        self.assertEqual(data['profit_margin'], '42.11')

    def test_site_maintenance_modal_hydration_404_on_invalid_pk(self):
        """Verify GET /finance/site-maintenance/<pk>/edit/?format=json returns 404 for nonexistent deal."""
        url = '/finance/site-maintenance/999999/edit/?format=json'
        resp = self.auth_client.get(url)
        self.assertEqual(resp.status_code, 404)

    def test_site_maintenance_create_workflow(self):
        """Test POST /finance/site-maintenance/create/ creates BackToBackDeal and redirects to list."""
        initial_count = BackToBackDeal.objects.count()
        payload = {
            'deal_number': 'MNT-2026-POST-01',
            'title': 'Caterpillar 3512 Genset Cylinder Head Overhaul',
            'client': self.client_gupco.pk,
            'supplier': self.supplier_vallourec.pk,
            'project': self.project_morgan.pk,
            'site': self.site_morgan_14.pk,
            'client_revenue': '34000.00',
            'supplier_cost': '21000.00',
            'currency': 'USD',
            'status': 'ACTIVE',
            'notes': 'Factory trained field service engineer dispatch included',
        }

        resp = self.auth_client.post('/finance/site-maintenance/create/', data=payload, follow=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn('Site Maintenance Package', resp.content.decode('utf-8'))
        self.assertIn('was successfully saved', resp.content.decode('utf-8'))

        # Verify DB object
        self.assertEqual(BackToBackDeal.objects.count(), initial_count + 1)
        deal = BackToBackDeal.objects.get(deal_number='MNT-2026-POST-01')
        self.assertEqual(deal.title, 'Caterpillar 3512 Genset Cylinder Head Overhaul')
        self.assertEqual(deal.client_revenue, Decimal('34000.00'))
        self.assertEqual(deal.supplier_cost, Decimal('21000.00'))
        self.assertEqual(deal.deal_type, 'EQUIPMENT_SUBLEASE')
        self.assertEqual(deal.created_by, self.standard_user)

    def test_site_maintenance_update_workflow(self):
        """Test POST /finance/site-maintenance/<pk>/edit/ updates deal."""
        deal = BackToBackDeal.objects.create(
            deal_number='MNT-2026-UPD-01',
            deal_type='EQUIPMENT_SUBLEASE',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            title='Initial Title',
            client_revenue=Decimal('10000.00'),
            supplier_cost=Decimal('5000.00'),
            currency='USD',
            status='ACTIVE',
            created_by=self.standard_user,
        )

        payload = {
            'deal_number': 'MNT-2026-UPD-01',
            'title': 'Updated Scope: Mud Pump Fluid End Valve Overhaul',
            'client': self.client_gupco.pk,
            'supplier': self.supplier_vallourec.pk,
            'client_revenue': '15500.00',
            'supplier_cost': '8200.00',
            'currency': 'USD',
            'status': 'ACTIVE',
            'notes': 'Replaced all ceramic liners and pistons',
        }

        resp = self.auth_client.post(f'/finance/site-maintenance/{deal.pk}/edit/', data=payload)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.headers['Location'], reverse('finance:site_maintenance_list'))

        deal.refresh_from_db()
        self.assertEqual(deal.title, 'Updated Scope: Mud Pump Fluid End Valve Overhaul')
        self.assertEqual(deal.client_revenue, Decimal('15500.00'))
        self.assertEqual(deal.supplier_cost, Decimal('8200.00'))
        self.assertEqual(deal.updated_by, self.standard_user)

    def test_site_maintenance_cancel_and_hard_delete_workflows(self):
        """Test soft-cancellation and permanent deletion via POST."""
        # 1. Soft Cancel
        deal1 = BackToBackDeal.objects.create(
            deal_number='MNT-2026-CANCEL',
            deal_type='EQUIPMENT_SUBLEASE',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            title='Package to Cancel',
            client_revenue=Decimal('5000.00'),
            supplier_cost=Decimal('3000.00'),
            status='ACTIVE',
            created_by=self.standard_user,
        )
        resp1 = self.auth_client.post(f'/finance/site-maintenance/{deal1.pk}/delete/', data={'action': 'cancel'})
        self.assertEqual(resp1.status_code, 302)
        deal1.refresh_from_db()
        self.assertEqual(deal1.status, 'CANCELLED')
        self.assertEqual(deal1.updated_by, self.standard_user)

        # 2. Hard Delete
        deal2 = BackToBackDeal.objects.create(
            deal_number='MNT-2026-DELETE',
            deal_type='EQUIPMENT_SUBLEASE',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            title='Package to Hard Delete',
            client_revenue=Decimal('7000.00'),
            supplier_cost=Decimal('4000.00'),
            status='ACTIVE',
            created_by=self.standard_user,
        )
        resp2 = self.auth_client.post(f'/finance/site-maintenance/{deal2.pk}/delete/', data={'action': 'hard_delete'})
        self.assertEqual(resp2.status_code, 302)
        self.assertFalse(BackToBackDeal.objects.filter(pk=deal2.pk).exists())

    # =========================================================================
    # 3. Stream 6: Spare Parts Drop-Ship Template, Neutrality & Modals
    # =========================================================================

    def test_spare_parts_rendering_stock_neutrality_banner_and_brand(self):
        """Verify presence of drop-ship table, stock neutrality banner, modals, and brand styling."""
        resp = self.auth_client.get('/finance/spare-parts/')
        self.assertEqual(resp.status_code, 200)
        content = resp.content.decode('utf-8')

        # 1. Stock Neutrality Invariant Banner (Direct Rig Delivery / Never impacts warehouse inventory)
        self.assertIn('Direct Rig Drop-Ship Invariant Rule', content)
        self.assertIn('never impact physical warehouse stock', content)
        self.assertIn('never generate inventory stock movements', content)

        # 2. Modals and Alpine.js state
        self.assertIn('x-data="{', content)
        self.assertIn('addModalOpen', content)
        self.assertIn('editModalOpen', content)
        self.assertIn('deleteModalOpen', content)
        self.assertIn('calculateAdd()', content)
        self.assertIn('calculateEdit()', content)

        # 3. Brand styling tokens
        self.assertIn('#253D4A', content)  # Petrol Navy
        self.assertIn('#CC3333', content)  # Crimson Red
        self.assertIn('#2E88C0', content)  # Cyan
        self.assertIn('#FDCE16', content)  # Energy Gold

        # 4. Form Action URLs
        self.assertIn(reverse('finance:spare_parts_create'), content)

    def test_spare_parts_modal_hydration_endpoint(self):
        """Verify GET /finance/spare-parts/<pk>/edit/?format=json returns accurate drop-ship JSON data."""
        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-2026-HYDRA',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            inventory_item=self.inventory_item,
            item_description='7-5/8" Premium VAM TOP Casing Couplings',
            quantity=Decimal('20.00'),
            unit_of_measure='PIECE',
            supplier_unit_cost=Decimal('350.00'),
            supplier_total_cost=Decimal('7000.00'),
            client_unit_price=Decimal('520.00'),
            client_total_price=Decimal('10400.00'),
            supplier_po_reference='PO-VAL-2026-88',
            client_delivery_ticket='RDN-GUPCO-MRG-44',
            delivery_date=date(2026, 11, 7),
            status='DELIVERED_TO_SITE',
            notes='Direct offshore supply boat delivery to Rig Morgan 14',
            created_by=self.standard_user,
        )

        url = f'/finance/spare-parts/{pts.pk}/edit/?format=json'
        resp = self.auth_client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp['Content-Type'], 'application/json')

        data = json.loads(resp.content.decode('utf-8'))
        self.assertEqual(data['id'], pts.pk)
        self.assertEqual(data['transaction_number'], 'PTS-2026-HYDRA')
        self.assertEqual(data['supplier'], self.supplier_vallourec.pk)
        self.assertEqual(data['client'], self.client_gupco.pk)
        self.assertEqual(data['project'], self.project_morgan.pk)
        self.assertEqual(data['site'], self.site_morgan_14.pk)
        self.assertEqual(data['inventory_item'], self.inventory_item.pk)
        self.assertEqual(data['item_description'], '7-5/8" Premium VAM TOP Casing Couplings')
        self.assertEqual(data['quantity'], '20.00')
        self.assertEqual(data['unit_of_measure'], 'PIECE')
        self.assertEqual(data['supplier_unit_cost'], '350.00')
        self.assertEqual(data['supplier_total_cost'], '7000.00')
        self.assertEqual(data['client_unit_price'], '520.00')
        self.assertEqual(data['client_total_price'], '10400.00')
        self.assertEqual(data['supplier_po_reference'], 'PO-VAL-2026-88')
        self.assertEqual(data['client_delivery_ticket'], 'RDN-GUPCO-MRG-44')
        self.assertEqual(data['delivery_date'], '2026-11-07')
        self.assertEqual(data['status'], 'DELIVERED_TO_SITE')
        self.assertEqual(data['gross_profit'], '3400.00')
        # Margin: (3400 / 10400) * 100 = 32.692... -> 32.69
        self.assertEqual(data['profit_margin'], '32.69')

    def test_spare_parts_modal_hydration_404_on_invalid_pk(self):
        """Verify GET /finance/spare-parts/<pk>/edit/?format=json returns 404 for nonexistent record."""
        url = '/finance/spare-parts/999999/edit/?format=json'
        resp = self.auth_client.get(url)
        self.assertEqual(resp.status_code, 404)

    # =========================================================================
    # 4. Stream 6: STRICT STOCK NEUTRALITY INVARIANT EMPIRICAL VERIFICATION
    # =========================================================================

    def test_spare_parts_create_workflow_and_strict_stock_neutrality(self):
        """
        EMPIRICAL PROOF OF STOCK NEUTRALITY INVARIANT:
        Creating a PassThroughSupply drop-ship record MUST NOT:
        1. Alter WarehouseStock count
        2. Alter StockMovement count
        3. Alter quantity_on_hand of the linked InventoryItem in any warehouse
        """
        # Baseline snapshot
        stock_count_before = WarehouseStock.objects.count()
        movement_count_before = StockMovement.objects.count()
        stock_qoh_before = WarehouseStock.objects.get(pk=self.warehouse_stock.pk).quantity_on_hand
        pts_count_before = PassThroughSupply.objects.count()

        payload = {
            'transaction_number': 'PTS-2026-NEUTRAL-01',
            'supplier': self.supplier_vallourec.pk,
            'client': self.client_gupco.pk,
            'project': self.project_morgan.pk,
            'site': self.site_morgan_14.pk,
            'inventory_item': self.inventory_item.pk,
            'item_description': 'Emergency Replacement Mud Motor Bearing Assembly',
            'quantity': '3.00',
            'unit_of_measure': 'SET',
            'supplier_unit_cost': '4200.00',
            'client_unit_price': '5900.00',
            'supplier_po_reference': 'PO-VAL-RUSH-01',
            'client_delivery_ticket': 'RDN-MRG14-902',
            'delivery_date': '2026-11-07',
            'status': 'ORDERED_WITH_SUPPLIER',
            'notes': 'Hot-shot shipment from supplier directly to heliport staging base',
        }

        resp = self.auth_client.post('/finance/spare-parts/create/', data=payload)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.headers['Location'], reverse('finance:spare_parts_list'))

        # Verify PassThroughSupply record was created
        self.assertEqual(PassThroughSupply.objects.count(), pts_count_before + 1)
        created_pts = PassThroughSupply.objects.get(transaction_number='PTS-2026-NEUTRAL-01')
        self.assertEqual(created_pts.quantity, Decimal('3.00'))
        self.assertEqual(created_pts.supplier_total_cost, Decimal('12600.00'))
        self.assertEqual(created_pts.client_total_price, Decimal('17700.00'))
        self.assertEqual(created_pts.created_by, self.standard_user)

        # STRICT INVARIANT CHECKS:
        stock_count_after = WarehouseStock.objects.count()
        movement_count_after = StockMovement.objects.count()
        stock_qoh_after = WarehouseStock.objects.get(pk=self.warehouse_stock.pk).quantity_on_hand

        self.assertEqual(stock_count_after, stock_count_before,
                         "INVARIANT VIOLATION: WarehouseStock count was altered by drop-ship creation!")
        self.assertEqual(movement_count_after, movement_count_before,
                         "INVARIANT VIOLATION: StockMovement count was altered by drop-ship creation!")
        self.assertEqual(stock_qoh_after, stock_qoh_before,
                         "INVARIANT VIOLATION: WarehouseStock quantity_on_hand was altered by drop-ship creation!")

    def test_spare_parts_update_and_delete_maintain_stock_neutrality(self):
        """Updating or deleting a drop-ship supply continues to guarantee stock neutrality."""
        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-2026-NEUTRAL-UPD',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            inventory_item=self.inventory_item,
            item_description='Test Drop-Ship Item',
            quantity=Decimal('5.00'),
            supplier_unit_cost=Decimal('100.00'),
            supplier_total_cost=Decimal('500.00'),
            client_unit_price=Decimal('150.00'),
            client_total_price=Decimal('750.00'),
            delivery_date=date(2026, 11, 7),
            status='ORDERED_WITH_SUPPLIER',
            created_by=self.standard_user,
        )

        stock_count_before = WarehouseStock.objects.count()
        movement_count_before = StockMovement.objects.count()
        stock_qoh_before = WarehouseStock.objects.get(pk=self.warehouse_stock.pk).quantity_on_hand

        # 1. Update
        update_payload = {
            'transaction_number': 'PTS-2026-NEUTRAL-UPD',
            'supplier': self.supplier_vallourec.pk,
            'client': self.client_gupco.pk,
            'project': self.project_morgan.pk,
            'site': self.site_morgan_14.pk,
            'inventory_item': self.inventory_item.pk,
            'item_description': 'Test Drop-Ship Item Updated',
            'quantity': '10.00',
            'unit_of_measure': 'SET',
            'supplier_unit_cost': '120.00',
            'client_unit_price': '180.00',
            'delivery_date': '2026-11-07',
            'status': 'DELIVERED_TO_SITE',
        }
        resp = self.auth_client.post(f'/finance/spare-parts/{pts.pk}/edit/', data=update_payload)
        self.assertEqual(resp.status_code, 302)

        # Invariant check after update
        self.assertEqual(WarehouseStock.objects.count(), stock_count_before)
        self.assertEqual(StockMovement.objects.count(), movement_count_before)
        self.assertEqual(WarehouseStock.objects.get(pk=self.warehouse_stock.pk).quantity_on_hand, stock_qoh_before)

        # 2. Delete
        resp_del = self.auth_client.post(f'/finance/spare-parts/{pts.pk}/delete/', data={'action': 'hard_delete'})
        self.assertEqual(resp_del.status_code, 302)

        # Invariant check after delete
        self.assertEqual(WarehouseStock.objects.count(), stock_count_before)
        self.assertEqual(StockMovement.objects.count(), movement_count_before)
        self.assertEqual(WarehouseStock.objects.get(pk=self.warehouse_stock.pk).quantity_on_hand, stock_qoh_before)

    def test_spare_parts_billed_status_lock_on_delete(self):
        """Records with status BILLED_TO_CLIENT are strictly protected from deletion."""
        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-2026-BILLED-LOCK',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            item_description='Billed Valve Component',
            quantity=Decimal('1.00'),
            supplier_unit_cost=Decimal('500.00'),
            supplier_total_cost=Decimal('500.00'),
            client_unit_price=Decimal('800.00'),
            client_total_price=Decimal('800.00'),
            delivery_date=date(2026, 11, 7),
            status='BILLED_TO_CLIENT',
            created_by=self.standard_user,
        )

        resp = self.auth_client.post(f'/finance/spare-parts/{pts.pk}/delete/', data={'action': 'hard_delete'}, follow=True)
        self.assertEqual(resp.status_code, 200)
        # Verify object was NOT deleted
        self.assertTrue(PassThroughSupply.objects.filter(pk=pts.pk).exists())

        # Check flash error message in followed response
        content = resp.content.decode('utf-8')
        self.assertIn('Cannot delete drop-ship record', content)
        self.assertIn('has already been billed to the client', content)

    # =========================================================================
    # 5. Full Absence of Admin Links in Frontend Templates
    # =========================================================================

    def test_complete_absence_of_admin_links_in_streams_and_shell(self):
        """Verify that rendered HTML for both streams contains 0 admin links."""
        endpoints = [
            '/finance/site-maintenance/',
            '/finance/spare-parts/',
            '/finance/',
        ]
        for url in endpoints:
            resp = self.auth_client.get(url)
            self.assertEqual(resp.status_code, 200, f"{url} did not return 200 OK")
            content = resp.content.decode('utf-8')
            self.assertNotIn('/admin/finance/', content, f"Found /admin/finance/ in {url}")
            self.assertNotIn('/admin/', content, f"Found /admin/ in {url}")


def run_tests():
    runner = DiscoverRunner(verbosity=2, interactive=False)
    failures = runner.run_tests(['tests_m3_streams5_6_challenger'])
    return failures


if __name__ == '__main__':
    exit_code = run_tests()
    sys.exit(exit_code)
