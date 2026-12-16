from decimal import Decimal
from django.test import TestCase
from apps.core.models import Branch
from apps.real_estate.models import Project, Building, Unit, UnitBooking, Installment


class RealEstateModelTest(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(code='BR-RE', name='Real Estate Branch')
        self.project = Project.objects.create(
            branch=self.branch,
            code='PRJ-RE',
            name='Capital Gate',
            location='New Cairo'
        )
        self.building = Building.objects.create(
            project=self.project,
            building_number='B1',
            total_floors=4
        )
        self.unit = Unit.objects.create(
            building=self.building,
            unit_code='U-101',
            floor=1,
            unit_type=Unit.UnitType.APARTMENT,
            area=Decimal('150.00'),
            base_price=Decimal('2000000.00'),
            status=Unit.UnitStatus.AVAILABLE
        )

    def test_unit_creation_and_booking(self):
        self.assertEqual(str(self.unit), 'B1 - Unit U-101 (Available)')
        booking = UnitBooking.objects.create(
            unit=self.unit,
            client_name='Karim Nabil',
            national_id='29001010101111',
            phone='+20 111 222 3333',
            total_contract_value=self.unit.base_price
        )
        self.assertEqual(booking.remaining_amount, Decimal('2000000.00'))
        self.assertEqual(booking.total_paid_amount, Decimal('0.00'))

        # Add paid installment
        Installment.objects.create(
            booking=booking,
            installment_type=Installment.InstallmentType.DOWN_PAYMENT,
            due_date='2026-05-01',
            amount=Decimal('500000.00'),
            paid_amount=Decimal('500000.00'),
            status=Installment.InstallmentStatus.PAID
        )
        self.assertEqual(booking.total_paid_amount, Decimal('500000.00'))
        self.assertEqual(booking.remaining_amount, Decimal('1500000.00'))
