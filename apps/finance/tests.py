"""
Unit tests for the Financial Management domain (apps.finance).
Verifies data models, commercial business logic, calculation engines, and invariants.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.core.models import Branch
from apps.inventory_supplies.models import InventoryItem, ItemCategory, StockMovement, WarehouseStock
from apps.finance.models import (
    BackToBackDeal,
    Client,
    ClientInvoice,
    ContractSchedule,
    ContractScheduleItem,
    CustodyExpenseLine,
    CustodyLiquidation,
    InvoiceLineItem,
    PassThroughSupply,
    Project,
    Site,
    SiteCustodyFloat,
    Supplier,
    SupplierBill,
    SupplierBillLineItem,
    TimesheetEntry,
    TripTicket,
)

User = get_user_model()


class FinancialManagementBaseTestCase(TestCase):
    """
    Common fixtures for finance domain testing.
    """
    def setUp(self):
        self.user = User.objects.create_user(
            username='finance_auditor',
            email='auditor@nada-oil.com',
            password='Password123!',
            role=User.Role.ACCOUNTANT
        )

        self.branch = Branch.objects.create(
            code='CAI-FZ-01',
            name='Cairo Free Zone Logistics Hub',
            is_active=True
        )

        self.client_gupco = Client.objects.create(
            code='CLI-GUPCO-01',
            name='Gulf of Suez Petroleum Company (GUPCO)',
            contact_person='Eng. Tarek Hegazy',
            email='finance@gupco.net',
            phone='+20 2 2706 3000',
            default_currency='USD',
            payment_terms_days=45,
            is_active=True,
            created_by=self.user
        )

        self.project_morgan = Project.objects.create(
            code='PRJ-GUPCO-MORGAN-2026',
            name='Morgan Marine Concession Workover Campaign',
            client=self.client_gupco,
            branch=self.branch,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            budget_usd=Decimal('750000.00'),
            status='ACTIVE',
            created_by=self.user
        )

        self.site_morgan_14 = Site.objects.create(
            code='STE-MRG-14',
            name='Morgan Marine Platform 14',
            project=self.project_morgan,
            client=self.client_gupco,
            region='GULF_OF_SUEZ',
            coordinates='28.1833, 33.3667',
            is_offshore=True,
            created_by=self.user
        )

        self.supplier_vallourec = Supplier.objects.create(
            code='SUP-VAL-01',
            name='Vallourec Oil & Gas France',
            supplier_type='MANUFACTURER',
            contact_person='Jean-Luc Dupont',
            email='orders@vallourec.com',
            phone='+33 1 49 09 35 00',
            payment_terms_days=60,
            is_active=True,
            created_by=self.user
        )


class CommercialMasterEntitiesTests(FinancialManagementBaseTestCase):
    """
    Verifies creation, string representations, and audit linkage of master commercial entities.
    """
    def test_client_str_and_properties(self):
        self.assertEqual(str(self.client_gupco), "CLI-GUPCO-01 - Gulf of Suez Petroleum Company (GUPCO)")
        self.assertTrue(self.client_gupco.is_active)
        self.assertEqual(self.client_gupco.default_currency, 'USD')

    def test_project_str_and_relationships(self):
        self.assertEqual(str(self.project_morgan), "PRJ-GUPCO-MORGAN-2026 - Morgan Marine Concession Workover Campaign")
        self.assertEqual(self.project_morgan.client, self.client_gupco)
        self.assertEqual(self.project_morgan.branch, self.branch)

    def test_site_str_and_offshore_flag(self):
        self.assertEqual(str(self.site_morgan_14), "STE-MRG-14 - Morgan Marine Platform 14")
        self.assertTrue(self.site_morgan_14.is_offshore)
        self.assertEqual(self.site_morgan_14.region, 'GULF_OF_SUEZ')

    def test_supplier_str_and_classification(self):
        self.assertEqual(str(self.supplier_vallourec), "SUP-VAL-01 - Vallourec Oil & Gas France")
        self.assertEqual(self.supplier_vallourec.supplier_type, 'MANUFACTURER')


class ClientBillingAndActivityIngestionTests(FinancialManagementBaseTestCase):
    """
    Verifies client invoice line aggregation, timesheet billing, and trip ticket costing.
    """
    def test_client_invoice_recalculate_totals(self):
        invoice = ClientInvoice.objects.create(
            invoice_number='INV-2026-001',
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            issue_date=date(2026, 4, 1),
            due_date=date(2026, 5, 15),
            currency='USD',
            tax_rate_percent=Decimal('0.00'),
            discount_amount=Decimal('500.00'),
            status='DRAFT',
            created_by=self.user
        )

        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='EQUIPMENT_RENTAL',
            description='5" Heavy Weight Drill Pipe Day Rate (15 Days)',
            quantity=Decimal('15.00'),
            unit_of_measure='DAY',
            unit_price=Decimal('1200.00'),
            total_price=Decimal('18000.00')
        )

        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='TIMESHEET',
            description='Senior Directional Drilling Engineer Field Services',
            quantity=Decimal('10.00'),
            unit_of_measure='DAY',
            unit_price=Decimal('850.00'),
            total_price=Decimal('8500.00')
        )

        invoice.recalculate_totals()
        self.assertEqual(invoice.subtotal, Decimal('26500.00'))
        self.assertEqual(invoice.tax_amount, Decimal('0.00'))
        self.assertEqual(invoice.total_amount, Decimal('26000.00'))  # 26500 - 500 discount

    def test_timesheet_entry_day_rate_calculation(self):
        ts_day = TimesheetEntry.objects.create(
            entry_number='TS-2026-001',
            employee_name='Ahmed Mansour',
            role_title='Senior Directional Driller',
            date=date(2026, 4, 10),
            hours_regular=Decimal('12.00'),
            hours_overtime=Decimal('2.00'),
            day_rate=Decimal('1000.00'),
            hourly_rate=Decimal('80.00'),
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            created_by=self.user
        )
        # day_rate (1000) + (2 hrs overtime * 80 * 1.5 = 240) = 1240.00
        billable = ts_day.calculate_billable_amount()
        self.assertEqual(billable, Decimal('1240.00'))

    def test_timesheet_entry_hourly_rate_calculation(self):
        ts_hourly = TimesheetEntry.objects.create(
            entry_number='TS-2026-002',
            employee_name='Mahmoud El-Sayed',
            role_title='Mud Logging Technician',
            date=date(2026, 4, 10),
            hours_regular=Decimal('8.00'),
            hours_overtime=Decimal('4.00'),
            day_rate=Decimal('0.00'),
            hourly_rate=Decimal('50.00'),
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            created_by=self.user
        )
        # (8 * 50 = 400) + (4 * 50 * 1.5 = 300) = 700.00
        billable = ts_hourly.calculate_billable_amount()
        self.assertEqual(billable, Decimal('700.00'))

    def test_trip_ticket_cost_calculation(self):
        ticket = TripTicket.objects.create(
            ticket_number='TRP-2026-001',
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            origin='Cairo Free Zone Yard',
            destination='Ras Shukheir Marine Base',
            departure_date=date(2026, 4, 15),
            cargo_type='TUBULARS',
            truck_plate='RED-5842',
            driver_name='Ibrahim Fawzy',
            start_odometer_km=Decimal('10450.00'),
            end_odometer_km=Decimal('10800.00'),  # 350 km
            rate_per_km=Decimal('4.50'),
            base_trip_charge=Decimal('500.00'),
            created_by=self.user
        )
        self.assertEqual(ticket.distance_km, Decimal('350.00'))
        # (350 * 4.50 = 1575.00) + 500 = 2075.00
        cost = ticket.calculate_trip_cost()
        self.assertEqual(cost, Decimal('2075.00'))


class SupplierAccountsPayableTests(FinancialManagementBaseTestCase):
    """
    Verifies supplier bill management, line item summation, and statuses.
    """
    def test_supplier_bill_totals_calculation(self):
        bill = SupplierBill.objects.create(
            bill_number='BIL-2026-010',
            supplier=self.supplier_vallourec,
            project=self.project_morgan,
            reference_po='PO-VAL-2026-90',
            bill_date=date(2026, 3, 20),
            due_date=date(2026, 5, 20),
            currency='USD',
            tax_amount=Decimal('0.00'),
            status='DRAFT',
            created_by=self.user
        )

        SupplierBillLineItem.objects.create(
            bill=bill,
            description='Sour Service Casing Coupling Inspection',
            expense_category='SITE_SERVICES',
            quantity=Decimal('20.00'),
            unit_cost=Decimal('150.00'),
            total_cost=Decimal('3000.00')
        )

        SupplierBillLineItem.objects.create(
            bill=bill,
            description='High Torque Thread Protectors (Set of 100)',
            expense_category='SPARE_PARTS_PROCUREMENT',
            quantity=Decimal('5.00'),
            unit_cost=Decimal('800.00'),
            total_cost=Decimal('4000.00')
        )

        bill.recalculate_totals()
        self.assertEqual(bill.subtotal, Decimal('7000.00'))
        self.assertEqual(bill.total_amount, Decimal('7000.00'))


class BackToBackDealProfitabilityTests(FinancialManagementBaseTestCase):
    """
    Verifies back-to-back deal gross profit and profit margin percentage calculations,
    including division-by-zero protection.
    """
    def test_back_to_back_profitable_deal(self):
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-2026-001',
            title='Morgan 14 Drilling Tubular Sublease from Vallourec',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            project=self.project_morgan,
            site=self.site_morgan_14,
            deal_type='EQUIPMENT_SUBLEASE',
            client_revenue=Decimal('120000.00'),
            supplier_cost=Decimal('90000.00'),
            currency='USD',
            status='ACTIVE',
            created_by=self.user
        )
        self.assertEqual(deal.calculate_gross_profit(), Decimal('30000.00'))
        # ((120000 - 90000) / 120000) * 100 = 25.00%
        self.assertEqual(deal.calculate_profit_margin(), Decimal('25.00'))
        self.assertTrue(deal.is_profitable)
        self.assertFalse(deal.is_loss_making)

    def test_back_to_back_loss_making_deal(self):
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-2026-002',
            title='Emergency Desert Heavy Hauling Underestimation',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            deal_type='FREIGHT_SUBCONTRACT',
            client_revenue=Decimal('15000.00'),
            supplier_cost=Decimal('18500.00'),
            currency='USD',
            status='ACTIVE',
            created_by=self.user
        )
        self.assertEqual(deal.calculate_gross_profit(), Decimal('-3500.00'))
        # ((-3500) / 15000) * 100 = -23.33%
        self.assertEqual(deal.calculate_profit_margin(), Decimal('-23.33'))
        self.assertFalse(deal.is_profitable)
        self.assertTrue(deal.is_loss_making)

    def test_back_to_back_zero_revenue_division_protection(self):
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-2026-003',
            title='Cancelled Deal / Zero Revenue Preliminary Assessment',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            client_revenue=Decimal('0.00'),
            supplier_cost=Decimal('5000.00'),
            currency='USD',
            status='DRAFT',
            created_by=self.user
        )
        self.assertEqual(deal.calculate_gross_profit(), Decimal('-5000.00'))
        # Must safely return Decimal('0.00') without ZeroDivisionError
        self.assertEqual(deal.calculate_profit_margin(), Decimal('0.00'))


class SiteCustodyLiquidationTests(FinancialManagementBaseTestCase):
    """
    Verifies site cash float liquidation, OpEx vs. G&A separation, and settlement balances.
    """
    def setUp(self):
        super().setUp()
        self.custody_float = SiteCustodyFloat.objects.create(
            float_number='CST-2026-015',
            custodian=self.user,
            project=self.project_morgan,
            site=self.site_morgan_14,
            advance_amount=Decimal('50000.00'),
            advance_date=date(2026, 4, 1),
            currency='EGP',
            status='ACTIVE',
            created_by=self.user
        )

    def test_custody_liquidation_opex_vs_gna_reconciliation_surplus(self):
        liquidation = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-2026-088',
            custody_float=self.custody_float,
            liquidation_date=date(2026, 4, 25),
            status='APPROVED',
            created_by=self.user
        )

        # OpEx 1: Rig Generator Fuel
        CustodyExpenseLine.objects.create(
            liquidation=liquidation,
            expense_date=date(2026, 4, 5),
            expense_type='OPEX',
            expense_category='RIG_FUEL_LUBRICANTS',
            description='500L Diesel for auxiliary rig generator',
            receipt_number='REC-MISR-778',
            vendor_name='Misr Petroleum Ras Shukheir',
            amount=Decimal('18000.00')
        )

        # OpEx 2: Emergency Tubular Repair
        CustodyExpenseLine.objects.create(
            liquidation=liquidation,
            expense_date=date(2026, 4, 12),
            expense_type='OPEX',
            expense_category='EQUIPMENT_REPAIR',
            description='Emergency thread re-dressing on site rotary sub',
            receipt_number='VOU-WELD-02',
            vendor_name='Red Sea Machine Shop',
            amount=Decimal('12500.00')
        )

        # G&A 1: Field Mobile Satellite Communication
        CustodyExpenseLine.objects.create(
            liquidation=liquidation,
            expense_date=date(2026, 4, 15),
            expense_type='G_AND_A',
            expense_category='COMMUNICATIONS',
            description='Thuraya satellite recharge card for field office',
            receipt_number='SAT-CARD-99',
            vendor_name='Telecom Egypt',
            amount=Decimal('4500.00')
        )

        # G&A 2: Site Office Stationery
        CustodyExpenseLine.objects.create(
            liquidation=liquidation,
            expense_date=date(2026, 4, 18),
            expense_type='G_AND_A',
            expense_category='OFFICE_SUPPLIES',
            description='Field daily log sheets, toner, and stationery binders',
            receipt_number='PAP-014',
            vendor_name='Gharib Stationery Ras Gharib',
            amount=Decimal('2000.00')
        )

        self.assertEqual(liquidation.calculate_total_opex(), Decimal('30500.00'))  # 18000 + 12500
        self.assertEqual(liquidation.calculate_total_g_and_a(), Decimal('6500.00'))  # 4500 + 2000
        self.assertEqual(liquidation.calculate_total_expenses(), Decimal('37000.00'))

        # Advance was 50000. Total expenses 37000. Surplus returned = 13000.00
        self.assertEqual(liquidation.calculate_settlement_balance(), Decimal('13000.00'))

        # Float remaining balance verification
        self.assertEqual(self.custody_float.total_liquidated(), Decimal('37000.00'))
        self.assertEqual(self.custody_float.remaining_balance(), Decimal('13000.00'))

    def test_custody_liquidation_overspend_deficit(self):
        liquidation = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-2026-089',
            custody_float=self.custody_float,
            liquidation_date=date(2026, 4, 30),
            status='APPROVED',
            created_by=self.user
        )

        CustodyExpenseLine.objects.create(
            liquidation=liquidation,
            expense_date=date(2026, 4, 20),
            expense_type='OPEX',
            expense_category='EQUIPMENT_REPAIR',
            description='Offshore crane emergency hydraulic hose replacement',
            receipt_number='REC-CRANE-11',
            vendor_name='Suez Marine Services',
            amount=Decimal('54000.00')
        )

        # Total expenses 54000 > Advance 50000 -> Deficit = -4000.00
        self.assertEqual(liquidation.calculate_total_expenses(), Decimal('54000.00'))
        self.assertEqual(liquidation.calculate_settlement_balance(), Decimal('-4000.00'))
        self.assertEqual(self.custody_float.remaining_balance(), Decimal('-4000.00'))


class PassThroughSupplyNeutralityTests(FinancialManagementBaseTestCase):
    """
    Verifies third-party pass-through drop-ship calculations AND ensures the strict invariant:
    physical warehouse stock is NEVER mutated and NO StockMovement records are generated.
    """
    def setUp(self):
        super().setUp()
        self.category = ItemCategory.objects.create(
            name='Wellhead Spares & Valves',
            code='VALVES',
            is_active=True
        )

        self.item = InventoryItem.objects.create(
            item_code='SKU-GATE-VALVE-5K',
            name='5-1/8" 5000 PSI Flanged Gate Valve',
            category=self.category,
            part_number='GV-518-5K',
            unit_of_measure='PIECE',
            unit_cost=Decimal('4200.00'),
            currency='USD',
            is_active=True
        )

        self.wh_stock = WarehouseStock.objects.create(
            inventory_item=self.item,
            branch=self.branch,
            quantity_on_hand=Decimal('10.00'),
            bin_location='YARD-BAY-4'
        )

    def test_pass_through_profitability_and_stock_neutrality(self):
        # Baseline check before pass-through transaction
        initial_stock = WarehouseStock.objects.get(id=self.wh_stock.id).quantity_on_hand
        initial_movement_count = StockMovement.objects.count()
        self.assertEqual(initial_stock, Decimal('10.00'))

        # Create drop-ship pass-through transaction directly to site
        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-2026-004',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            inventory_item=self.item,
            item_description='5-1/8" 5000 PSI Flanged Gate Valve (Direct Rig Delivery)',
            quantity=Decimal('4.00'),
            unit_of_measure='PIECE',
            supplier_unit_cost=Decimal('3800.00'),
            supplier_total_cost=Decimal('15200.00'),
            client_unit_price=Decimal('5500.00'),
            client_total_price=Decimal('22000.00'),
            supplier_po_reference='PO-VAL-9912',
            client_delivery_ticket='DEL-GUPCO-MRG-14-01',
            delivery_date=date(2026, 4, 18),
            status='DELIVERED_TO_SITE',
            created_by=self.user
        )

        # Check profit: 22000 - 15200 = 6800.00
        self.assertEqual(pts.calculate_gross_profit(), Decimal('6800.00'))
        # ((22000 - 15200) / 22000) * 100 = 30.91%
        self.assertEqual(pts.calculate_profit_margin(), Decimal('30.91'))

        # STRICT INVARIANT VERIFICATION:
        # WarehouseStock quantity must NOT change
        stock_after = WarehouseStock.objects.get(id=self.wh_stock.id).quantity_on_hand
        self.assertEqual(stock_after, Decimal('10.00'))

        # StockMovement records must NOT increase
        movement_count_after = StockMovement.objects.count()
        self.assertEqual(movement_count_after, initial_movement_count)


class ContractScopeVerificationEngineTests(FinancialManagementBaseTestCase):
    """
    Verifies the contract line-item scope validation engine across all status outcomes:
    IN_SCOPE, SCHEDULE_EXPIRED, OUT_OF_SCOPE_UNLISTED, OUT_OF_SCOPE_INACTIVE,
    QUANTITY_EXCEEDED, and RATE_MISMATCH.
    """
    def setUp(self):
        super().setUp()
        self.schedule = ContractSchedule.objects.create(
            schedule_number='SCH-2026-GUPCO-01',
            contract_reference='CTR-GUPCO-DRL-2026',
            client=self.client_gupco,
            project=self.project_morgan,
            title='Authorized Downhole Tubulars and Transport Schedule',
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            ceiling_budget_usd=Decimal('500000.00'),
            is_active=True,
            created_by=self.user
        )

        self.item_dp = ContractScheduleItem.objects.create(
            schedule=self.schedule,
            item_code='TOOL-DP-500',
            description='5" Range 2 S-135 Drill Pipe',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('150.00'),
            max_authorized_quantity=Decimal('100.00'),
            consumed_quantity=Decimal('40.00'),
            unit_of_measure='DAY',
            is_active=True
        )

        self.item_inactive = ContractScheduleItem.objects.create(
            schedule=self.schedule,
            item_code='TOOL-DC-800',
            description='8" Spiral Drill Collars',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('220.00'),
            max_authorized_quantity=Decimal('50.00'),
            consumed_quantity=Decimal('0.00'),
            unit_of_measure='DAY',
            is_active=False
        )

    def test_scope_validation_in_scope_success(self):
        res = self.schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('20.00'),
            proposed_rate=Decimal('150.00'),
            as_of_date=date(2026, 6, 15)
        )
        self.assertTrue(res.is_in_scope)
        self.assertEqual(res.status_code, 'IN_SCOPE')
        self.assertEqual(res.authorized_rate, Decimal('150.00'))
        self.assertEqual(res.available_quantity, Decimal('60.00'))  # 100 - 40

    def test_scope_validation_unlisted_item(self):
        res = self.schedule.validate_service_request(
            item_code='TOOL-UNKNOWN-999',
            requested_quantity=Decimal('10.00')
        )
        self.assertFalse(res.is_in_scope)
        self.assertEqual(res.status_code, 'OUT_OF_SCOPE_UNLISTED')

    def test_scope_validation_inactive_item(self):
        res = self.schedule.validate_service_request(
            item_code='TOOL-DC-800',
            requested_quantity=Decimal('5.00')
        )
        self.assertFalse(res.is_in_scope)
        self.assertEqual(res.status_code, 'OUT_OF_SCOPE_INACTIVE')

    def test_scope_validation_quantity_exceeded(self):
        # 40 consumed + 70 requested = 110 > 100 max
        res = self.schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('70.00')
        )
        self.assertFalse(res.is_in_scope)
        self.assertEqual(res.status_code, 'QUANTITY_EXCEEDED')
        self.assertEqual(res.available_quantity, Decimal('60.00'))

    def test_scope_validation_rate_mismatch(self):
        res = self.schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('10.00'),
            proposed_rate=Decimal('185.00')  # Agreed is 150.00
        )
        self.assertFalse(res.is_in_scope)
        self.assertEqual(res.status_code, 'RATE_MISMATCH')
        self.assertEqual(res.authorized_rate, Decimal('150.00'))

    def test_scope_validation_schedule_expired_date(self):
        res = self.schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('10.00'),
            as_of_date=date(2027, 2, 1)  # After 2026-12-31
        )
        self.assertFalse(res.is_in_scope)
        self.assertEqual(res.status_code, 'SCHEDULE_EXPIRED')

    def test_scope_validation_schedule_deactivated(self):
        self.schedule.is_active = False
        self.schedule.save()
        res = self.schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('10.00')
        )
        self.assertFalse(res.is_in_scope)
        self.assertEqual(res.status_code, 'SCHEDULE_EXPIRED')


class FinanceAdminIntegrationTests(FinancialManagementBaseTestCase):
    """
    Verifies that the Django admin views render for all financial models with BaseAuditAdmin.
    """
    def setUp(self):
        super().setUp()
        self.admin_user = User.objects.create_superuser(
            username='super_auditor',
            email='admin@nada-oil.com',
            password='AdminPassword123!'
        )
        self.client.login(username='super_auditor', password='AdminPassword123!')

    def test_admin_changelist_views(self):
        endpoints = [
            'admin:finance_client_changelist',
            'admin:finance_project_changelist',
            'admin:finance_site_changelist',
            'admin:finance_supplier_changelist',
            'admin:finance_clientinvoice_changelist',
            'admin:finance_timesheetentry_changelist',
            'admin:finance_tripticket_changelist',
            'admin:finance_supplierbill_changelist',
            'admin:finance_backtobackdeal_changelist',
            'admin:finance_sitecustodyfloat_changelist',
            'admin:finance_custodyliquidation_changelist',
            'admin:finance_passthroughsupply_changelist',
            'admin:finance_contractschedule_changelist',
        ]
        for url_name in endpoints:
            url = reverse(url_name)
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"Changelist failed for {url_name}")


class FinanceCommandDashboardAndExchangeRateTests(FinancialManagementBaseTestCase):
    """
    Verifies:
    1. Dollar currency exchange rate input on BackToBackDeal and equivalent value properties.
    2. Finance Command dashboard live KPI metrics across all 8 commercial streams.
    3. Removal of Arabic title (بونات النقل) from Transport by Trip.
    4. Explanations for 'Mark as Billed' in Manpower Supply.
    """
    def setUp(self):
        super().setUp()
        self.client.login(username='finance_auditor', password='Password123!')

    def test_back_to_back_deal_exchange_rate_properties(self):
        # USD deal with 50.00 exchange rate
        deal_usd = BackToBackDeal.objects.create(
            deal_number='B2B-TEST-001',
            title='CAT 336D Excavator Heavy Dig',
            deal_type='EQUIPMENT_SUBLEASE',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            project=self.project_morgan,
            currency='USD',
            exchange_rate=Decimal('50.00'),
            client_revenue=Decimal('10000.00'),
            supplier_cost=Decimal('7000.00'),
            created_by=self.user,
        )
        self.assertEqual(deal_usd.calculate_gross_profit(), Decimal('3000.00'))
        # Equivalent EGP = USD * 50.00
        self.assertEqual(deal_usd.equivalent_revenue, Decimal('500000.00'))
        self.assertEqual(deal_usd.equivalent_cost, Decimal('350000.00'))
        self.assertEqual(deal_usd.equivalent_profit, Decimal('150000.00'))

        # EGP deal with 50.00 exchange rate
        deal_egp = BackToBackDeal.objects.create(
            deal_number='B2B-TEST-002',
            title='Rig Site Pad Compaction',
            deal_type='EQUIPMENT_SUBLEASE',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            project=self.project_morgan,
            currency='EGP',
            exchange_rate=Decimal('50.00'),
            client_revenue=Decimal('50000.00'),
            supplier_cost=Decimal('35000.00'),
            created_by=self.user,
        )
        # Equivalent USD = EGP / 50.00
        self.assertEqual(deal_egp.equivalent_revenue, Decimal('1000.00'))
        self.assertEqual(deal_egp.equivalent_cost, Decimal('700.00'))
        self.assertEqual(deal_egp.equivalent_profit, Decimal('300.00'))

    def test_finance_command_dashboard_aggregates(self):
        # Create deals to ensure aggregates compute
        BackToBackDeal.objects.create(
            deal_number='B2B-TEST-003',
            title='Rig Generator 500kVA',
            deal_type='EQUIPMENT_SUBLEASE',
            client=self.client_gupco,
            supplier=self.supplier_vallourec,
            project=self.project_morgan,
            currency='USD',
            exchange_rate=Decimal('50.00'),
            client_revenue=Decimal('2500.00'),
            supplier_cost=Decimal('1500.00'),
            created_by=self.user,
        )
        PassThroughSupply.objects.create(
            transaction_number='PTS-TEST-001',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            item_description='Cameron 2-1/16 Gate Valve Seal Kit',
            quantity=Decimal('4.00'),
            supplier_unit_cost=Decimal('200.00'),
            supplier_total_cost=Decimal('800.00'),
            client_unit_price=Decimal('350.00'),
            client_total_price=Decimal('1400.00'),
            delivery_date=date(2026, 1, 15),
            status='DELIVERED_TO_SITE',
            created_by=self.user,
        )
        response = self.client.get(reverse('finance:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Financial Command')
        self.assertContains(response, 'Equipment Rental')
        self.assertContains(response, 'Manpower Supply')
        self.assertContains(response, 'Transport by Trip')
        self.assertContains(response, 'Liquid Hauling by KM')
        self.assertContains(response, 'Site Maintenance')
        self.assertContains(response, 'Spare Parts Drop-Ship')
        self.assertContains(response, 'Client Invoicing')
        self.assertContains(response, 'Supplier Payables')

    def test_transport_trips_removes_arabic_title(self):
        response = self.client.get(reverse('finance:transport_trips_list'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'بونات النقل')
        self.assertContains(response, 'Transport by Trip')

    def test_manpower_supply_mark_as_billed_explanation(self):
        TimesheetEntry.objects.create(
            entry_number='TS-2026-TEST-99',
            employee_name='Ahmed Rashed',
            role_title='Rig Electrician',
            date=date(2026, 1, 15),
            hours_regular=Decimal('12.00'),
            hourly_rate=Decimal('50.00'),
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            is_billed=True,
            created_by=self.user,
        )
        response = self.client.get(reverse('finance:manpower_supply_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'What does "Mark as Billed" mean?')
        self.assertContains(response, 'Billed (Invoiced)')

    def test_liquid_hauling_has_no_arabic_text(self):
        """Verifies liquid hauling template has removed Arabic labels and replaced with English."""
        response = self.client.get(reverse('finance:liquid_hauling_list'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'نقل السوائل بالكيلومتر')
        self.assertNotContains(response, 'بون النقل')
        self.assertNotContains(response, 'نفط خام')
        self.assertNotContains(response, 'مياه حفر')
        self.assertNotContains(response, 'مياه شرب')
        self.assertContains(response, 'Liquid Hauling by KM')

    def test_client_invoice_exchange_rate_and_equivalent(self):
        """Verifies exchange rate and live equivalent conversion on ClientInvoice."""
        inv = ClientInvoice.objects.create(
            invoice_number='INV-2026-XRATE-01',
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            issue_date=date(2026, 1, 15),
            due_date=date(2026, 2, 15),
            currency='USD',
            exchange_rate=Decimal('50.5000'),
            subtotal=Decimal('1000.00'),
            total_amount=Decimal('1000.00'),
            status='DRAFT',
            created_by=self.user,
        )
        self.assertEqual(inv.equivalent_total, Decimal('50500.00'))
        response = self.client.get(reverse('finance:client_invoices_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'INV-2026-XRATE-01')
        self.assertContains(response, 'Dollar Exchange Rate (How much is $ now in EGP?)')

    def test_supplier_bill_exchange_rate_and_equivalent(self):
        """Verifies exchange rate and live equivalent conversion on SupplierBill."""
        bill = SupplierBill.objects.create(
            bill_number='BIL-2026-XRATE-01',
            supplier=self.supplier_vallourec,
            project=self.project_morgan,
            bill_date=date(2026, 1, 15),
            due_date=date(2026, 2, 15),
            currency='USD',
            exchange_rate=Decimal('52.0000'),
            subtotal=Decimal('500.00'),
            total_amount=Decimal('500.00'),
            status='DRAFT',
            created_by=self.user,
        )
        self.assertEqual(bill.equivalent_total, Decimal('26000.00'))
        response = self.client.get(reverse('finance:supplier_payables_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'BIL-2026-XRATE-01')
        self.assertContains(response, 'Dollar Exchange Rate (How much is $ now in EGP?)')


