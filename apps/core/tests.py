from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from apps.core.models import Branch
from apps.core.seeder import run_seeder

User = get_user_model()


class CoreModelAndViewsTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.branch = Branch.objects.create(
            code='TST-01',
            name='Test Branch',
            phone='+20 100 000 0000',
            is_active=True
        )
        self.user = User.objects.create_user(
            username='auth_admin',
            email='admin@nada.com',
            password='securepassword',
            role=User.Role.ADMIN,
            branch=self.branch,
            is_staff=True,
            is_superuser=True
        )

    def test_branch_str(self):
        self.assertEqual(str(self.branch), 'TST-01 - Test Branch')

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse('core:dashboard'))
        self.assertRedirects(response, f"/accounts/login/?next={reverse('core:dashboard')}")

    def test_authenticated_dashboard_view(self):
        self.client.login(username='auth_admin', password='securepassword')
        response = self.client.get(reverse('core:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Nada ERP — Base Ready Dashboard')
        self.assertContains(response, 'Configured Branches')
        self.assertContains(response, 'System Users')

    def test_htmx_stats_view(self):
        self.client.login(username='auth_admin', password='securepassword')
        response = self.client.get(reverse('core:htmx_stats'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Branch Network')
        self.assertContains(response, 'Base Ready')

    def test_admin_default_look_and_modules(self):
        self.client.login(username='auth_admin', password='securepassword')
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 200)
        # Verify default Django admin styling is used, no custom css
        self.assertNotContains(response, 'custom_admin.css')
        self.assertContains(response, 'admin/css/base.css')
        self.assertContains(response, 'Accounts')
        self.assertContains(response, 'Core')
        # Premature domain modules must not appear
        self.assertNotContains(response, '/admin/contracting/')
        self.assertNotContains(response, '/admin/real_estate/')
        self.assertNotContains(response, '/admin/treasury/')
        self.assertNotContains(response, '/admin/procurement/')

    def test_seeder_execution(self):
        output = []
        run_seeder(stdout_write=output.append)
        self.assertTrue(any('primary branch' in line.lower() for line in output))
        self.assertTrue(any('admin' in line.lower() for line in output))

    def test_clean_base_branding(self):
        # Unauthenticated login page
        resp_login = self.client.get(reverse('accounts:login'))
        self.assertContains(resp_login, 'Business Management Suite')
        self.assertNotContains(resp_login, 'Real Estate & Contracting Platform')

        # Authenticated base dashboard
        self.client.login(username='auth_admin', password='securepassword')
        resp_dash = self.client.get(reverse('core:dashboard'))
        self.assertContains(resp_dash, 'Base Platform Dashboard | Nada ERP')
        self.assertNotContains(resp_dash, 'Real Estate & Contracting Platform')
        self.assertContains(resp_dash, 'Search users, branches, settings...')
        self.assertNotContains(resp_dash, 'Search units, contractors, vouchers...')

    def test_alnada_oil_branding_and_assets(self):
        # Verify login page contains authentic Al Nada Oil branding
        resp_login = self.client.get(reverse('accounts:login'))
        self.assertContains(resp_login, 'Al Nada Oil Services Free Zone')
        self.assertContains(resp_login, 'alnada-logo.png')
        self.assertContains(resp_login, 'Sales@alnadaoil.com')

        # Verify dashboard contains Al Nada Oil taxonomy and branding
        self.client.login(username='auth_admin', password='securepassword')
        resp_dash = self.client.get(reverse('core:dashboard'))
        self.assertContains(resp_dash, 'Al Nada Oil Services Free Zone')
        self.assertContains(resp_dash, 'alnada-logo.png')
        self.assertContains(resp_dash, 'custom_admin.css')
        self.assertContains(resp_dash, 'Wellhead Equipment')
        self.assertContains(resp_dash, 'Drilling Tools Rentals')
        self.assertContains(resp_dash, 'Pipe Lines & Fittings')
        self.assertContains(resp_dash, 'Heavy Equipment Services')

    def test_switch_branch_view(self):
        branch2 = Branch.objects.create(code='CAI-FZ-99', name='Alexandria Free Zone Branch', is_active=True)
        # Unauthenticated redirect
        resp_unauth = self.client.get(reverse('core:switch_branch', kwargs={'pk': branch2.pk}))
        self.assertEqual(resp_unauth.status_code, 302)

        # Authenticated switch
        self.client.login(username='auth_admin', password='securepassword')
        resp = self.client.get(
            reverse('core:switch_branch', kwargs={'pk': branch2.pk}),
            HTTP_REFERER='/rentals/tools/'
        )
        self.assertRedirects(resp, '/rentals/tools/')
        self.assertEqual(self.client.session['active_branch_id'], branch2.pk)

        # Switching to non-existent or inactive branch returns 404
        resp_404 = self.client.get(reverse('core:switch_branch', kwargs={'pk': 999999}))
        self.assertEqual(resp_404.status_code, 404)

    def test_universal_search_endpoint(self):
        from apps.drilling_rentals.models import DrillingTool, RentalContract
        from apps.inventory_supplies.models import ItemCategory, InventoryItem
        from apps.logistics_freight.models import FreeZoneShipment, DispatchManifest
        from decimal import Decimal

        cat = ItemCategory.objects.create(name='Pipes', code='PIPES', is_active=True)
        InventoryItem.objects.create(
            item_code='SKU-SEARCH-01',
            name='High Pressure Gate Valve 10K',
            category=cat,
            unit_cost=Decimal('100.00'),
        )
        DrillingTool.objects.create(
            serial_number='SN-SEARCH-DP-99',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
        )
        RentalContract.objects.create(
            contract_number='RNT-SEARCH-77',
            client_name='GUPCO Search Operator',
            rig_name='Rig-Search-1',
            day_rate_usd=Decimal('1500.00'),
            start_date=timezone.now().date(),
        )
        FreeZoneShipment.objects.create(
            bill_of_lading='BL-SEARCH-999',
            customs_declaration_number='DEC-SEARCH-888',
            shipper='Cameron Global',
            container_number='CONT-01',
            goods_description='Valves',
        )
        DispatchManifest.objects.create(
            manifest_number='MNF-SEARCH-55',
            carrier_name='Al Nada Logistics',
            destination_field='Morgan Field',
            transit_permit_number='PERMIT-777',
            driver_name='Kareem Driver',
            vehicle_plate='PLT-777',
        )

        self.client.login(username='auth_admin', password='securepassword')

        # 1. Search short query
        resp_short = self.client.get(reverse('core:universal_search') + '?q=a')
        self.assertEqual(resp_short.status_code, 200)
        self.assertContains(resp_short, 'Quick Navigation Shortcuts')

        # 2. Search inventory item via HTML / HTMX
        resp_item = self.client.get(reverse('core:universal_search') + '?q=SKU-SEARCH')
        self.assertEqual(resp_item.status_code, 200)
        self.assertContains(resp_item, 'SKU-SEARCH-01')
        self.assertContains(resp_item, 'Store Inventory')

        # 3. Search drilling tool via HTML
        resp_tool = self.client.get(reverse('core:universal_search') + '?q=SEARCH-DP')
        self.assertEqual(resp_tool.status_code, 200)
        self.assertContains(resp_tool, 'SN-SEARCH-DP-99')
        self.assertContains(resp_tool, 'Drilling Tool')

        # 4. Search rental contract
        resp_contract = self.client.get(reverse('core:universal_search') + '?q=GUPCO')
        self.assertEqual(resp_contract.status_code, 200)
        self.assertContains(resp_contract, 'RNT-SEARCH-77')
        self.assertContains(resp_contract, 'Rental Contract')

        # 5. Search JSON format
        resp_json = self.client.get(reverse('core:universal_search') + '?q=SEARCH&format=json')
        self.assertEqual(resp_json.status_code, 200)
        data = resp_json.json()
        self.assertIn('results', data)
        self.assertGreaterEqual(data['total_count'], 4)
        categories = [r['category'] for r in data['results']]
        self.assertIn('Drilling Tool', categories)
        self.assertIn('Rental Contract', categories)
        self.assertIn('Store Inventory', categories)

        # 6. Search with space matching enum with underscore (e.g. 'drill pipe' -> DRILL_PIPE)
        resp_space = self.client.get(reverse('core:universal_search') + '?q=drill pipe')
        self.assertEqual(resp_space.status_code, 200)
        self.assertContains(resp_space, 'SN-SEARCH-DP-99')

        # 7. Search store item by category name (e.g. 'Pipes')
        resp_cat = self.client.get(reverse('core:universal_search') + '?q=Pipes')
        self.assertEqual(resp_cat.status_code, 200)
        self.assertContains(resp_cat, 'SKU-SEARCH-01')

        # 8. Search shipment by goods description (e.g. 'Valves')
        resp_desc = self.client.get(reverse('core:universal_search') + '?q=Valves')
        self.assertEqual(resp_desc.status_code, 200)
        self.assertContains(resp_desc, 'DEC-SEARCH-888')

    def test_dashboard_contains_inventory_supplies_and_active_yard_scoping(self):
        """Dashboard must display Phase 2 Store & Supplies operational catalog and scoped metrics."""
        self.client.login(username='auth_admin', password='securepassword')
        resp = self.client.get(reverse('core:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'General Store & Inventory Catalog')
        self.assertContains(resp, 'Recent Stock Movements')

    def test_switch_branch_prevents_redirect_loop(self):
        """When HTTP_REFERER contains switch-branch itself, view must redirect to dashboard to avoid loop."""
        self.client.login(username='auth_admin', password='securepassword')
        loop_url = f'/core/switch-branch/{self.branch.pk}/'
        resp = self.client.get(loop_url, HTTP_REFERER=loop_url)
        self.assertRedirects(resp, reverse('core:dashboard'))

    def test_branch_switch_and_yard_scoping_across_app(self):
        """
        Switching active branch must strictly scope metrics on:
        1. Dashboard (/): yard stock units, yard stock count, scoped yard items, yard tools.
        2. HTMX stats (/htmx/stats/): rendered active yard name and stats.
        3. Store Inventory (/inventory/items/): active branch stock counts and ?yard_only=1 filtering.
        4. Drilling Rentals (/rentals/tools/): active yard available tools count and ?in_yard=1 filtering.
        """
        from decimal import Decimal
        from apps.inventory_supplies.models import ItemCategory, InventoryItem, WarehouseStock
        from apps.drilling_rentals.models import DrillingTool

        # Setup 2 branches
        branch_fz = Branch.objects.create(code='CAI-FZ-01', name='Cairo Free Zone Logistics Yard', is_active=True)
        branch_hq = Branch.objects.create(code='CAI-HQ-01', name='Cairo Maadi HQ', is_active=True)

        cat = ItemCategory.objects.create(name='Pipes & Fittings', code='PIPE-FIT', is_active=True)
        item1 = InventoryItem.objects.create(
            item_code='SKU-VALVE-1',
            name='Gate Valve 10K',
            category=cat,
            unit_cost=Decimal('500.00'),
            minimum_reorder_level=5,
        )
        item2 = InventoryItem.objects.create(
            item_code='SKU-PIPE-2',
            name='Drill Collar 6-1/2',
            category=cat,
            unit_cost=Decimal('1200.00'),
            minimum_reorder_level=2,
        )

        # Stock allocations:
        # Free Zone: Item 1 has 40 units, Item 2 has 20 units (Total units: 60, Items count: 2)
        # HQ: Item 1 has 5 units (Total units: 5, Items count: 1)
        WarehouseStock.objects.create(inventory_item=item1, branch=branch_fz, quantity_on_hand=Decimal('40.000'), bin_location='BAY-A1')
        WarehouseStock.objects.create(inventory_item=item2, branch=branch_fz, quantity_on_hand=Decimal('20.000'), bin_location='BAY-B2')
        WarehouseStock.objects.create(inventory_item=item1, branch=branch_hq, quantity_on_hand=Decimal('5.000'), bin_location='HQ-STORE')

        # Drilling Tools:
        # Tool 1 located at Cairo Free Zone Logistics Yard
        # Tool 2 located at Cairo Maadi HQ
        tool1 = DrillingTool.objects.create(
            serial_number='SN-FZ-001',
            tool_type=DrillingTool.ToolType.DRILL_PIPE,
            api_connection='NC50',
            grade='S-135',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo Free Zone Logistics Yard',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )
        tool2 = DrillingTool.objects.create(
            serial_number='SN-HQ-002',
            tool_type=DrillingTool.ToolType.HWDP,
            api_connection='NC50',
            grade='AISI-4145H',
            outer_diameter=Decimal('5.000'),
            current_location='Cairo Maadi HQ',
            status=DrillingTool.ToolStatus.AVAILABLE,
        )

        self.client.login(username='auth_admin', password='securepassword')

        # 1. Switch to Free Zone branch
        resp_sw1 = self.client.get(reverse('core:switch_branch', kwargs={'pk': branch_fz.pk}))
        self.assertEqual(self.client.session.get('active_branch_id'), branch_fz.pk)

        # Verify Dashboard at Free Zone
        resp_dash_fz = self.client.get(reverse('core:dashboard'))
        self.assertEqual(resp_dash_fz.context['active_branch'], branch_fz)
        self.assertEqual(resp_dash_fz.context['active_branch_stock_units'], Decimal('60.000'))
        self.assertEqual(resp_dash_fz.context['active_branch_stocks_count'], 2)
        self.assertEqual(resp_dash_fz.context['yard_tools_count'], 1)
        self.assertEqual(resp_dash_fz.context['yard_available_tools_count'], 1)
        # Check annotated yard quantities on items
        items_dict_fz = {i.item_code: i.yard_qty for i in resp_dash_fz.context['recent_inventory_items']}
        self.assertEqual(items_dict_fz.get('SKU-VALVE-1'), Decimal('40.000'))
        self.assertEqual(items_dict_fz.get('SKU-PIPE-2'), Decimal('20.000'))

        # Verify HTMX stats endpoint reflects Free Zone
        resp_htmx_fz = self.client.get(reverse('core:htmx_stats'))
        self.assertEqual(resp_htmx_fz.status_code, 200)
        self.assertContains(resp_htmx_fz, 'Cairo Free Zone Logistics Yard')

        # Verify Inventory list at Free Zone
        resp_inv_fz = self.client.get(reverse('inventory_supplies:item_list'))
        self.assertEqual(resp_inv_fz.context['active_branch'], branch_fz)
        self.assertEqual(resp_inv_fz.context['active_branch_total_units'], Decimal('60.000'))
        self.assertEqual(resp_inv_fz.context['active_branch_stock_count'], 2)

        # 2. Switch to HQ branch
        resp_sw2 = self.client.get(reverse('core:switch_branch', kwargs={'pk': branch_hq.pk}))
        self.assertEqual(self.client.session.get('active_branch_id'), branch_hq.pk)

        # Verify Dashboard at HQ
        resp_dash_hq = self.client.get(reverse('core:dashboard'))
        self.assertEqual(resp_dash_hq.context['active_branch'], branch_hq)
        self.assertEqual(resp_dash_hq.context['active_branch_stock_units'], Decimal('5.000'))
        self.assertEqual(resp_dash_hq.context['active_branch_stocks_count'], 1)
        self.assertEqual(resp_dash_hq.context['yard_tools_count'], 1)
        items_dict_hq = {i.item_code: i.yard_qty for i in resp_dash_hq.context['recent_inventory_items']}
        self.assertEqual(items_dict_hq.get('SKU-VALVE-1'), Decimal('5.000'))
        self.assertEqual(items_dict_hq.get('SKU-PIPE-2'), 0)

        # Verify Inventory list at HQ and yard_only filtering
        resp_inv_hq = self.client.get(reverse('inventory_supplies:item_list'))
        self.assertEqual(resp_inv_hq.context['active_branch_total_units'], Decimal('5.000'))
        self.assertEqual(resp_inv_hq.context['active_branch_stock_count'], 1)

        resp_inv_hq_yard_only = self.client.get(reverse('inventory_supplies:item_list') + '?yard_only=1')
        hq_item_codes = [i.item_code for i in resp_inv_hq_yard_only.context['items']]
        self.assertIn('SKU-VALVE-1', hq_item_codes)
        self.assertNotIn('SKU-PIPE-2', hq_item_codes)

        # Verify Drilling tools list at HQ and in_yard filtering
        resp_tools_hq = self.client.get(reverse('drilling_rentals:tool_list') + '?in_yard=1')
        hq_tools_serials = [t.serial_number for t in resp_tools_hq.context['tools']]
        self.assertIn('SN-HQ-002', hq_tools_serials)
        self.assertNotIn('SN-FZ-001', hq_tools_serials)

    def test_switch_branch_updates_referer_query_param(self):
        """Switching branch when referer contains ?branch=X must update to ?branch=Y."""
        branch1 = Branch.objects.create(code='BR-01', name='Branch 1', is_active=True)
        branch2 = Branch.objects.create(code='BR-02', name='Branch 2', is_active=True)
        self.client.login(username='auth_admin', password='securepassword')

        referer_url = f'/inventory/items/?branch={branch1.pk}&other_param=val'
        resp = self.client.get(
            reverse('core:switch_branch', kwargs={'pk': branch2.pk}),
            HTTP_REFERER=referer_url
        )
        self.assertRedirects(resp, f'/inventory/items/?branch={branch2.pk}&other_param=val')
        self.assertEqual(self.client.session['active_branch_id'], branch2.pk)

    def test_operations_data_entry_view(self):
        """Verify Operations Master Data & Entry Hub renders with all tabs and counts."""
        self.client.login(username='auth_admin', password='securepassword')
        response = self.client.get(reverse('core:operations_data_entry'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Master Operations Hub')
        self.assertContains(response, 'Data Entry Hub')
        self.assertContains(response, 'Quick Data Entry &amp; Central Registry')

        # Test tabs
        for tab in ['contracts', 'suppliers', 'drivers', 'vehicles', 'clients', 'sites']:
            tab_resp = self.client.get(f"{reverse('core:operations_data_entry')}?tab={tab}")
            self.assertEqual(tab_resp.status_code, 200)
            self.assertEqual(tab_resp.context['active_tab'], tab)


# ==============================================================================
# Operations & Master Data Frontend CRUD Test Suite Import
# ==============================================================================
from apps.core.test_operations_crud import (
    OperationsCRUDTestCaseBase,
    OperationsContractsCRUDTest,
    OperationsSuppliersCRUDTest,
    OperationsDriversAndVehiclesCRUDTest,
    OperationsClientsCRUDTest,
    OperationsSitesCRUDTest,
    OperationsDataEntryHubTest,
    OperationsProjectsCRUDTest,
)
