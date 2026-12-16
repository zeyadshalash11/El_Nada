"""
Adversarial Stress Test Harness — Challenger 1
Focus: Financial Calculations, Edge Cases & Scope Validation Engine
Platform: Python 3.14 / Django 5.2 / nada_erp
"""

import os
import sys
from datetime import date, timedelta
from decimal import Decimal

# Configure Django Environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')
import django
django.setup()

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TestCase
from django.test.runner import DiscoverRunner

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
    ScopeValidationResult,
)

User = get_user_model()


class AdversarialFinanceCalculationsTestCase(TestCase):
    """
    Exhaustive empirical challenge tests targeting financial calculations,
    mathematical segregation, and the contract scope validation engine.
    """

    def setUp(self):
        self.user = User.objects.create_user(
            username='challenger_auditor',
            email='challenger@nada-erp.com',
            password='TestPassword123!',
            role=User.Role.ACCOUNTANT
        )
        self.branch = Branch.objects.create(
            code='CAI-ADV-01',
            name='Cairo Free Zone Stress Test Facility',
            is_active=True
        )
        self.client = Client.objects.create(
            code='CLI-BP-01',
            name='BP Egypt Concessions',
            default_currency='USD',
            payment_terms_days=30,
            is_active=True,
            created_by=self.user
        )
        self.project = Project.objects.create(
            code='PRJ-BP-ATOL-2026',
            name='Atoll Deepwater Gas Project',
            client=self.client,
            branch=self.branch,
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            budget_usd=Decimal('10000000.00'),
            status='ACTIVE',
            created_by=self.user
        )
        self.site = Site.objects.create(
            code='STE-ATOL-01',
            name='Atoll Wellhead Platform 1',
            project=self.project,
            client=self.client,
            region='MEDITERRANEAN',
            is_offshore=True,
            created_by=self.user
        )
        self.supplier = Supplier.objects.create(
            code='SUP-SCHLUM-01',
            name='SLB Integrated Downhole Services',
            supplier_type='SERVICE_CONTRACTOR',
            payment_terms_days=45,
            is_active=True,
            created_by=self.user
        )

    # ==========================================================================
    # 1. Back-to-Back Deals & Profitability Stress Tests
    # ==========================================================================

    def test_b2b_standard_profitable_calculation(self):
        """Stress Test B2B: Normal profitable deal with 20% margin."""
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-ADV-001',
            title='Downhole Motor Rental Sublease',
            client=self.client,
            supplier=self.supplier,
            project=self.project,
            site=self.site,
            deal_type='EQUIPMENT_SUBLEASE',
            client_revenue=Decimal('100000.00'),
            supplier_cost=Decimal('80000.00'),
            currency='USD',
            created_by=self.user
        )
        self.assertEqual(deal.calculate_gross_profit(), Decimal('20000.00'))
        self.assertEqual(deal.calculate_profit_margin(), Decimal('20.00'))
        self.assertTrue(deal.is_profitable)
        self.assertFalse(deal.is_loss_making)

    def test_b2b_breakeven_deal(self):
        """Stress Test B2B: Exact breakeven (revenue == cost). Margin must be 0.00%."""
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-ADV-002',
            title='Cost-Recovery Equipment Transit',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('45500.25'),
            supplier_cost=Decimal('45500.25'),
            currency='USD',
            created_by=self.user
        )
        self.assertEqual(deal.calculate_gross_profit(), Decimal('0.00'))
        self.assertEqual(deal.calculate_profit_margin(), Decimal('0.00'))
        self.assertFalse(deal.is_profitable)
        self.assertFalse(deal.is_loss_making)

    def test_b2b_loss_making_deal(self):
        """Stress Test B2B: Loss-making deal with negative gross profit and margin."""
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-ADV-003',
            title='Unforeseen Deepwater Standby Loss',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('50000.00'),
            supplier_cost=Decimal('75000.00'),
            currency='USD',
            created_by=self.user
        )
        # Gross profit: 50,000 - 75,000 = -25,000.00
        # Margin: (-25,000 / 50,000) * 100 = -50.00%
        self.assertEqual(deal.calculate_gross_profit(), Decimal('-25000.00'))
        self.assertEqual(deal.calculate_profit_margin(), Decimal('-50.00'))
        self.assertFalse(deal.is_profitable)
        self.assertTrue(deal.is_loss_making)

    def test_b2b_zero_division_guard_zero_revenue_zero_cost(self):
        """Stress Test B2B: Revenue $0.00, Cost $0.00. Division by zero must not raise exception."""
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-ADV-004',
            title='Zero Value Deal Initialization',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('0.00'),
            supplier_cost=Decimal('0.00'),
            created_by=self.user
        )
        self.assertEqual(deal.calculate_gross_profit(), Decimal('0.00'))
        self.assertEqual(deal.calculate_profit_margin(), Decimal('0.00'))
        self.assertFalse(deal.is_profitable)
        self.assertFalse(deal.is_loss_making)

    def test_b2b_zero_division_guard_zero_revenue_positive_cost(self):
        """Stress Test B2B: Zero revenue but incurred cost. Profit is negative; margin returns 0.00%."""
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-ADV-005',
            title='Committed Subcontract Cost Prior to Client Invoicing',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('0.00'),
            supplier_cost=Decimal('35000.00'),
            created_by=self.user
        )
        self.assertEqual(deal.calculate_gross_profit(), Decimal('-35000.00'))
        self.assertEqual(deal.calculate_profit_margin(), Decimal('0.00'))
        self.assertFalse(deal.is_profitable)
        self.assertTrue(deal.is_loss_making)

    def test_b2b_subcent_precision_and_rounding(self):
        """Stress Test B2B: Sub-cent fractional amounts quantize cleanly to 2 decimal places."""
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-ADV-006',
            title='Fractional Penny Exchange Rate Impact',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('100.00'),
            supplier_cost=Decimal('66.666'),  # Unrounded input
            created_by=self.user
        )
        # 100.00 - 66.666 = 33.334 -> 33.33
        # Margin: (33.334 / 100.00) * 100 = 33.334 -> 33.33%
        self.assertEqual(deal.calculate_gross_profit(), Decimal('33.33'))
        self.assertEqual(deal.calculate_profit_margin(), Decimal('33.33'))

    def test_b2b_extreme_large_magnitude_values(self):
        """Stress Test B2B: Multi-billion dollar transaction within 14-digit field limits."""
        deal = BackToBackDeal.objects.create(
            deal_number='B2B-ADV-007',
            title='Mega Offshore Concession Equipment Consortium',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('9999999999.99'),
            supplier_cost=Decimal('8500000000.00'),
            created_by=self.user
        )
        expected_profit = Decimal('9999999999.99') - Decimal('8500000000.00')
        self.assertEqual(deal.calculate_gross_profit(), expected_profit)
        # Margin: (1499999999.99 / 9999999999.99) * 100 = 15.000000000015% -> 15.00%
        self.assertEqual(deal.calculate_profit_margin(), Decimal('15.00'))

    def test_b2b_model_validation_negative_revenue_cost_rejected(self):
        """Stress Test B2B: clean() validation rejects negative client_revenue or supplier_cost."""
        deal_bad_rev = BackToBackDeal(
            deal_number='B2B-BAD-01',
            title='Negative Revenue',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('-1000.00'),
            supplier_cost=Decimal('500.00')
        )
        with self.assertRaises(ValidationError) as ctx:
            deal_bad_rev.clean()
        self.assertIn('client_revenue', ctx.exception.message_dict)

        deal_bad_cost = BackToBackDeal(
            deal_number='B2B-BAD-02',
            title='Negative Cost',
            client=self.client,
            supplier=self.supplier,
            client_revenue=Decimal('1000.00'),
            supplier_cost=Decimal('-500.00')
        )
        with self.assertRaises(ValidationError) as ctx:
            deal_bad_cost.clean()
        self.assertIn('supplier_cost', ctx.exception.message_dict)

    # ==========================================================================
    # 2. Site Custody Liquidation Stress Tests
    # ==========================================================================

    def test_custody_strict_opex_gna_segregation(self):
        """Stress Test Custody: Strict segregation between OpEx and G&A categories."""
        cfloat = SiteCustodyFloat.objects.create(
            float_number='CST-ADV-001',
            custodian=self.user,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('100000.00'),
            advance_date=date(2026, 5, 1),
            currency='EGP',
            created_by=self.user
        )
        liq = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-001',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 20),
            status='AUDITED',
            created_by=self.user
        )

        opex_lines = [
            ('RIG_FUEL_LUBRICANTS', Decimal('15420.50'), 'Diesel for primary rig power'),
            ('EQUIPMENT_REPAIR', Decimal('8950.00'), 'Kelly bushing replacement roller pins'),
            ('LOCAL_TRANSPORT_TOLLS', Decimal('1200.00'), 'Western desert highway checkpoint permits'),
            ('CREW_MEALS_CATERING', Decimal('14300.25'), '14-day catering pack for 22 rig crew'),
            ('SITE_PPE_SAFETY', Decimal('4650.00'), 'H2S escape hoods and hardhat replacements'),
            ('WELLSITE_CONSUMABLES', Decimal('2880.00'), 'Thread compound, rag rolls, pipe dope'),
        ]
        total_opex_expected = sum(amt for _, amt, _ in opex_lines)

        for cat, amt, desc in opex_lines:
            CustodyExpenseLine.objects.create(
                liquidation=liq,
                expense_date=date(2026, 5, 10),
                expense_type='OPEX',
                expense_category=cat,
                description=desc,
                receipt_number=f"REC-{cat[:6]}",
                vendor_name='Local Oilfield Vendor',
                amount=amt
            )

        gna_lines = [
            ('OFFICE_SUPPLIES', Decimal('1850.00'), 'Field trailer printer cartridges and reams'),
            ('COMMUNICATIONS', Decimal('3500.00'), 'VSAT data monthly booster token'),
            ('SUPERVISOR_TRAVEL', Decimal('6200.00'), 'Company man airport transfer and resthouse stay'),
            ('GOVERNMENT_PERMITS', Decimal('2100.00'), 'Suez maritime pass administrative fee'),
            ('MISC_ADMIN', Decimal('950.00'), 'Wellsite office bottled water supply'),
        ]
        total_gna_expected = sum(amt for _, amt, _ in gna_lines)

        for cat, amt, desc in gna_lines:
            CustodyExpenseLine.objects.create(
                liquidation=liq,
                expense_date=date(2026, 5, 12),
                expense_type='G_AND_A',
                expense_category=cat,
                description=desc,
                receipt_number=f"REC-{cat[:6]}",
                vendor_name='Administrative Vendor',
                amount=amt
            )

        # Assert segregation
        total_opex = liq.calculate_total_opex()
        total_gna = liq.calculate_total_g_and_a()
        total_exp = liq.calculate_total_expenses()

        self.assertEqual(total_opex, total_opex_expected)
        self.assertEqual(total_gna, total_gna_expected)
        self.assertEqual(total_exp, total_opex_expected + total_gna_expected)

        # Total expected: 47400.75 (OpEx) + 14600.00 (G&A) = 62000.75
        self.assertEqual(total_exp, Decimal('62000.75'))

        # Settlement surplus: 100000.00 - 62000.75 = 37999.25
        settlement = liq.calculate_settlement_balance()
        self.assertEqual(settlement, Decimal('37999.25'))
        self.assertGreater(settlement, Decimal('0.00'))  # Surplus returned to treasury

    def test_custody_empty_liquidation_zero_expenses(self):
        """Stress Test Custody: Liquidation with 0 expense lines."""
        cfloat = SiteCustodyFloat.objects.create(
            float_number='CST-ADV-002',
            custodian=self.user,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('25000.00'),
            advance_date=date(2026, 5, 1),
            currency='EGP',
            created_by=self.user
        )
        liq = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-002',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 5),
            created_by=self.user
        )
        self.assertEqual(liq.calculate_total_opex(), Decimal('0.00'))
        self.assertEqual(liq.calculate_total_g_and_a(), Decimal('0.00'))
        self.assertEqual(liq.calculate_total_expenses(), Decimal('0.00'))
        self.assertEqual(liq.calculate_settlement_balance(), Decimal('25000.00'))

    def test_custody_exact_match_zero_settlement_balance(self):
        """Stress Test Custody: Advance exactly matches expense sum (zero settlement balance)."""
        cfloat = SiteCustodyFloat.objects.create(
            float_number='CST-ADV-003',
            custodian=self.user,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('15750.50'),
            advance_date=date(2026, 5, 1),
            created_by=self.user
        )
        liq = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-003',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 10),
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq,
            expense_date=date(2026, 5, 2),
            expense_type='OPEX',
            expense_category='RIG_FUEL_LUBRICANTS',
            description='Exact diesel purchase',
            receipt_number='REC-EXACT-01',
            vendor_name='Vendor',
            amount=Decimal('15750.50')
        )
        self.assertEqual(liq.calculate_total_expenses(), Decimal('15750.50'))
        self.assertEqual(liq.calculate_settlement_balance(), Decimal('0.00'))

    def test_custody_deficit_reimbursement_owed_to_custodian(self):
        """Stress Test Custody: Overspend where company owes custodian reimbursement (negative balance)."""
        cfloat = SiteCustodyFloat.objects.create(
            float_number='CST-ADV-004',
            custodian=self.user,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('20000.00'),
            advance_date=date(2026, 5, 1),
            created_by=self.user
        )
        liq = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-004',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 15),
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq,
            expense_date=date(2026, 5, 5),
            expense_type='OPEX',
            expense_category='EQUIPMENT_REPAIR',
            description='Offshore BOP actuator seal replacement',
            receipt_number='REC-DEF-01',
            vendor_name='Offshore Hydraulics',
            amount=Decimal('32500.75')
        )
        # Advance 20000.00 - Expenses 32500.75 = Deficit -12500.75
        self.assertEqual(liq.calculate_settlement_balance(), Decimal('-12500.75'))
        self.assertEqual(cfloat.remaining_balance(), Decimal('-12500.75'))

    def test_custody_multiple_liquidations_and_rejection_exclusion(self):
        """Stress Test Custody: Multiple liquidations; verify rejected liquidations are excluded from total_liquidated."""
        cfloat = SiteCustodyFloat.objects.create(
            float_number='CST-ADV-005',
            custodian=self.user,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('80000.00'),
            advance_date=date(2026, 5, 1),
            created_by=self.user
        )

        # Liquidation 1: Approved 30,000
        liq1 = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-005-1',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 10),
            status='APPROVED',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq1,
            expense_date=date(2026, 5, 5),
            expense_type='OPEX',
            expense_category='RIG_FUEL_LUBRICANTS',
            description='Batch 1 Fuel',
            receipt_number='R1',
            vendor_name='Vendor',
            amount=Decimal('30000.00')
        )

        # Liquidation 2: Audited 25,000
        liq2 = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-005-2',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 15),
            status='AUDITED',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq2,
            expense_date=date(2026, 5, 12),
            expense_type='OPEX',
            expense_category='CREW_MEALS_CATERING',
            description='Batch 2 Catering',
            receipt_number='R2',
            vendor_name='Vendor',
            amount=Decimal('25000.00')
        )

        # Liquidation 3: Rejected 15,000 (disputed receipts)
        liq3 = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-005-3',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 20),
            status='REJECTED',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq3,
            expense_date=date(2026, 5, 18),
            expense_type='G_AND_A',
            expense_category='SUPERVISOR_TRAVEL',
            description='Unapproved luxury car rental',
            receipt_number='R3-DISPUTED',
            vendor_name='Vendor',
            amount=Decimal('15000.00')
        )

        # total_liquidated must sum liq1 (30k) + liq2 (25k) = 55,000, EXCLUDING rejected liq3 (15k)
        self.assertEqual(cfloat.total_liquidated(), Decimal('55000.00'))
        # remaining_balance: 80,000 - 55,000 = 25,000.00
        self.assertEqual(cfloat.remaining_balance(), Decimal('25000.00'))

    def test_custody_100_lines_precision_stress(self):
        """Stress Test Custody: 100 fractional expense lines ensuring no float accumulation drift."""
        cfloat = SiteCustodyFloat.objects.create(
            float_number='CST-ADV-006',
            custodian=self.user,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('500000.00'),
            advance_date=date(2026, 5, 1),
            created_by=self.user
        )
        liq = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-ADV-006',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 31),
            created_by=self.user
        )

        expected_total = Decimal('0.00')
        lines_to_create = []
        for i in range(100):
            # Amount with odd cents: e.g. 123.47 EGP
            amt = Decimal(f"{100 + i}.{i % 100:02d}")
            expected_total += amt
            exp_type = 'OPEX' if i % 2 == 0 else 'G_AND_A'
            lines_to_create.append(
                CustodyExpenseLine(
                    liquidation=liq,
                    expense_date=date(2026, 5, 1 + (i % 28)),
                    expense_type=exp_type,
                    expense_category='RIG_FUEL_LUBRICANTS' if exp_type == 'OPEX' else 'OFFICE_SUPPLIES',
                    description=f"Stress line item {i}",
                    receipt_number=f"STRESS-{i:03d}",
                    vendor_name='Vendor',
                    amount=amt
                )
            )
        CustodyExpenseLine.objects.bulk_create(lines_to_create)

        self.assertEqual(liq.calculate_total_expenses(), expected_total)
        expected_balance = Decimal('500000.00') - expected_total
        self.assertEqual(liq.calculate_settlement_balance(), expected_balance)

    # ==========================================================================
    # 3. Contract Line-Item Scope Verification Engine Stress Tests
    # ==========================================================================

    def test_scope_engine_all_validations_and_boundaries(self):
        """Stress Test Scope: Exhaustive matrix of scope validation states and edge cases."""
        schedule = ContractSchedule.objects.create(
            schedule_number='SCH-ADV-2026-001',
            contract_reference='CTR-BP-ATOL-DRILL',
            client=self.client,
            project=self.project,
            title='Downhole Tubulars, Logging & Freight Schedule',
            start_date=date(2026, 3, 1),
            end_date=date(2026, 9, 30),
            ceiling_budget_usd=Decimal('2000000.00'),
            is_active=True,
            created_by=self.user
        )

        item_active = ContractScheduleItem.objects.create(
            schedule=schedule,
            item_code='SRV-PER-KM-WESTERN',
            description='Overland Heavy Haulage Western Concession',
            service_category='PER_KM_TRANSPORT',
            agreed_unit_rate=Decimal('5.50'),
            max_authorized_quantity=Decimal('1000.00'),
            consumed_quantity=Decimal('250.00'),
            unit_of_measure='KM',
            is_active=True
        )

        item_inactive = ContractScheduleItem.objects.create(
            schedule=schedule,
            item_code='TOOL-STBY-001',
            description='Standby Jar Testing Sub',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('350.00'),
            max_authorized_quantity=Decimal('50.00'),
            consumed_quantity=Decimal('0.00'),
            unit_of_measure='DAY',
            is_active=False
        )

        # 3.1. Standard In-Scope Match
        res = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('500.00'),
            proposed_rate=Decimal('5.50'),
            as_of_date=date(2026, 6, 15)
        )
        self.assertTrue(res.is_in_scope)
        self.assertEqual(res.status_code, 'IN_SCOPE')
        self.assertEqual(res.authorized_rate, Decimal('5.50'))
        self.assertEqual(res.available_quantity, Decimal('750.00'))  # 1000 - 250

        # 3.2. Boundary Date: Exact start_date (inclusive)
        res_start = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            as_of_date=date(2026, 3, 1)
        )
        self.assertTrue(res_start.is_in_scope)
        self.assertEqual(res_start.status_code, 'IN_SCOPE')

        # 3.3. Boundary Date: Exact end_date (inclusive)
        res_end = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            as_of_date=date(2026, 9, 30)
        )
        self.assertTrue(res_end.is_in_scope)
        self.assertEqual(res_end.status_code, 'IN_SCOPE')

        # 3.4. Boundary Date: 1 day prior to start_date -> SCHEDULE_EXPIRED
        res_early = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            as_of_date=date(2026, 2, 28)
        )
        self.assertFalse(res_early.is_in_scope)
        self.assertEqual(res_early.status_code, 'SCHEDULE_EXPIRED')

        # 3.5. Boundary Date: 1 day after end_date -> SCHEDULE_EXPIRED
        res_late = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            as_of_date=date(2026, 10, 1)
        )
        self.assertFalse(res_late.is_in_scope)
        self.assertEqual(res_late.status_code, 'SCHEDULE_EXPIRED')

        # 3.6. Schedule Deactivated -> SCHEDULE_EXPIRED
        schedule.is_active = False
        schedule.save()
        res_deact = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            as_of_date=date(2026, 6, 15)
        )
        self.assertFalse(res_deact.is_in_scope)
        self.assertEqual(res_deact.status_code, 'SCHEDULE_EXPIRED')
        schedule.is_active = True
        schedule.save()

        # 3.7. Unlisted Item Code -> OUT_OF_SCOPE_UNLISTED
        res_unlisted = schedule.validate_service_request(
            item_code='NON_EXISTENT_SKU_999',
            requested_quantity=Decimal('10.00')
        )
        self.assertFalse(res_unlisted.is_in_scope)
        self.assertEqual(res_unlisted.status_code, 'OUT_OF_SCOPE_UNLISTED')

        # 3.8. Inactive Item Line -> OUT_OF_SCOPE_INACTIVE
        res_inact = schedule.validate_service_request(
            item_code='TOOL-STBY-001',
            requested_quantity=Decimal('5.00')
        )
        self.assertFalse(res_inact.is_in_scope)
        self.assertEqual(res_inact.status_code, 'OUT_OF_SCOPE_INACTIVE')
        self.assertEqual(res_inact.authorized_rate, Decimal('350.00'))

        # 3.9. Exact Remaining Quantity (250 consumed + 750 requested = 1000 max) -> IN_SCOPE
        res_exact_qty = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('750.00')
        )
        self.assertTrue(res_exact_qty.is_in_scope)
        self.assertEqual(res_exact_qty.status_code, 'IN_SCOPE')

        # 3.10. Quantity Exceeded by 0.01 (250 consumed + 750.01 requested = 1000.01 > 1000) -> QUANTITY_EXCEEDED
        res_penny_over = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('750.01')
        )
        self.assertFalse(res_penny_over.is_in_scope)
        self.assertEqual(res_penny_over.status_code, 'QUANTITY_EXCEEDED')
        self.assertEqual(res_penny_over.available_quantity, Decimal('750.00'))

        # 3.11. Fully Exhausted Item
        item_active.consumed_quantity = Decimal('1000.00')
        item_active.save()
        self.assertTrue(item_active.is_exhausted)
        self.assertEqual(item_active.remaining_quantity, Decimal('0.00'))

        res_exhausted = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('1.00')
        )
        self.assertFalse(res_exhausted.is_in_scope)
        self.assertEqual(res_exhausted.status_code, 'QUANTITY_EXCEEDED')
        self.assertEqual(res_exhausted.available_quantity, Decimal('0.00'))
        item_active.consumed_quantity = Decimal('250.00')
        item_active.save()

        # 3.12. Rate Mismatch: Higher Proposed Rate (6.00 vs 5.50) -> RATE_MISMATCH
        res_rate_high = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            proposed_rate=Decimal('6.00')
        )
        self.assertFalse(res_rate_high.is_in_scope)
        self.assertEqual(res_rate_high.status_code, 'RATE_MISMATCH')
        self.assertEqual(res_rate_high.authorized_rate, Decimal('5.50'))

        # 3.13. Rate Mismatch: Lower Proposed Rate (5.00 vs 5.50) -> RATE_MISMATCH
        res_rate_low = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            proposed_rate=Decimal('5.00')
        )
        self.assertFalse(res_rate_low.is_in_scope)
        self.assertEqual(res_rate_low.status_code, 'RATE_MISMATCH')

        # 3.14. Proposed Rate formatting resilience (float / int / string matches)
        res_rate_float = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            proposed_rate=5.5  # float
        )
        self.assertTrue(res_rate_float.is_in_scope)

        res_rate_str = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            proposed_rate='5.500'  # string with trailing zero
        )
        self.assertTrue(res_rate_str.is_in_scope)

        # 3.15. Proposed Rate is None -> Rate check is bypassed, IN_SCOPE
        res_rate_none = schedule.validate_service_request(
            item_code='SRV-PER-KM-WESTERN',
            requested_quantity=Decimal('10.00'),
            proposed_rate=None
        )
        self.assertTrue(res_rate_none.is_in_scope)

    def test_scope_engine_check_precedence_hierarchy(self):
        """Stress Test Scope: Verify exact failure precedence when multiple invalid parameters coexist."""
        schedule = ContractSchedule.objects.create(
            schedule_number='SCH-ADV-PRECEDENCE',
            contract_reference='CTR-PREC',
            client=self.client,
            project=self.project,
            title='Precedence Test Schedule',
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31),
            is_active=True,
            created_by=self.user
        )

        item = ContractScheduleItem.objects.create(
            schedule=schedule,
            item_code='ITEM-PREC-01',
            description='Precedence Test Item',
            service_category='SPARE_PARTS',
            agreed_unit_rate=Decimal('100.00'),
            max_authorized_quantity=Decimal('10.00'),
            consumed_quantity=Decimal('5.00'),
            is_active=False  # INACTIVE!
        )

        # Multi-failure 1: Expired Date + Inactive Item + Quantity Exceeded + Rate Mismatch
        # Precedence Step 1 is Date/Active -> Expect SCHEDULE_EXPIRED
        res1 = schedule.validate_service_request(
            item_code='ITEM-PREC-01',
            requested_quantity=Decimal('500.00'),  # Exceeded
            proposed_rate=Decimal('999.00'),       # Mismatched
            as_of_date=date(2026, 5, 1)            # Expired!
        )
        self.assertEqual(res1.status_code, 'SCHEDULE_EXPIRED')

        # Multi-failure 2: Valid Date + Unlisted Item + Quantity Exceeded + Rate Mismatch
        # Precedence Step 2 is Existence -> Expect OUT_OF_SCOPE_UNLISTED
        res2 = schedule.validate_service_request(
            item_code='DOES-NOT-EXIST',
            requested_quantity=Decimal('500.00'),
            proposed_rate=Decimal('999.00'),
            as_of_date=date(2026, 1, 15)
        )
        self.assertEqual(res2.status_code, 'OUT_OF_SCOPE_UNLISTED')

        # Multi-failure 3: Valid Date + Listed Item + Inactive Item + Quantity Exceeded + Rate Mismatch
        # Precedence Step 3 is Item Active -> Expect OUT_OF_SCOPE_INACTIVE
        res3 = schedule.validate_service_request(
            item_code='ITEM-PREC-01',
            requested_quantity=Decimal('500.00'),
            proposed_rate=Decimal('999.00'),
            as_of_date=date(2026, 1, 15)
        )
        self.assertEqual(res3.status_code, 'OUT_OF_SCOPE_INACTIVE')

        # Multi-failure 4: Valid Date + Active Item + Quantity Exceeded + Rate Mismatch
        # Precedence Step 4 is Quantity Cap -> Expect QUANTITY_EXCEEDED
        item.is_active = True
        item.save()
        res4 = schedule.validate_service_request(
            item_code='ITEM-PREC-01',
            requested_quantity=Decimal('500.00'),
            proposed_rate=Decimal('999.00'),
            as_of_date=date(2026, 1, 15)
        )
        self.assertEqual(res4.status_code, 'QUANTITY_EXCEEDED')

        # Multi-failure 5: Valid Date + Active Item + Valid Quantity + Rate Mismatch
        # Precedence Step 5 is Rate Mismatch -> Expect RATE_MISMATCH
        res5 = schedule.validate_service_request(
            item_code='ITEM-PREC-01',
            requested_quantity=Decimal('2.00'),
            proposed_rate=Decimal('999.00'),
            as_of_date=date(2026, 1, 15)
        )
        self.assertEqual(res5.status_code, 'RATE_MISMATCH')

    # ==========================================================================
    # 4. Client Billing & Operational Ingestion Edge Cases
    # ==========================================================================

    def test_timesheet_day_rate_with_zero_hourly_rate(self):
        """Stress Test Timesheet: Day rate defined, overtime worked, but hourly_rate is zero. Overtime should be $0.00."""
        ts = TimesheetEntry.objects.create(
            entry_number='TS-ADV-001',
            employee_name='Hassan Zaki',
            role_title='Rig Superintendent',
            date=date(2026, 5, 1),
            hours_regular=Decimal('12.00'),
            hours_overtime=Decimal('4.00'),
            day_rate=Decimal('1500.00'),
            hourly_rate=Decimal('0.00'),  # Zero hourly rate
            client=self.client,
            project=self.project,
            site=self.site,
            created_by=self.user
        )
        # Day rate alone should be returned cleanly
        self.assertEqual(ts.calculate_billable_amount(), Decimal('1500.00'))

    def test_timesheet_fractional_hours_and_multiplier_precision(self):
        """Stress Test Timesheet: Fractional hours with 1.5x overtime multiplier."""
        ts = TimesheetEntry.objects.create(
            entry_number='TS-ADV-002',
            employee_name='Omar Khaled',
            role_title='Wireline Logging Engineer',
            date=date(2026, 5, 2),
            hours_regular=Decimal('7.50'),
            hours_overtime=Decimal('2.25'),
            day_rate=Decimal('0.00'),
            hourly_rate=Decimal('60.00'),
            client=self.client,
            project=self.project,
            site=self.site,
            created_by=self.user
        )
        # Regular: 7.50 * 60 = 450.00
        # Overtime: 2.25 * 60 * 1.5 = 202.50
        # Total: 652.50
        self.assertEqual(ts.calculate_billable_amount(), Decimal('652.50'))

    def test_trip_ticket_odometer_rollover_and_zero_distance(self):
        """Stress Test Trip Ticket: Auto-calculating distance from odometer and invalid odometer handling."""
        # Case A: Odometer valid delta
        tt_valid = TripTicket.objects.create(
            ticket_number='TRP-ADV-001',
            client=self.client,
            project=self.project,
            site=self.site,
            origin='Cairo Free Zone',
            destination='Zohr Field Port Said',
            departure_date=date(2026, 5, 10),
            cargo_type='DRILLING_WATER',
            truck_plate='TRK-9081',
            driver_name='Sayed Ali',
            start_odometer_km=Decimal('50000.00'),
            end_odometer_km=Decimal('50220.00'),
            rate_per_km=Decimal('8.00'),
            base_trip_charge=Decimal('1000.00'),
            created_by=self.user
        )
        self.assertEqual(tt_valid.distance_km, Decimal('220.00'))
        # 220 * 8.00 = 1760.00 + 1000.00 = 2760.00
        self.assertEqual(tt_valid.calculate_trip_cost(), Decimal('2760.00'))

        # Case B: End odometer <= start odometer (typo / faulty gauge)
        tt_err = TripTicket.objects.create(
            ticket_number='TRP-ADV-002',
            client=self.client,
            project=self.project,
            site=self.site,
            origin='Port Said',
            destination='Port Said Yard',
            departure_date=date(2026, 5, 11),
            cargo_type='CRUDE_OIL',
            truck_plate='TRK-9082',
            driver_name='Gamal Nabil',
            start_odometer_km=Decimal('50220.00'),
            end_odometer_km=Decimal('50100.00'),  # Erroneous reading
            rate_per_km=Decimal('8.00'),
            base_trip_charge=Decimal('500.00'),
            created_by=self.user
        )
        self.assertEqual(tt_err.distance_km, Decimal('0.00'))
        # Cost should be just base charge without negative calculation
        self.assertEqual(tt_err.calculate_trip_cost(), Decimal('500.00'))

    def test_client_invoice_recalculate_totals_with_tax_and_discount(self):
        """Stress Test Client Invoice: Multiple stream line items, tax and discount combinations."""
        invoice = ClientInvoice.objects.create(
            invoice_number='INV-ADV-001',
            client=self.client,
            project=self.project,
            site=self.site,
            issue_date=date(2026, 5, 15),
            due_date=date(2026, 6, 15),
            currency='USD',
            tax_rate_percent=Decimal('14.00'),  # 14% Egyptian standard VAT
            discount_amount=Decimal('1250.00'),
            created_by=self.user
        )

        # Line 1: Equipment Rental
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='EQUIPMENT_RENTAL',
            description='Downhole Mud Motor Day Rate',
            quantity=Decimal('10.00'),
            unit_price=Decimal('2500.00'),
            total_price=Decimal('25000.00')
        )

        # Line 2: Spare Parts
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='SPARE_PARTS',
            description='High Pressure Mud Seals',
            quantity=Decimal('4.00'),
            unit_price=Decimal('750.00'),
            total_price=Decimal('3000.00')
        )

        invoice.recalculate_totals()
        # Subtotal: 28,000.00
        # Tax (14%): 28,000 * 0.14 = 3,920.00
        # Discount: 1,250.00
        # Net Total: 28,000 + 3,920 - 1,250 = 30,670.00
        self.assertEqual(invoice.subtotal, Decimal('28000.00'))
        self.assertEqual(invoice.tax_amount, Decimal('3920.00'))
        self.assertEqual(invoice.total_amount, Decimal('30670.00'))

    def test_client_invoice_discount_exceeds_subtotal_capped_at_zero(self):
        """Stress Test Client Invoice: Discount exceeds subtotal + tax; total amount is protected from negative balance."""
        invoice = ClientInvoice.objects.create(
            invoice_number='INV-ADV-002',
            client=self.client,
            project=self.project,
            site=self.site,
            issue_date=date(2026, 5, 15),
            due_date=date(2026, 6, 15),
            currency='USD',
            tax_rate_percent=Decimal('0.00'),
            discount_amount=Decimal('50000.00'),  # Huge credit / goodwill discount
            created_by=self.user
        )
        InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='OTHER',
            description='Minor Inspection',
            quantity=Decimal('1.00'),
            unit_price=Decimal('2000.00'),
            total_price=Decimal('2000.00')
        )
        invoice.recalculate_totals()
        self.assertEqual(invoice.subtotal, Decimal('2000.00'))
        self.assertEqual(invoice.total_amount, Decimal('0.00'))  # Not negative!

    def test_pass_through_supply_profitability_and_zero_division(self):
        """Stress Test Pass-Through: Margin calculation and zero division protection."""
        pts = PassThroughSupply.objects.create(
            transaction_number='PTS-ADV-001',
            supplier=self.supplier,
            client=self.client,
            project=self.project,
            site=self.site,
            item_description='Specialty Offshore Casing centralizers',
            quantity=Decimal('50.00'),
            supplier_unit_cost=Decimal('200.00'),
            supplier_total_cost=Decimal('10000.00'),
            client_unit_price=Decimal('280.00'),
            client_total_price=Decimal('14000.00'),
            delivery_date=date(2026, 5, 20),
            created_by=self.user
        )
        # Gross profit: 14000 - 10000 = 4000.00
        # Margin: (4000 / 14000) * 100 = 28.5714... -> 28.57%
        self.assertEqual(pts.calculate_gross_profit(), Decimal('4000.00'))
        self.assertEqual(pts.calculate_profit_margin(), Decimal('28.57'))

        # Zero client total price -> guarded against zero division
        pts_zero = PassThroughSupply.objects.create(
            transaction_number='PTS-ADV-002',
            supplier=self.supplier,
            client=self.client,
            project=self.project,
            site=self.site,
            item_description='Warranty Direct Replacement Item',
            quantity=Decimal('1.00'),
            supplier_unit_cost=Decimal('500.00'),
            supplier_total_cost=Decimal('500.00'),
            client_unit_price=Decimal('0.00'),
            client_total_price=Decimal('0.00'),
            delivery_date=date(2026, 5, 21),
            created_by=self.user
        )
        self.assertEqual(pts_zero.calculate_gross_profit(), Decimal('-500.00'))
        self.assertEqual(pts_zero.calculate_profit_margin(), Decimal('0.00'))


    def test_custody_status_filtering_breakdown(self):
        """Stress Test Custody: Observe how DRAFT, SUBMITTED, AUDITED, APPROVED, and REJECTED statuses impact float total_liquidated()."""
        cfloat = SiteCustodyFloat.objects.create(
            float_number='CST-ADV-STATUS-01',
            custodian=self.user,
            project=self.project,
            site=self.site,
            advance_amount=Decimal('100000.00'),
            advance_date=date(2026, 5, 1),
            created_by=self.user
        )

        # 1. Draft liquidation with 10,000
        liq_draft = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-STATUS-DRAFT',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 5),
            status='DRAFT',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq_draft,
            expense_date=date(2026, 5, 2),
            expense_type='OPEX',
            expense_category='RIG_FUEL_LUBRICANTS',
            description='Draft fuel receipt',
            receipt_number='REC-DRAFT-1',
            vendor_name='Vendor',
            amount=Decimal('10000.00')
        )

        # 2. Submitted liquidation with 20,000
        liq_sub = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-STATUS-SUBMITTED',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 10),
            status='SUBMITTED',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq_sub,
            expense_date=date(2026, 5, 8),
            expense_type='OPEX',
            expense_category='EQUIPMENT_REPAIR',
            description='Submitted repair receipt',
            receipt_number='REC-SUB-1',
            vendor_name='Vendor',
            amount=Decimal('20000.00')
        )

        # 3. Audited liquidation with 30,000
        liq_aud = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-STATUS-AUDITED',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 15),
            status='AUDITED',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq_aud,
            expense_date=date(2026, 5, 12),
            expense_type='OPEX',
            expense_category='WELLSITE_CONSUMABLES',
            description='Audited consumables',
            receipt_number='REC-AUD-1',
            vendor_name='Vendor',
            amount=Decimal('30000.00')
        )

        # 4. Approved liquidation with 15,000
        liq_app = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-STATUS-APPROVED',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 20),
            status='APPROVED',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq_app,
            expense_date=date(2026, 5, 18),
            expense_type='G_AND_A',
            expense_category='OFFICE_SUPPLIES',
            description='Approved office supplies',
            receipt_number='REC-APP-1',
            vendor_name='Vendor',
            amount=Decimal('15000.00')
        )

        # 5. Rejected liquidation with 50,000
        liq_rej = CustodyLiquidation.objects.create(
            liquidation_number='LIQ-STATUS-REJECTED',
            custody_float=cfloat,
            liquidation_date=date(2026, 5, 25),
            status='REJECTED',
            created_by=self.user
        )
        CustodyExpenseLine.objects.create(
            liquidation=liq_rej,
            expense_date=date(2026, 5, 22),
            expense_type='G_AND_A',
            expense_category='SUPERVISOR_TRAVEL',
            description='Disallowed personal travel expense',
            receipt_number='REC-REJ-1',
            vendor_name='Vendor',
            amount=Decimal('50000.00')
        )

        # Empirical test: exclude(status='REJECTED') includes DRAFT, SUBMITTED, AUDITED, APPROVED
        # 10,000 + 20,000 + 30,000 + 15,000 = 75,000.00
        # Rejected 50,000 is excluded.
        self.assertEqual(cfloat.total_liquidated(), Decimal('75000.00'))
        self.assertEqual(cfloat.remaining_balance(), Decimal('25000.00'))

    def test_line_item_total_auto_calculation_in_clean_and_save(self):
        """Stress Test Auto-Calculation: InvoiceLineItem and SupplierBillLineItem calculate totals if omitted."""
        invoice = ClientInvoice.objects.create(
            invoice_number='INV-ADV-AUTO-01',
            client=self.client,
            issue_date=date(2026, 5, 1),
            due_date=date(2026, 5, 31),
            created_by=self.user
        )
        inv_item = InvoiceLineItem.objects.create(
            invoice=invoice,
            line_type='MANPOWER_SUPPLY',
            description='Roustabout Daily Supply',
            quantity=Decimal('5.00'),
            unit_price=Decimal('120.00'),
            total_price=Decimal('0.00')  # Intentionally zero / omitted
        )
        # Should auto-compute 5 * 120 = 600.00
        self.assertEqual(inv_item.total_price, Decimal('600.00'))

        bill = SupplierBill.objects.create(
            bill_number='BIL-ADV-AUTO-01',
            supplier=self.supplier,
            bill_date=date(2026, 5, 1),
            due_date=date(2026, 5, 31),
            created_by=self.user
        )
        bill_item = SupplierBillLineItem.objects.create(
            bill=bill,
            description='High Pressure Fitting',
            quantity=Decimal('8.00'),
            unit_cost=Decimal('250.00'),
            total_cost=Decimal('0.00')
        )
        # Should auto-compute 8 * 250 = 2000.00
        self.assertEqual(bill_item.total_cost, Decimal('2000.00'))

    def test_scope_engine_negative_and_zero_quantity_handling(self):
        """Stress Test Scope: Observe behavior when requested quantity is zero or negative."""
        schedule = ContractSchedule.objects.create(
            schedule_number='SCH-ADV-QTY-EDGE',
            contract_reference='CTR-QTY-EDGE',
            client=self.client,
            project=self.project,
            title='Quantity Edge Testing Schedule',
            start_date=date(2026, 1, 1),
            end_date=date(2026, 12, 31),
            is_active=True,
            created_by=self.user
        )
        item = ContractScheduleItem.objects.create(
            schedule=schedule,
            item_code='SKU-EDGE-01',
            description='Edge Case Item',
            service_category='DRILLING_TOOL',
            agreed_unit_rate=Decimal('200.00'),
            max_authorized_quantity=Decimal('50.00'),
            consumed_quantity=Decimal('20.00'),
            is_active=True
        )

        # Zero requested quantity: 20 consumed + 0 = 20 <= 50 -> IN_SCOPE
        res_zero = schedule.validate_service_request(
            item_code='SKU-EDGE-01',
            requested_quantity=Decimal('0.00')
        )
        self.assertTrue(res_zero.is_in_scope)
        self.assertEqual(res_zero.status_code, 'IN_SCOPE')

        # Negative requested quantity: 20 consumed + (-5) = 15 <= 50 -> IN_SCOPE
        res_neg = schedule.validate_service_request(
            item_code='SKU-EDGE-01',
            requested_quantity=Decimal('-5.00')
        )
        self.assertTrue(res_neg.is_in_scope)
        self.assertEqual(res_neg.status_code, 'IN_SCOPE')


def run_tests():
    """Runs the adversarial test suite and reports exact execution metrics."""
    runner = DiscoverRunner(verbosity=2, interactive=False)
    failures = runner.run_tests(['tests_adversarial_challenger_1'])
    return failures


if __name__ == '__main__':
    exit_code = run_tests()
    sys.exit(exit_code)
