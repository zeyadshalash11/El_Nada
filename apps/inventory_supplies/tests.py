from decimal import Decimal
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Branch
from apps.inventory_supplies.models import ItemCategory, InventoryItem, WarehouseStock, StockMovement

User = get_user_model()


class InventorySuppliesModelTest(TestCase):
    def setUp(self):
        self.branch_hq = Branch.objects.create(code='CAI-HQ', name='Cairo Headquarters')
        self.branch_fz = Branch.objects.create(code='CAI-FZ-01', name='Cairo Free Zone Yard')
        self.user = User.objects.create_user(
            username='yard_keeper',
            email='yard@alnadaoil.com',
            password='securepassword',
            role=User.Role.ADMIN,
            branch=self.branch_fz,
        )
        self.category = ItemCategory.objects.create(
            name='Wellhead & Valves',
            code='WH_VALVES',
            description='API 6A gate valves and manifolds',
            created_by=self.user,
        )
        self.item = InventoryItem.objects.create(
            item_code='WH-VLV-10K-01',
            name="2-1/16\" 10,000 PSI Gate Valve",
            category=self.category,
            part_number='FC-10K-2116',
            manufacturer='Cameron',
            unit_of_measure=InventoryItem.UnitOfMeasure.PIECE,
            minimum_reorder_level=Decimal('5.00'),
            unit_cost=Decimal('4500.00'),
            currency=InventoryItem.Currency.USD,
            created_by=self.user,
        )

    def test_category_and_item_str_and_properties(self):
        self.assertEqual(str(self.category), 'Wellhead & Valves')
        self.assertEqual(str(self.item), "WH-VLV-10K-01 - 2-1/16\" 10,000 PSI Gate Valve")
        self.assertEqual(self.item.total_stock, Decimal('0.00'))
        self.assertTrue(self.item.is_low_stock)

    def test_item_validation_invariants(self):
        invalid_item = InventoryItem(
            item_code='INV-ERR-01',
            name="Err Valve",
            category=self.category,
            unit_cost=Decimal('-100.00'),
            minimum_reorder_level=Decimal('-5.00'),
        )
        with self.assertRaises(ValidationError) as ctx:
            invalid_item.full_clean()
        self.assertIn('unit_cost', ctx.exception.message_dict)
        self.assertIn('minimum_reorder_level', ctx.exception.message_dict)

    def test_warehouse_stock_model_and_validation(self):
        stock = WarehouseStock.objects.create(
            inventory_item=self.item,
            branch=self.branch_fz,
            quantity_on_hand=Decimal('10.00'),
            bin_location='Yard Bay 4',
            created_by=self.user,
        )
        self.assertIn('WH-VLV-10K-01', str(stock))
        self.assertEqual(self.item.total_stock, Decimal('10.00'))
        self.assertFalse(self.item.is_low_stock)

        # Test negative quantity validation
        stock.quantity_on_hand = Decimal('-1.00')
        with self.assertRaises(ValidationError):
            stock.full_clean()

    def test_stock_movement_stock_in(self):
        # Initial stock is 0
        movement = StockMovement.objects.create(
            movement_type=StockMovement.MovementType.STOCK_IN,
            inventory_item=self.item,
            destination_branch=self.branch_fz,
            quantity=Decimal('15.00'),
            reference_number='PO-2026-001',
            created_by=self.user,
        )
        self.assertIn('Stock In', str(movement))
        stock = WarehouseStock.objects.get(inventory_item=self.item, branch=self.branch_fz)
        self.assertEqual(stock.quantity_on_hand, Decimal('15.00'))
        self.assertEqual(self.item.total_stock, Decimal('15.00'))
        self.assertFalse(self.item.is_low_stock)

    def test_stock_movement_stock_out(self):
        # Prepare stock
        WarehouseStock.objects.create(
            inventory_item=self.item,
            branch=self.branch_fz,
            quantity_on_hand=Decimal('10.00'),
            created_by=self.user,
        )
        movement = StockMovement.objects.create(
            movement_type=StockMovement.MovementType.STOCK_OUT,
            inventory_item=self.item,
            source_branch=self.branch_fz,
            quantity=Decimal('4.00'),
            reference_number='MOB-2026-081',
            created_by=self.user,
        )
        stock = WarehouseStock.objects.get(inventory_item=self.item, branch=self.branch_fz)
        self.assertEqual(stock.quantity_on_hand, Decimal('6.00'))
        self.assertEqual(self.item.total_stock, Decimal('6.00'))

    def test_stock_movement_transfer_between_yards(self):
        # Free Zone has 10 units, Cairo HQ has 0 units
        WarehouseStock.objects.create(
            inventory_item=self.item,
            branch=self.branch_fz,
            quantity_on_hand=Decimal('10.00'),
            created_by=self.user,
        )
        StockMovement.objects.create(
            movement_type=StockMovement.MovementType.TRANSFER,
            inventory_item=self.item,
            source_branch=self.branch_fz,
            destination_branch=self.branch_hq,
            quantity=Decimal('3.00'),
            reference_number='TRF-2026-005',
            created_by=self.user,
        )
        stock_fz = WarehouseStock.objects.get(inventory_item=self.item, branch=self.branch_fz)
        stock_hq = WarehouseStock.objects.get(inventory_item=self.item, branch=self.branch_hq)
        self.assertEqual(stock_fz.quantity_on_hand, Decimal('7.00'))
        self.assertEqual(stock_hq.quantity_on_hand, Decimal('3.00'))
        self.assertEqual(self.item.total_stock, Decimal('10.00'))

    def test_stock_movement_validation_insufficient_stock(self):
        WarehouseStock.objects.create(
            inventory_item=self.item,
            branch=self.branch_fz,
            quantity_on_hand=Decimal('2.00'),
            created_by=self.user,
        )
        movement = StockMovement(
            movement_type=StockMovement.MovementType.STOCK_OUT,
            inventory_item=self.item,
            source_branch=self.branch_fz,
            quantity=Decimal('10.00'),
            created_by=self.user,
        )
        with self.assertRaises(ValidationError) as ctx:
            movement.full_clean()
        self.assertIn('quantity', ctx.exception.message_dict)

    def test_stock_movement_transfer_same_branch_fails(self):
        movement = StockMovement(
            movement_type=StockMovement.MovementType.TRANSFER,
            inventory_item=self.item,
            source_branch=self.branch_fz,
            destination_branch=self.branch_fz,
            quantity=Decimal('1.00'),
            created_by=self.user,
        )
        with self.assertRaises(ValidationError) as ctx:
            movement.full_clean()
        self.assertIn('destination_branch', ctx.exception.message_dict)


class InventorySuppliesViewsAndAdminTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.branch_hq = Branch.objects.create(code='CAI-HQ', name='Cairo Headquarters')
        self.branch_fz = Branch.objects.create(code='CAI-FZ-01', name='Cairo Free Zone Yard')
        self.user = User.objects.create_user(
            username='store_admin',
            email='store@alnadaoil.com',
            password='securepassword',
            role=User.Role.ADMIN,
            branch=self.branch_fz,
            is_staff=True,
            is_superuser=True,
        )
        self.category = ItemCategory.objects.create(
            name='Mud Pump Spares',
            code='MUD_PUMP',
            created_by=self.user,
        )
        self.item = InventoryItem.objects.create(
            item_code='MP-LIN-700-01',
            name="6-1/2\" Ceramic Mud Pump Liner",
            category=self.category,
            part_number='NOV-LIN-650',
            manufacturer='NOV',
            unit_of_measure=InventoryItem.UnitOfMeasure.PIECE,
            minimum_reorder_level=Decimal('6.00'),
            unit_cost=Decimal('680.00'),
            currency=InventoryItem.Currency.USD,
            created_by=self.user,
        )
        WarehouseStock.objects.create(
            inventory_item=self.item,
            branch=self.branch_fz,
            quantity_on_hand=Decimal('12.00'),
            bin_location='Bay 1',
            created_by=self.user,
        )

    def test_unauthenticated_redirects(self):
        resp_list = self.client.get(reverse('inventory_supplies:item_list'))
        self.assertEqual(resp_list.status_code, 302)
        resp_detail = self.client.get(reverse('inventory_supplies:item_detail', kwargs={'pk': self.item.pk}))
        self.assertEqual(resp_detail.status_code, 302)

    def test_inventory_list_view_authenticated(self):
        self.client.login(username='store_admin', password='securepassword')
        resp = self.client.get(reverse('inventory_supplies:item_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'MP-LIN-700-01')
        self.assertContains(resp, 'Ceramic Mud Pump Liner')
        self.assertContains(resp, 'Mud Pump Spares')
        self.assertContains(resp, 'NOV')

    def test_inventory_list_search_and_filter(self):
        self.client.login(username='store_admin', password='securepassword')
        # Search by SKU
        resp = self.client.get(reverse('inventory_supplies:item_list') + '?search=MP-LIN')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'MP-LIN-700-01')

        # Search no results
        resp_empty = self.client.get(reverse('inventory_supplies:item_list') + '?search=NONEXISTENT_ITEM')
        self.assertEqual(resp_empty.status_code, 200)
        self.assertContains(resp_empty, 'No inventory items matched your criteria')

    def test_inventory_detail_view_authenticated(self):
        self.client.login(username='store_admin', password='securepassword')
        resp = self.client.get(reverse('inventory_supplies:item_detail', kwargs={'pk': self.item.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'MP-LIN-700-01')
        self.assertContains(resp, 'NOV-LIN-650')
        self.assertContains(resp, 'Cairo Free Zone Yard')
        self.assertContains(resp, '12')
        self.assertContains(resp, 'Bay 1')

    def test_admin_changelist_endpoints(self):
        self.client.login(username='store_admin', password='securepassword')
        endpoints = [
            '/admin/inventory_supplies/itemcategory/',
            '/admin/inventory_supplies/inventoryitem/',
            '/admin/inventory_supplies/warehousestock/',
            '/admin/inventory_supplies/stockmovement/',
        ]
        for url in endpoints:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Admin endpoint failed: {url}")

    def test_inventory_list_category_and_uom_filters(self):
        self.client.login(username='store_admin', password='securepassword')
        # Category filter
        resp_cat = self.client.get(reverse('inventory_supplies:item_list') + '?category=MUD_PUMP')
        self.assertEqual(resp_cat.status_code, 200)
        self.assertContains(resp_cat, 'MP-LIN-700-01')

        # UOM filter
        resp_uom = self.client.get(reverse('inventory_supplies:item_list') + '?uom=PIECE')
        self.assertEqual(resp_uom.status_code, 200)
        self.assertContains(resp_uom, 'MP-LIN-700-01')

        # Branch filter
        resp_branch = self.client.get(reverse('inventory_supplies:item_list') + f'?branch={self.branch_fz.pk}')
        self.assertEqual(resp_branch.status_code, 200)
        self.assertContains(resp_branch, 'MP-LIN-700-01')

        # Low stock filter (currently 12 > 6, so should not appear under low stock)
        resp_low = self.client.get(reverse('inventory_supplies:item_list') + '?low_stock=1')
        self.assertEqual(resp_low.status_code, 200)
        self.assertNotContains(resp_low, 'MP-LIN-700-01')

    def test_stock_movement_create_view_post(self):
        self.client.login(username='store_admin', password='securepassword')
        resp = self.client.post(reverse('inventory_supplies:stock_movement_create'), {
            'inventory_item': self.item.pk,
            'movement_type': StockMovement.MovementType.STOCK_IN,
            'destination_branch': self.branch_fz.pk,
            'quantity': '5.00',
            'reference_number': 'PO-TEST-99',
            'movement_date': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
            'notes': 'Test receipt via web form',
        })
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(resp, reverse('inventory_supplies:item_detail', kwargs={'pk': self.item.pk}))
        # Verify stock incremented by 5 (12 + 5 = 17)
        stock = WarehouseStock.objects.get(inventory_item=self.item, branch=self.branch_fz)
        self.assertEqual(stock.quantity_on_hand, Decimal('17.00'))

    def test_stock_movement_create_view_get_renders_form(self):
        """Regression test: GET /inventory/movements/add/ must render stockmovement_form.html with HTTP 200."""
        self.client.login(username='store_admin', password='securepassword')
        resp = self.client.get(reverse('inventory_supplies:stock_movement_create') + f'?item={self.item.pk}')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Record Stock Movement / Yard Transfer')
        self.assertContains(resp, 'Confirm & Post Movement')
        self.assertContains(resp, 'MP-LIN-700-01')

    def test_stock_movement_blank_quantity_validation_not_type_error(self):
        """Regression test: Blank quantity must trigger clean form/model validation error, NOT 500 TypeError."""
        movement = StockMovement(
            movement_type=StockMovement.MovementType.TRANSFER,
            inventory_item=self.item,
            source_branch=self.branch_fz,
            destination_branch=self.branch_hq,
            quantity=None,
        )
        with self.assertRaises(ValidationError) as ctx:
            movement.full_clean()
        self.assertIn('quantity', ctx.exception.message_dict)

    def test_stock_movement_prevents_phantom_stock_on_direct_create(self):
        """StockMovement.save() and apply_movement() must prevent phantom stock creation when transferring excessive quantity."""
        with self.assertRaises(ValidationError):
            StockMovement.objects.create(
                movement_type=StockMovement.MovementType.TRANSFER,
                inventory_item=self.item,
                source_branch=self.branch_fz,
                destination_branch=self.branch_hq,
                quantity=Decimal('9999.00'),  # Free zone only has 12
                created_by=self.user,
            )

    def test_stock_movement_immutable_ledger_fields(self):
        """Once saved, a StockMovement cannot have its quantity or movement_type altered."""
        movement = StockMovement.objects.create(
            movement_type=StockMovement.MovementType.STOCK_IN,
            inventory_item=self.item,
            destination_branch=self.branch_fz,
            quantity=Decimal('5.00'),
            created_by=self.user,
        )
        movement.quantity = Decimal('100.00')
        with self.assertRaises(ValidationError) as ctx:
            movement.save()
        self.assertIn('quantity', ctx.exception.message_dict)

    def test_inventory_item_get_stock_at_branch_and_table_zero_rendering(self):
        """Items without stock at active branch must display '0' and 'Not Stocked', never an empty blank cell."""
        # Create a 3rd branch where item has no stock
        new_branch = Branch.objects.create(code='SUZ-YARD', name='Suez Yard Hub', is_active=True)
        self.assertIsNone(self.item.get_stock_at_branch(new_branch))
        self.assertIsNotNone(self.item.get_stock_at_branch(self.branch_fz))

        self.client.login(username='store_admin', password='securepassword')
        session = self.client.session
        session['active_branch_id'] = new_branch.pk
        session.save()

        resp = self.client.get(reverse('inventory_supplies:item_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Not Stocked')
        self.assertContains(resp, 'Suez Yard Hub')

    def test_multi_item_batch_stock_in(self):
        """Batch stock-in with multiple line items atomically updates warehouse stocks and redirects to item list."""
        item2 = InventoryItem.objects.create(
            item_code='WH-CHOKE-TEST',
            name="2\" 5,000 PSI Choke Valve",
            category=self.category,
            unit_cost=Decimal('2800.00'),
            created_by=self.user,
        )
        self.client.login(username='store_admin', password='securepassword')
        post_data = {
            'movement_type': StockMovement.MovementType.STOCK_IN,
            'destination_branch': str(self.branch_fz.pk),
            'reference_number': 'PO-BATCH-001',
            'movement_date': '2026-11-07 10:30:00',
            'notes': 'Batch vendor receipt',
            'item_id[]': [str(self.item.pk), str(item2.pk)],
            'quantity[]': ['10.00', '4.00'],
            'row_notes[]': ['Pallet A', 'Pallet B'],
        }
        resp = self.client.post(reverse('inventory_supplies:stock_movement_create'), post_data)
        self.assertEqual(resp.status_code, 302)
        self.assertRedirects(resp, reverse('inventory_supplies:item_list'))

        # Verify stock updates for both items
        stock1 = WarehouseStock.objects.get(inventory_item=self.item, branch=self.branch_fz)
        stock2 = WarehouseStock.objects.get(inventory_item=item2, branch=self.branch_fz)
        self.assertEqual(stock1.quantity_on_hand, Decimal('22.00'))  # 12 initial + 10
        self.assertEqual(stock2.quantity_on_hand, Decimal('4.00'))

        # Verify ledger records
        movements = StockMovement.objects.filter(reference_number='PO-BATCH-001')
        self.assertEqual(movements.count(), 2)

    def test_multi_item_batch_transfer_insufficient_stock_atomic_rollback(self):
        """If one item in a multi-item transfer has insufficient stock, entire batch rolls back with no partial updates."""
        item2 = InventoryItem.objects.create(
            item_code='MP-SEAT-TEST',
            name="API 7 Mud Pump Valve Seat",
            category=self.category,
            unit_cost=Decimal('150.00'),
            created_by=self.user,
        )
        # item2 only has 2 units in Free Zone
        WarehouseStock.objects.create(
            inventory_item=item2,
            branch=self.branch_fz,
            quantity_on_hand=Decimal('2.00'),
            created_by=self.user,
        )
        self.client.login(username='store_admin', password='securepassword')
        post_data = {
            'movement_type': StockMovement.MovementType.TRANSFER,
            'source_branch': str(self.branch_fz.pk),
            'destination_branch': str(self.branch_hq.pk),
            'reference_number': 'TRF-FAIL-001',
            'movement_date': '2026-11-07 14:00:00',
            'notes': 'Transfer to HQ',
            'item_id[]': [str(self.item.pk), str(item2.pk)],
            'quantity[]': ['5.00', '50.00'],  # item has 12 (ok), item2 only has 2 (insufficient)
            'row_notes[]': ['', ''],
        }
        resp = self.client.post(reverse('inventory_supplies:stock_movement_create'), post_data)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Insufficient stock')

        # Verify rollback: item1 stock remained 12.00, item2 stock remained 2.00
        stock1 = WarehouseStock.objects.get(inventory_item=self.item, branch=self.branch_fz)
        stock2 = WarehouseStock.objects.get(inventory_item=item2, branch=self.branch_fz)
        self.assertEqual(stock1.quantity_on_hand, Decimal('12.00'))
        self.assertEqual(stock2.quantity_on_hand, Decimal('2.00'))

        # Zero movements created
        self.assertFalse(StockMovement.objects.filter(reference_number='TRF-FAIL-001').exists())

    def test_item_list_yard_only_filter(self):
        """?yard_only=1 filters catalog to only items stocked at active branch."""
        # Create unstocked item
        item_unstocked = InventoryItem.objects.create(
            item_code='UNSTOCKED-ITEM',
            name="Unstocked Test Part",
            category=self.category,
            unit_cost=Decimal('50.00'),
            created_by=self.user,
        )
        self.client.login(username='store_admin', password='securepassword')
        session = self.client.session
        session['active_branch_id'] = self.branch_fz.pk
        session.save()

        # Without yard_only: both items appear
        resp_all = self.client.get(reverse('inventory_supplies:item_list'))
        self.assertContains(resp_all, 'MP-LIN-700-01')
        self.assertContains(resp_all, 'UNSTOCKED-ITEM')

        # With yard_only: only MP-LIN-700-01 appears
        resp_yard = self.client.get(reverse('inventory_supplies:item_list') + '?yard_only=1')
        self.assertContains(resp_yard, 'MP-LIN-700-01')
        self.assertNotContains(resp_yard, 'UNSTOCKED-ITEM')

    def test_stock_in_clears_source_branch_and_stock_out_clears_dest_branch(self):
        """
        Submitting STOCK_IN with a source_branch must result in source_branch=None on the movement.
        Submitting STOCK_OUT with a destination_branch must result in destination_branch=None on the movement.
        """
        self.client.login(username='store_admin', password='securepassword')

        # 1. STOCK_IN with extraneous source_branch
        post_in = {
            'movement_type': StockMovement.MovementType.STOCK_IN,
            'source_branch': str(self.branch_hq.pk),
            'destination_branch': str(self.branch_fz.pk),
            'reference_number': 'PO-CLEAN-01',
            'movement_date': '2026-11-07 09:00:00',
            'item_id[]': [str(self.item.pk)],
            'quantity[]': ['5.00'],
            'row_notes[]': ['Clean in'],
        }
        resp = self.client.post(reverse('inventory_supplies:stock_movement_create'), post_in)
        self.assertEqual(resp.status_code, 302)
        mov_in = StockMovement.objects.get(reference_number='PO-CLEAN-01')
        self.assertIsNone(mov_in.source_branch)
        self.assertEqual(mov_in.destination_branch, self.branch_fz)

        # 2. STOCK_OUT with extraneous destination_branch
        post_out = {
            'movement_type': StockMovement.MovementType.STOCK_OUT,
            'source_branch': str(self.branch_fz.pk),
            'destination_branch': str(self.branch_hq.pk),
            'reference_number': 'OUT-CLEAN-02',
            'movement_date': '2026-11-07 11:00:00',
            'item_id[]': [str(self.item.pk)],
            'quantity[]': ['3.00'],
            'row_notes[]': ['Clean out'],
        }
        resp2 = self.client.post(reverse('inventory_supplies:stock_movement_create'), post_out)
        self.assertEqual(resp2.status_code, 302)
        mov_out = StockMovement.objects.get(reference_number='OUT-CLEAN-02')
        self.assertEqual(mov_out.source_branch, self.branch_fz)
        self.assertIsNone(mov_out.destination_branch)

    def test_item_list_context_includes_active_yard_valuation(self):
        """Inventory list context must calculate valuation specific to active yard stock."""
        self.client.login(username='store_admin', password='securepassword')
        session = self.client.session
        session['active_branch_id'] = self.branch_fz.pk
        session.save()

        resp = self.client.get(reverse('inventory_supplies:item_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn('active_branch_valuation_usd', resp.context)
        # item has 12 units @ 680 USD = 8,160 USD
        self.assertEqual(resp.context['active_branch_valuation_usd'], Decimal('8160.00'))


class WarehouseStockCRUDTest(TestCase):
    """
    Tests for WarehouseStock dedicated frontend CRUD page and modals.
    URL: /inventory/stocks/
    """
    def setUp(self):
        self.branch = Branch.objects.create(code='CAI-FZ-01', name='Cairo Free Zone Yard', is_active=True)
        self.user = User.objects.create_user(
            username='stock_manager',
            email='stock@alnadaoil.com',
            password='Password123!',
            role=User.Role.ADMIN,
            branch=self.branch,
        )
        self.category = ItemCategory.objects.create(
            name='Wellhead Spares',
            code='WH-SPARE',
            is_active=True,
            created_by=self.user,
        )
        self.item = InventoryItem.objects.create(
            item_code='WH-GATE-2116',
            name='Gate Valve 2-1/16"',
            category=self.category,
            unit_cost=Decimal('1200.00'),
            currency='USD',
            created_by=self.user,
        )
        self.stock = WarehouseStock.objects.create(
            inventory_item=self.item,
            branch=self.branch,
            quantity_on_hand=Decimal('10.00'),
            bin_location='Yard Section A-1',
            created_by=self.user,
        )

    def test_warehouse_stocks_list_view(self):
        self.client.login(username='stock_manager', password='Password123!')
        resp = self.client.get(reverse('inventory_supplies:warehouse_stock_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Warehouse Stocks')
        self.assertContains(resp, 'WH-GATE-2116')
        self.assertContains(resp, 'Yard Section A-1')

    def test_warehouse_stock_create_success(self):
        self.client.login(username='stock_manager', password='Password123!')
        item2 = InventoryItem.objects.create(
            item_code='WH-CHOKE-3',
            name='Choke Valve 3"',
            category=self.category,
            unit_cost=Decimal('2500.00'),
            created_by=self.user,
        )
        payload = {
            'inventory_item': str(item2.pk),
            'branch': str(self.branch.pk),
            'quantity_on_hand': '15.00',
            'bin_location': 'Yard Bay 9',
        }
        resp = self.client.post(reverse('inventory_supplies:warehouse_stock_create'), payload)
        self.assertRedirects(resp, reverse('inventory_supplies:warehouse_stock_list'))
        new_stock = WarehouseStock.objects.get(inventory_item=item2, branch=self.branch)
        self.assertEqual(new_stock.quantity_on_hand, Decimal('15.00'))
        self.assertEqual(new_stock.bin_location, 'Yard Bay 9')

    def test_warehouse_stock_edit_json_and_update(self):
        self.client.login(username='stock_manager', password='Password123!')
        edit_url = reverse('inventory_supplies:warehouse_stock_edit', kwargs={'pk': self.stock.pk})
        # JSON hydration
        json_resp = self.client.get(edit_url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        self.assertEqual(json_resp.status_code, 200)
        data = json_resp.json()
        self.assertEqual(data['quantity_on_hand'], '10.00')
        self.assertEqual(data['bin_location'], 'Yard Section A-1')

        # POST update
        payload = {
            'inventory_item': str(self.item.pk),
            'branch': str(self.branch.pk),
            'quantity_on_hand': '22.00',
            'bin_location': 'Yard Section A-2',
        }
        post_resp = self.client.post(edit_url, payload)
        self.assertRedirects(post_resp, reverse('inventory_supplies:warehouse_stock_list'))
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.quantity_on_hand, Decimal('22.00'))
        self.assertEqual(self.stock.bin_location, 'Yard Section A-2')

    def test_warehouse_stock_delete_success(self):
        self.client.login(username='stock_manager', password='Password123!')
        delete_url = reverse('inventory_supplies:warehouse_stock_delete', kwargs={'pk': self.stock.pk})
        resp = self.client.post(delete_url)
        self.assertRedirects(resp, reverse('inventory_supplies:warehouse_stock_list'))
        self.assertFalse(WarehouseStock.objects.filter(pk=self.stock.pk).exists())


class StockMovementLedgerViewTest(TestCase):
    """
    Tests for StockMovement dedicated audit ledger view.
    URL: /inventory/movements/
    """
    def setUp(self):
        self.branch = Branch.objects.create(code='CAI-FZ-01', name='Cairo Free Zone Yard', is_active=True)
        self.user = User.objects.create_user(
            username='ledger_viewer',
            email='ledger@alnadaoil.com',
            password='Password123!',
            role=User.Role.ADMIN,
            branch=self.branch,
        )
        self.category = ItemCategory.objects.create(name='Pipes', code='PIPES', created_by=self.user)
        self.item = InventoryItem.objects.create(
            item_code='PIPE-DP-5',
            name='5" Drill Pipe',
            category=self.category,
            unit_cost=Decimal('500.00'),
            created_by=self.user,
        )
        StockMovement.objects.create(
            movement_type=StockMovement.MovementType.STOCK_IN,
            inventory_item=self.item,
            destination_branch=self.branch,
            quantity=Decimal('50.00'),
            reference_number='MOV-2026-TEST-01',
            created_by=self.user,
        )

    def test_movement_ledger_renders_cleanly(self):
        self.client.login(username='ledger_viewer', password='Password123!')
        resp = self.client.get(reverse('inventory_supplies:stock_movement_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Stock Movements &amp; Yard Audit Ledger')
        self.assertContains(resp, 'MOV-2026-TEST-01')
        self.assertContains(resp, 'PIPE-DP-5')




