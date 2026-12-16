from decimal import Decimal
from django.test import TestCase
from apps.core.models import Branch
from apps.real_estate.models import Project
from apps.contracting.models import Contractor, WorkItem, ContractorExtract


class ContractingModelTest(TestCase):
    def setUp(self):
        self.branch = Branch.objects.create(code='BR-01', name='Alex Branch')
        self.project = Project.objects.create(
            branch=self.branch,
            code='PRJ-TST',
            name='Test Towers',
            location='Smouha, Alexandria'
        )
        self.contractor = Contractor.objects.create(
            company_name='Delta Concrete',
            phone='+20 3 400 1122'
        )
        self.work_item = WorkItem.objects.create(
            item_code='CONC-TEST',
            description='Test concrete works',
            measurement_unit=WorkItem.UnitOfMeasure.M3,
            default_unit_rate=Decimal('3500.00')
        )

    def test_extract_calculations(self):
        extract = ContractorExtract.objects.create(
            contractor=self.contractor,
            project=self.project,
            extract_number='EXT-001',
            gross_amount=Decimal('100000.00'),
            retention_percentage=Decimal('10.00'),
            advance_payment_deduction=Decimal('15000.00'),
        )
        # retention: 10% of 100,000 = 10,000
        # net payable: 100,000 - 10,000 - 15,000 = 75,000
        self.assertEqual(extract.retention_amount, Decimal('10000.00'))
        self.assertEqual(extract.net_payable_amount, Decimal('75000.00'))
