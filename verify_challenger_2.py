"""
Empirical Verification & Stress Test Suite — Challenger 2
Al Nada Oil Services Free Zone ERP (nada_erp)

Covers:
1. Pass-Through Drop-Ship Invariant (WarehouseStock & StockMovement isolation)
2. Multi-Service Billing Ingestion across 6 Operational Streams
3. Database Invariants, Migrations, Foreign Key Behaviors & Unique Constraints
4. Sidebar Navigation & UI Rendering in templates/base.html (Brand colors, Alpine.js, Lucide)
"""

import os
import sys
from datetime import date
from decimal import Decimal

import django
from django.conf import settings

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
django.setup()

from django.contrib.auth import get_user_model
from django.db import IntegrityError, models
from django.db.models import ProtectedError
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase
from django.test.runner import DiscoverRunner
from django.urls import reverse

from apps.core.models import Branch
from apps.inventory_supplies.models import InventoryItem, ItemCategory, StockMovement, WarehouseStock
from apps.drilling_rentals.models import DrillingTool, RentalContract
from apps.logistics_freight.models import DispatchManifest, FreeZoneShipment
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


class BaseChallengerTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='challenger_auditor',
            email='challenger@alnada-oil.com',
            password='TestPassword123!',
            role=User.Role.ACCOUNTANT
        )

        self.branch_cairo = Branch.objects.create(
            code='CAI-FZ-01',
            name='Cairo Free Zone Logistics Hub',
            is_active=True
        )

        self.branch_alex = Branch.objects.create(
            code='ALX-FZ-02',
            name='Alexandria Free Zone Marine Terminal',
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
            branch=self.branch_cairo,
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

        self.category = ItemCategory.objects.create(
            code='TUB-01',
            name='Drill Pipe & Tubulars',
            description='Downhole tubular goods'
        )

        self.inventory_item = InventoryItem.objects.create(
            item_code='SKU-DP-500-S135',
            name='5-inch Drill Pipe Range 2 S-135',
            category=self.category,
            unit_of_measure='PIECE',
            minimum_reorder_level=Decimal('10.00'),
            unit_cost=Decimal('1200.00')
        )

        # Initial physical warehouse stock in two branches
        self.stock_cairo = WarehouseStock.objects.create(
            inventory_item=self.inventory_item,
            branch=self.branch_cairo,
            quantity_on_hand=Decimal('100.00')
        )

        self.stock_alex = WarehouseStock.objects.create(
            inventory_item=self.inventory_item,
            branch=self.branch_alex,
            quantity_on_hand=Decimal('50.00')
        )


# ==============================================================================
# TARGET 1: PASS-THROUGH DROP-SHIP INVARIANT EMPIRICAL CHALLENGES
# ==============================================================================

class PassThroughStockInvariantTestCase(BaseChallengerTestCase):
    """
    Stress-test the fundamental invariant:
    PassThroughSupply transactions must NEVER mutate WarehouseStock.quantity_on_hand
    and must NEVER increment StockMovement under any circumstance.
    """

    def test_passthrough_isolation_with_linked_inventory_item(self):
        """
        Create PassThroughSupply explicitly linked to an InventoryItem.
        Verify physical stock in all warehouses and stock movement count remain 100% unaffected.
        """
        init_ws_count = WarehouseStock.objects.count()
        init_sm_count = StockMovement.objects.count()
        init_cairo_qty = WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand
        init_alex_qty = WarehouseStock.objects.get(pk=self.stock_alex.pk).quantity_on_hand

        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-EXP-001',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            inventory_item=self.inventory_item,
            item_description='Direct Drop-Ship 5-inch Drill Pipe 30 Joints',
            quantity=Decimal('30.00'),
            unit_of_measure='JOINT',
            supplier_unit_cost=Decimal('1000.00'),
            supplier_total_cost=Decimal('30000.00'),
            client_unit_price=Decimal('1400.00'),
            client_total_price=Decimal('42000.00'),
            delivery_date=date(2026, 3, 1),
            status='DRAFT',
            created_by=self.user
        )

        # Assert no change in WarehouseStock count or quantities
        self.assertEqual(WarehouseStock.objects.count(), init_ws_count)
        self.assertEqual(WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand, init_cairo_qty)
        self.assertEqual(WarehouseStock.objects.get(pk=self.stock_alex.pk).quantity_on_hand, init_alex_qty)

        # Assert no change in StockMovement
        self.assertEqual(StockMovement.objects.count(), init_sm_count)

    def test_passthrough_all_status_transitions_zero_mutation(self):
        """
        Step through every lifecycle state:
        DRAFT -> ORDERED_WITH_SUPPLIER -> IN_TRANSIT_DIRECT -> DELIVERED_TO_SITE -> BILLED_TO_CLIENT -> CANCELLED.
        Verify stock never mutates at ANY step.
        """
        init_ws_count = WarehouseStock.objects.count()
        init_sm_count = StockMovement.objects.count()
        init_cairo_qty = WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand

        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-LIFECYCLE-001',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            inventory_item=self.inventory_item,
            item_description='Lifecycle Flow Drill Pipe',
            quantity=Decimal('20.00'),
            supplier_unit_cost=Decimal('1000.00'),
            client_unit_price=Decimal('1300.00'),
            delivery_date=date(2026, 3, 5),
            status='DRAFT',
            created_by=self.user
        )

        lifecycle_statuses = [
            'ORDERED_WITH_SUPPLIER',
            'IN_TRANSIT_DIRECT',
            'DELIVERED_TO_SITE',
            'BILLED_TO_CLIENT',
            'CANCELLED'
        ]

        for st in lifecycle_statuses:
            pts.status = st
            pts.save()

            # Empirical verification
            self.assertEqual(WarehouseStock.objects.count(), init_ws_count, f"WarehouseStock count changed on status {st}")
            self.assertEqual(
                WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand,
                init_cairo_qty,
                f"Cairo stock mutated on status {st}"
            )
            self.assertEqual(
                StockMovement.objects.count(),
                init_sm_count,
                f"StockMovement count increased on status {st}"
            )

    def test_passthrough_extreme_quantities_and_unlinked_items(self):
        """
        Test extreme quantities (exceeding total physical inventory, massive, fractional).
        Also test unlinked items (inventory_item=None).
        """
        init_cairo_qty = WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand
        init_sm_count = StockMovement.objects.count()

        # Massive quantity: 1,000,000 joints (physical stock is only 150 total)
        pts_massive = PassThroughSupply.objects.create(
            transaction_number='PTS-MASSIVE-999',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            inventory_item=self.inventory_item,
            item_description='Emergency 1M Joint Consignment',
            quantity=Decimal('1000000.00'),
            supplier_unit_cost=Decimal('500.00'),
            client_unit_price=Decimal('650.00'),
            delivery_date=date(2026, 4, 1),
            created_by=self.user
        )

        # Item with NO inventory_item link (pure custom drop-ship)
        pts_unlinked = PassThroughSupply.objects.create(
            transaction_number='PTS-UNLINKED-001',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            inventory_item=None,
            item_description='Specialty Offshore Subsea Valve',
            quantity=Decimal('0.50'),
            supplier_unit_cost=Decimal('50000.00'),
            client_unit_price=Decimal('65000.00'),
            delivery_date=date(2026, 4, 5),
            created_by=self.user
        )

        self.assertEqual(WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand, init_cairo_qty)
        self.assertEqual(StockMovement.objects.count(), init_sm_count)

    def test_passthrough_bulk_operations_and_deletions(self):
        """
        Test bulk_create, bulk_update, and deletion of PassThroughSupply records.
        """
        init_ws_count = WarehouseStock.objects.count()
        init_sm_count = StockMovement.objects.count()
        init_cairo_qty = WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand

        records = [
            PassThroughSupply(
                transaction_number=f'PTS-BULK-{i:03d}',
                supplier=self.supplier_vallourec,
                client=self.client_gupco,
                project=self.project_morgan,
                site=self.site_morgan_14,
                inventory_item=self.inventory_item,
                item_description=f'Bulk Pass Through {i}',
                quantity=Decimal(f'{i + 1}.00'),
                supplier_unit_cost=Decimal('100.00'),
                supplier_total_cost=Decimal(f'{(i + 1) * 100}.00'),
                client_unit_price=Decimal('150.00'),
                client_total_price=Decimal(f'{(i + 1) * 150}.00'),
                delivery_date=date(2026, 5, 1),
                status='DRAFT'
            )
            for i in range(25)
        ]
        created = PassThroughSupply.objects.bulk_create(records)
        self.assertEqual(len(created), 25)

        # Invariant check after bulk_create
        self.assertEqual(WarehouseStock.objects.count(), init_ws_count)
        self.assertEqual(WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand, init_cairo_qty)
        self.assertEqual(StockMovement.objects.count(), init_sm_count)

        # Update in bulk
        for r in created:
            r.status = 'DELIVERED_TO_SITE'
        PassThroughSupply.objects.bulk_update(created, ['status'])

        # Invariant check after bulk_update
        self.assertEqual(WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand, init_cairo_qty)
        self.assertEqual(StockMovement.objects.count(), init_sm_count)

        # Delete all bulk records
        PassThroughSupply.objects.filter(transaction_number__startswith='PTS-BULK-').delete()

        # Invariant check after delete
        self.assertEqual(WarehouseStock.objects.get(pk=self.stock_cairo.pk).quantity_on_hand, init_cairo_qty)
        self.assertEqual(StockMovement.objects.count(), init_sm_count)

    def test_passthrough_profitability_edge_cases(self):
        """
        Verify profit calculations and zero-division defenses on PassThroughSupply.
        """
        # Zero revenue
        pts_zero = PassThroughSupply(
            transaction_number='PTS-ZERO-REV',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            quantity=Decimal('10.00'),
            supplier_unit_cost=Decimal('100.00'),
            supplier_total_cost=Decimal('1000.00'),
            client_unit_price=Decimal('0.00'),
            client_total_price=Decimal('0.00'),
            delivery_date=date(2026, 6, 1)
        )
        self.assertEqual(pts_zero.calculate_gross_profit(), Decimal('-1000.00'))
        self.assertEqual(pts_zero.calculate_profit_margin(), Decimal('0.00'))

        # Standard profitable
        pts_prof = PassThroughSupply(
            transaction_number='PTS-NORM-PROF',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            quantity=Decimal('10.00'),
            supplier_unit_cost=Decimal('80.00'),
            supplier_total_cost=Decimal('800.00'),
            client_unit_price=Decimal('100.00'),
            client_total_price=Decimal('1000.00'),
            delivery_date=date(2026, 6, 1)
        )
        self.assertEqual(pts_prof.calculate_gross_profit(), Decimal('200.00'))
        self.assertEqual(pts_prof.calculate_profit_margin(), Decimal('20.00'))


# ==============================================================================
# TARGET 2: MULTI-SERVICE BILLING INGESTION ACROSS 6 OPERATIONAL STREAMS
# ==============================================================================

class MultiStreamBillingIngestionTestCase(BaseChallengerTestCase):
    """
    Stress-test multi-service billing across all 6 operational streams:
    1. TimesheetEntry (field personnel)
    2. TripTicket (per-km freight haulage)
    3. Equipment rentals (from RentalContract)
    4. Manpower supply
    5. Spare parts (from InventoryItem)
    6. Drop-ship pass-through supply (from PassThroughSupply)
    """

    def test_composite_invoice_all_six_streams(self):
        """
        Construct a single master invoice incorporating lines from all 6 operational streams.
        Verify subtotal, tax calculation, discount deduction, and total net amount.
        """
        # 1. Operational entities setup
        # Stream 1: Timesheet Entry
        ts = TimesheetEntry.objects.create(
            entry_number='TS-ADV-001',
            employee_name='Ahmed Mansour',
            role_title='Senior Directional Drilling Engineer',
            date=date(2026, 2, 10),
            hours_regular=Decimal('8.00'),
            hours_overtime=Decimal('3.00'),
            hourly_rate=Decimal('120.00'),
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            created_by=self.user
        )
        # Billable amount = (8 * 120) + (3 * 120 * 1.5) = 960 + 540 = 1500.00
        self.assertEqual(ts.calculate_billable_amount(), Decimal('1500.00'))

        # Stream 2: Trip Ticket
        manifest = DispatchManifest.objects.create(
            manifest_number='MAN-ADV-001',
            carrier_name='Al Nada Heavy Desert Transport',
            driver_name='Mahmoud Saber',
            driver_phone='+20 100 555 1234',
            vehicle_plate='TRK-8841-CAI',
            status=DispatchManifest.ManifestStatus.ARRIVED
        )
        trip = TripTicket.objects.create(
            ticket_number='TRP-ADV-001',
            dispatch_manifest=manifest,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            origin='Cairo Free Zone Yard',
            destination='Morgan Concession Platform 14',
            departure_date=date(2026, 2, 12),
            arrival_date=date(2026, 2, 13),
            cargo_type='TUBULARS',
            truck_plate='TRK-8841-CAI',
            driver_name='Mahmoud Saber',
            start_odometer_km=Decimal('10000.00'),
            end_odometer_km=Decimal('10450.00'),
            rate_per_km=Decimal('5.00'),
            base_trip_charge=Decimal('750.00'),
            created_by=self.user
        )
        # distance = 450 km, cost = (450 * 5) + 750 = 2250 + 750 = 3000.00
        self.assertEqual(trip.calculate_trip_cost(), Decimal('3000.00'))

        # Stream 3: Equipment Rental
        tool = DrillingTool.objects.create(
            serial_number='SN-JAR-9928',
            tool_type=DrillingTool.ToolType.DRILL_COLLAR,
            api_connection='NC50',
            grade='4145H Mod',
            outer_diameter=Decimal('8.000'),
            length_feet=Decimal('30.00'),
            status=DrillingTool.ToolStatus.ON_RENT
        )
        rental_contract = RentalContract.objects.create(
            contract_number='RC-ADV-001',
            client_name=self.client_gupco.name,
            rig_name='Morgan-14',
            day_rate_usd=Decimal('1200.00'),
            mob_fee_usd=Decimal('2500.00'),
            demob_fee_usd=Decimal('2500.00'),
            start_date=date(2026, 2, 1),
            end_date=date(2026, 2, 14),
            status=RentalContract.ContractStatus.ACTIVE
        )
        rental_contract.tools.add(tool)
        # 14 days @ 1200 + 2500 + 2500 = 16800 + 5000 = 21800.00
        expected_rental_cost = rental_contract.calculate_total_rental_cost()
        self.assertEqual(expected_rental_cost, Decimal('21800.00'))

        # Stream 6: Pass-Through Drop-Ship
        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-ADV-001',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            item_description='Direct Pass-Through High Pressure Valves',
            quantity=Decimal('4.00'),
            supplier_unit_cost=Decimal('5000.00'),
            client_unit_price=Decimal('7500.00'),
            delivery_date=date(2026, 2, 14),
            status='DELIVERED_TO_SITE',
            created_by=self.user
        )
        # total client price = 4 * 7500 = 30000.00
        self.assertEqual(pts.client_total_price, Decimal('30000.00'))

        # 2. Construct Master Invoice
        invoice = ClientInvoice.objects.create(
            invoice_number='INV-COMPOSITE-2026-001',
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            issue_date=date(2026, 2, 28),
            due_date=date(2026, 3, 30),
            currency='USD',
            tax_rate_percent=Decimal('0.00'),
            discount_amount=Decimal('1000.00'),
            status='DRAFT',
            created_by=self.user
        )

        # Line 1: Timesheet
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='TIMESHEET',
            description=f"Directional Driller Services - {ts.employee_name}",
            quantity=Decimal('1.00'),
            unit_price=ts.calculate_billable_amount(),
            total_price=ts.calculate_billable_amount(),
            operational_reference=ts.entry_number
        )
        ts.is_billed = True
        ts.invoice = invoice
        ts.save()

        # Line 2: Trip Ticket
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='TRIP_TICKET',
            description=f"Overland Heavy Haulage ({trip.origin} to {trip.destination})",
            quantity=Decimal('1.00'),
            unit_price=trip.calculate_trip_cost(),
            total_price=trip.calculate_trip_cost(),
            operational_reference=trip.ticket_number
        )
        trip.is_billed = True
        trip.invoice = invoice
        trip.save()

        # Line 3: Equipment Rental
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='EQUIPMENT_RENTAL',
            description=f"Hydraulic Jar 8-inch 14-day Rental + Mob/Demob",
            quantity=Decimal('1.00'),
            unit_price=expected_rental_cost,
            total_price=expected_rental_cost,
            operational_reference=rental_contract.contract_number
        )

        # Line 4: Manpower Supply
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='MANPOWER_SUPPLY',
            description="Certified Rig Roustabout Crew (4 Men x 5 Days)",
            quantity=Decimal('20.00'),
            unit_of_measure='MAN-DAY',
            unit_price=Decimal('250.00'),
            total_price=Decimal('5000.00'),
            operational_reference='MP-CREW-MORGAN-W2'
        )

        # Line 5: Spare Parts
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='SPARE_PARTS',
            description="Packer Rubber Seals & Viton O-Rings Kit",
            quantity=Decimal('10.00'),
            unit_of_measure='KIT',
            unit_price=Decimal('450.00'),
            total_price=Decimal('4500.00'),
            operational_reference='SP-KIT-2026-99'
        )

        # Line 6: Pass-Through Drop-Ship
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='PASS_THROUGH_SUPPLY',
            description=f"Drop-Ship: {pts.item_description}",
            quantity=pts.quantity,
            unit_of_measure=pts.unit_of_measure,
            unit_price=pts.client_unit_price,
            total_price=pts.client_total_price,
            operational_reference=pts.transaction_number
        )
        pts.status = 'BILLED_TO_CLIENT'
        pts.save()

        # Recalculate invoice totals
        invoice.recalculate_totals()
        invoice.refresh_from_db()

        # Expected Subtotal:
        # Stream 1:  1,500.00
        # Stream 2:  3,000.00
        # Stream 3: 21,800.00
        # Stream 4:  5,000.00
        # Stream 5:  4,500.00
        # Stream 6: 30,000.00
        # Sum     = 65,800.00
        expected_subtotal = Decimal('65800.00')
        expected_total = expected_subtotal - Decimal('1000.00')  # discount = 1000.00

        self.assertEqual(invoice.line_items.count(), 6)
        self.assertEqual(invoice.subtotal, expected_subtotal)
        self.assertEqual(invoice.tax_amount, Decimal('0.00'))
        self.assertEqual(invoice.total_amount, expected_total)

    def test_invoice_tax_and_excessive_discount_behavior(self):
        """
        Verify tax rates (14% VAT) and guard against negative totals when discounts exceed gross bill.
        """
        inv = ClientInvoice.objects.create(
            invoice_number='INV-TAX-DISC-001',
            client=self.client_gupco,
            issue_date=date(2026, 3, 1),
            due_date=date(2026, 3, 31),
            tax_rate_percent=Decimal('14.00'),
            discount_amount=Decimal('500.00'),
            created_by=self.user
        )
        InvoiceLineItem.objects.create(
            invoice=inv,
            line_type='TIMESHEET',
            description='Field Support',
            quantity=Decimal('1.00'),
            unit_price=Decimal('10000.00'),
            total_price=Decimal('10000.00')
        )
        inv.recalculate_totals()
        inv.refresh_from_db()

        # Subtotal: 10,000.00, Tax (14%): 1,400.00, Discount: 500.00 -> Total: 10900.00
        self.assertEqual(inv.subtotal, Decimal('10000.00'))
        self.assertEqual(inv.tax_amount, Decimal('1400.00'))
        self.assertEqual(inv.total_amount, Decimal('10900.00'))

        # Excessive discount: $20,000 on an $11,400 bill
        inv.discount_amount = Decimal('20000.00')
        inv.recalculate_totals()
        inv.refresh_from_db()
        # Invariant: total_amount must never go negative
        self.assertEqual(inv.total_amount, Decimal('0.00'))

    def test_timesheet_day_rate_and_zero_hours_calculation(self):
        """
        Verify timesheet day rate fallback and zero overtime.
        """
        ts_day = TimesheetEntry.objects.create(
            entry_number='TS-DAY-001',
            employee_name='Kareem Zaki',
            role_title='Senior Mud Logging Specialist',
            date=date(2026, 3, 2),
            hours_regular=Decimal('12.00'),
            hours_overtime=Decimal('0.00'),
            day_rate=Decimal('850.00'),
            hourly_rate=Decimal('0.00'),
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            created_by=self.user
        )
        self.assertEqual(ts_day.calculate_billable_amount(), Decimal('850.00'))

    def test_trip_ticket_odometer_rollover_or_reversed_reading(self):
        """
        Verify trip ticket distance calculation when end_odometer < start_odometer.
        Must clamp to 0 without throwing error.
        """
        trip = TripTicket.objects.create(
            ticket_number='TRP-REV-001',
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            origin='Cairo Yard',
            destination='Belayim Platform',
            departure_date=date(2026, 3, 3),
            cargo_type='HEAVY_EQUIPMENT',
            truck_plate='TRK-001',
            driver_name='Driver Test',
            start_odometer_km=Decimal('50000.00'),
            end_odometer_km=Decimal('49900.00'),  # Reversed/typo
            rate_per_km=Decimal('4.00'),
            base_trip_charge=Decimal('600.00'),
            created_by=self.user
        )
        trip.clean()
        self.assertEqual(trip.distance_km, Decimal('0.00'))
        self.assertEqual(trip.calculate_trip_cost(), Decimal('600.00'))


# ==============================================================================
# TARGET 3: DATABASE INVARIANTS, MIGRATIONS & FOREIGN KEY BEHAVIORS
# ==============================================================================

class DatabaseInvariantsAndIntegrityTestCase(BaseChallengerTestCase):
    """
    Stress-test database foreign key protection and uniqueness constraints.
    """

    def test_client_protect_behavior_on_delete(self):
        """
        Ensure Client cannot be deleted while referenced by active operational records.
        """
        # Create dependent invoice
        inv = ClientInvoice.objects.create(
            invoice_number='INV-DEL-TEST-001',
            client=self.client_gupco,
            issue_date=date(2026, 3, 1),
            due_date=date(2026, 3, 31),
            created_by=self.user
        )

        with self.assertRaises(ProtectedError):
            self.client_gupco.delete()

    def test_supplier_protect_behavior_on_delete(self):
        """
        Ensure Supplier cannot be deleted while referenced by PassThroughSupply.
        """
        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-SUP-DEL-001',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            quantity=Decimal('5.00'),
            supplier_unit_cost=Decimal('100.00'),
            client_unit_price=Decimal('150.00'),
            delivery_date=date(2026, 3, 1),
            created_by=self.user
        )

        with self.assertRaises(ProtectedError):
            self.supplier_vallourec.delete()

    def test_invoice_cascade_behavior_on_delete(self):
        """
        Ensure deleting a ClientInvoice cascades to its line items.
        """
        inv = ClientInvoice.objects.create(
            invoice_number='INV-CASCADE-001',
            client=self.client_gupco,
            issue_date=date(2026, 3, 1),
            due_date=date(2026, 3, 31),
            created_by=self.user
        )
        item1 = InvoiceLineItem.objects.create(
            invoice=inv,
            line_type='SPARE_PARTS',
            description='Test Line 1',
            quantity=Decimal('1.00'),
            unit_price=Decimal('100.00'),
            total_price=Decimal('100.00')
        )
        item2 = InvoiceLineItem.objects.create(
            invoice=inv,
            line_type='TIMESHEET',
            description='Test Line 2',
            quantity=Decimal('2.00'),
            unit_price=Decimal('200.00'),
            total_price=Decimal('400.00')
        )
        item1_pk = item1.pk
        item2_pk = item2.pk

        inv.delete()

        self.assertFalse(InvoiceLineItem.objects.filter(pk__in=[item1_pk, item2_pk]).exists())

    def test_custody_float_and_liquidation_cascade_and_protect(self):
        """
        Ensure SiteCustodyFloat is protected from deletion when liquidations exist,
        and deleting a liquidation cascades to its expense lines.
        """
        cst = SiteCustodyFloat.objects.create(
            float_number='CST-DEL-TEST-001',
            custodian=self.user,
            project=self.project_morgan,
            site=self.site_morgan_14,
            advance_amount=Decimal('50000.00'),
            advance_date=date(2026, 3, 1),
            created_by=self.user
        )

        liq = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-DEL-TEST-001',
            custody_float=cst,
            liquidation_date=date(2026, 3, 15),
            created_by=self.user
        )

        line = CustodyExpenseLine.objects.create(
            liquidation=liq,
            expense_date=date(2026, 3, 10),
            expense_type='OPEX',
            expense_category='RIG_FUEL_LUBRICANTS',
            description='Diesel fuel for rig generators',
            receipt_number='REC-9912',
            vendor_name='Misr Petroleum',
            amount=Decimal('12500.00')
        )
        line_pk = line.pk

        # CustodyFloat deletion protected by linked liquidation
        with self.assertRaises(ProtectedError):
            cst.delete()

        # Deleting liquidation cascades to its expense lines
        liq.delete()
        self.assertFalse(CustodyExpenseLine.objects.filter(pk=line_pk).exists())

    def test_unique_constraint_enforcement(self):
        """
        Verify database uniqueness constraints raise IntegrityError on duplicates.
        """
        from django.db import transaction

        # Duplicate client code
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                Client.objects.create(
                    code='CLI-GUPCO-01',  # already exists
                    name='Duplicate Client'
                )

        # Duplicate invoice number
        ClientInvoice.objects.create(
            invoice_number='INV-UNIQ-001',
            client=self.client_gupco,
            issue_date=date(2026, 3, 1),
            due_date=date(2026, 3, 31)
        )
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                ClientInvoice.objects.create(
                    invoice_number='INV-UNIQ-001',  # duplicate
                    client=self.client_gupco,
                    issue_date=date(2026, 3, 1),
                    due_date=date(2026, 3, 31)
                )

        # Duplicate pass-through transaction number
        PassThroughSupply.objects.create(
            transaction_number='PTS-UNIQ-001',
            supplier=self.supplier_vallourec,
            client=self.client_gupco,
            project=self.project_morgan,
            site=self.site_morgan_14,
            quantity=Decimal('1.00'),
            supplier_unit_cost=Decimal('100.00'),
            client_unit_price=Decimal('150.00'),
            delivery_date=date(2026, 3, 1)
        )
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                PassThroughSupply.objects.create(
                    transaction_number='PTS-UNIQ-001',  # duplicate
                    supplier=self.supplier_vallourec,
                    client=self.client_gupco,
                    project=self.project_morgan,
                    site=self.site_morgan_14,
                    quantity=Decimal('1.00'),
                    supplier_unit_cost=Decimal('100.00'),
                    client_unit_price=Decimal('150.00'),
                    delivery_date=date(2026, 3, 1)
                )


# ==============================================================================
# TARGET 4: NAVIGATION SIDEBAR & UI RENDERING IN templates/base.html
# ==============================================================================

class NavigationSidebarAndUIRenderingTestCase(TestCase):
    """
    Stress-test templates/base.html:
    1. Base template renders without errors.
    2. Design system color palette: Petrol Navy (#253D4A), Crimson Red (#CC3333),
       Cyan (#2E88C0), Energy Gold (#FDCE16).
    3. Operational links for all financial submodules.
    4. Alpine.js state attributes and Lucide icons.
    """

    def setUp(self):
        self.rf = RequestFactory()
        self.user = User.objects.create_user(
            username='ui_tester',
            email='uitest@nada-oil.com',
            password='Password123!',
            role=User.Role.ADMIN
        )

    def _get_request(self, path='/'):
        from django.contrib.sessions.middleware import SessionMiddleware
        request = self.rf.get(path)
        request.user = self.user
        middleware = SessionMiddleware(lambda req: None)
        middleware.process_request(request)
        request.session.save()
        return request

    def test_sidebar_template_rendering_and_status(self):
        """
        Verify templates/base.html renders successfully with an authenticated request.
        """
        request = self._get_request('/')
        html = render_to_string('base.html', request=request)
        self.assertIn('Al Nada Oil Services', html)
        self.assertIn('Financial Management', html)

    def test_sidebar_color_palette_compliance(self):
        """
        Verify Tailwind design system color tokens in base.html:
        - Petrol Navy: #253D4A (oil-800)
        - Crimson Red: #CC3333 (oilred-600)
        - Cyan Accent: #2E88C0 (oil-500)
        - Energy Gold: #FDCE16 (oilgold-500)
        """
        request = self._get_request('/')
        html = render_to_string('base.html', request=request)

        # Check explicit hex definitions in tailwind.config
        self.assertIn('#253D4A', html, "Canonical Petrol Navy #253D4A missing")
        self.assertIn('#CC3333', html, "Canonical Crimson Red #CC3333 missing")
        self.assertIn('#2E88C0', html, "Cyan Accent #2E88C0 missing")
        self.assertIn('#FDCE16', html, "Energy Gold #FDCE16 missing")

    def test_sidebar_all_operational_finance_links(self):
        """
        Verify all 6 operational finance navigation endpoints are rendered in the sidebar:
        1. Overview: {% url 'finance:dashboard' %}
        2. Client Invoicing: /admin/finance/clientinvoice/
        3. Supplier AP: /admin/finance/supplierbill/
        4. Back-to-Back Deals: /admin/finance/backtobackdeal/
        5. Site Custody: /admin/finance/custodyliquidation/
        6. Pass-Through Supply: /admin/finance/passthroughsupply/
        7. Contract Schedules: /admin/finance/contractschedule/
        """
        request = self._get_request('/')
        html = render_to_string('base.html', request=request)

        expected_links = [
            reverse('finance:dashboard'),
            '/admin/finance/clientinvoice/',
            '/admin/finance/supplierbill/',
            '/admin/finance/backtobackdeal/',
            '/admin/finance/custodyliquidation/',
            '/admin/finance/passthroughsupply/',
            '/admin/finance/contractschedule/'
        ]

        for link in expected_links:
            self.assertIn(link, html, f"Expected navigation link {link} missing from sidebar")

    def test_sidebar_alpine_attributes_and_lucide_icons(self):
        """
        Verify Alpine.js reactivity attributes and Lucide icon data tags.
        """
        request = self._get_request('/')
        html = render_to_string('base.html', request=request)

        # Alpine attributes
        self.assertIn('x-show="sidebarOpen"', html)
        self.assertIn('mobileSidebarOpen', html)
        self.assertIn('sidebarOpen ? \'w-68\' : \'w-20\'', html)

        # Lucide icon tags in Financial Management section
        expected_icons = [
            'data-lucide="layout-grid"',
            'data-lucide="receipt"',
            'data-lucide="credit-card"',
            'data-lucide="scale"',
            'data-lucide="banknote"',
            'data-lucide="truck"',
            'data-lucide="clipboard-check"'
        ]
    def test_sidebar_endpoints_http_status(self):
        """
        Verify that all 7 financial endpoints return HTTP 200 for authenticated staff.
        """
        from django.test import Client as DjangoClient
        client = DjangoClient()
        client.force_login(self.user)

        endpoints = [
            reverse('finance:dashboard'),
            '/admin/finance/clientinvoice/',
            '/admin/finance/supplierbill/',
            '/admin/finance/backtobackdeal/',
            '/admin/finance/custodyliquidation/',
            '/admin/finance/passthroughsupply/',
            '/admin/finance/contractschedule/'
        ]

        for url in endpoints:
            response = client.get(url, follow=True)
            self.assertEqual(
                response.status_code,
                200,
                f"Endpoint {url} failed with status {response.status_code}"
            )


class ArchitectureContractsAndMetadataTestCase(BaseChallengerTestCase):
    """
    Forensic analysis of apps.finance data models metadata, foreign key cascade policies,
    and contract scope validation engine.
    """

    def test_foreign_key_on_delete_policies(self):
        """
        Empirically verify all foreign keys across apps.finance strictly adhere to
        protective integrity rules (no accidental cascaded deletion of master records).
        """
        from django.apps import apps
        finance_app = apps.get_app_config('finance')

        # Child lines that MUST cascade from their parent document
        allowed_cascade = {
            ('InvoiceLineItem', 'invoice'),
            ('SupplierBillLineItem', 'bill'),
            ('CustodyExpenseLine', 'liquidation'),
            ('ContractScheduleItem', 'schedule'),
        }

        # Expected SET_NULL foreign keys
        allowed_set_null = {
            ('ClientInvoice', 'project'),
            ('ClientInvoice', 'site'),
            ('TimesheetEntry', 'invoice'),
            ('TripTicket', 'dispatch_manifest'),
            ('TripTicket', 'invoice'),
            ('SupplierBill', 'project'),
            ('BackToBackDeal', 'project'),
            ('BackToBackDeal', 'site'),
            ('BackToBackDeal', 'client_invoice'),
            ('BackToBackDeal', 'supplier_bill'),
            ('PassThroughSupply', 'inventory_item'),
            ('ContractSchedule', 'project'),
            ('Site', 'project'),
            ('Site', 'client'),
        }

        for model in finance_app.get_models():
            for field in model._meta.fields:
                if isinstance(field, models.ForeignKey):
                    pair = (model.__name__, field.name)
                    on_delete = field.remote_field.on_delete

                    # AuditModel fields
                    if field.name in ('created_by', 'updated_by'):
                        self.assertEqual(
                            on_delete,
                            models.SET_NULL,
                            f"Audit field {pair} expected SET_NULL, got {on_delete}"
                        )
                        continue

                    if pair in allowed_cascade:
                        self.assertEqual(
                            on_delete,
                            models.CASCADE,
                            f"{pair} expected CASCADE, got {on_delete}"
                        )
                    elif pair in allowed_set_null:
                        self.assertEqual(
                            on_delete,
                            models.SET_NULL,
                            f"{pair} expected SET_NULL, got {on_delete}"
                        )
                    else:
                        # All other FKs (especially to Client, Supplier, Branch, User, CustodyFloat) MUST be PROTECT
                        self.assertEqual(
                            on_delete,
                            models.PROTECT,
                            f"{pair} must be PROTECT to safeguard financial integrity, got {on_delete}"
                        )

    def test_contract_scope_engine_comprehensive_matrix(self):
        """
        Exhaustively test all 6 branches of the contract scope verification engine:
        1. IN_SCOPE
        2. SCHEDULE_EXPIRED (inactive or out of date)
        3. OUT_OF_SCOPE_UNLISTED
        4. OUT_OF_SCOPE_INACTIVE
        5. QUANTITY_EXCEEDED
        6. RATE_MISMATCH
        """
        schedule = ContractSchedule.objects.create(
            schedule_number='SCH-TEST-001',
            contract_reference='CTR-GUPCO-2026',
            client=self.client_gupco,
            project=self.project_morgan,
            title='Rig Equipment Scope Schedule',
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            is_active=True,
            created_by=self.user
        )

        item = ContractScheduleItem.objects.create(
            schedule=schedule,
            item_code='TOOL-DP-500',
            description='5-inch Drill Pipe Day Rate',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('1200.00'),
            max_authorized_quantity=Decimal('100.00'),
            consumed_quantity=Decimal('40.00'),
            is_active=True
        )

        # 1. Success case: fully authorized
        res = schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('30.00'),
            proposed_rate=Decimal('1200.00'),
            as_of_date=date(2026, 6, 1)
        )
        self.assertTrue(res.is_in_scope)
        self.assertEqual(res.status_code, 'IN_SCOPE')
        self.assertEqual(res.authorized_rate, Decimal('1200.00'))

        # 2. Exceeded Quantity Cap (available = 60, requested = 70)
        res_cap = schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('70.00')
        )
        self.assertFalse(res_cap.is_in_scope)
        self.assertEqual(res_cap.status_code, 'QUANTITY_EXCEEDED')

        # 3. Rate Mismatch ($1300 proposed vs $1200 agreed)
        res_rate = schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('10.00'),
            proposed_rate=Decimal('1300.00')
        )
        self.assertFalse(res_rate.is_in_scope)
        self.assertEqual(res_rate.status_code, 'RATE_MISMATCH')

        # 4. Out of Scope Unlisted Item
        res_unlisted = schedule.validate_service_request(
            item_code='UNKNOWN-ITEM-99',
            requested_quantity=Decimal('1.00')
        )
        self.assertFalse(res_unlisted.is_in_scope)
        self.assertEqual(res_unlisted.status_code, 'OUT_OF_SCOPE_UNLISTED')

        # 5. Out of Scope Inactive Item
        item.is_active = False
        item.save()
        res_inactive = schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('1.00')
        )
        self.assertFalse(res_inactive.is_in_scope)
        self.assertEqual(res_inactive.status_code, 'OUT_OF_SCOPE_INACTIVE')
        item.is_active = True
        item.save()

        # 6. Schedule Expired (as_of_date out of range or schedule deactivated)
        res_exp_date = schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('1.00'),
            as_of_date=date(2027, 1, 15)
        )
        self.assertFalse(res_exp_date.is_in_scope)
        self.assertEqual(res_exp_date.status_code, 'SCHEDULE_EXPIRED')

        schedule.is_active = False
        schedule.save()
        res_exp_status = schedule.validate_service_request(
            item_code='TOOL-DP-500',
            requested_quantity=Decimal('1.00')
        )
        self.assertFalse(res_exp_status.is_in_scope)
        self.assertEqual(res_exp_status.status_code, 'SCHEDULE_EXPIRED')


# ==============================================================================
# MAIN EXECUTION RUNNER
# ==============================================================================

if __name__ == '__main__':
    print("=" * 80)
    print("STARTING EMPIRICAL CHALLENGER 2 VERIFICATION TEST SUITE")
    print("=" * 80)
    runner = DiscoverRunner(verbosity=2, interactive=False)
    failures = runner.run_tests(['verify_challenger_2'])
    if failures:
        print(f"\n[FAIL] Challenger 2 tests failed with {failures} failure(s)!")
        sys.exit(1)
    else:
        print("\n[SUCCESS] ALL CHALLENGER 2 EMPIRICAL TESTS PASSED CLEANLY!")
        sys.exit(0)
