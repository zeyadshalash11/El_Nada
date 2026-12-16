from decimal import Decimal
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.core.models import Branch
from apps.real_estate.models import Project, Building, Unit, UnitBooking, Installment
from apps.contracting.models import Contractor, WorkItem, ContractorExtract
from apps.treasury.models import CashAccount, BankAccount, PaymentVoucher, Cheque
from apps.procurement.models import Supplier, PurchaseInvoice


def run_seeder(stdout_write=print):
    """
    Populates foundational data for Nada ERP:
    - 1 Admin User (role: ADMIN, credentials: admin / admin123)
    - 1 Branch (Cairo Headquarters)
    - 1 Project with 1 Building and 5 Sample Units
    - 1 Unit Booking with Paid & Overdue Installments
    - 2 Contractors with Work Items & Pending Extracts
    - 1 Cash Safe and 1 Corporate Bank Account
    - 1 Supplier and 1 Purchase Invoice
    """
    User = get_user_model()

    # 1. Branch
    branch, _ = Branch.objects.get_or_create(
        code='CAI-HQ',
        defaults={
            'name': 'Cairo Headquarters',
            'address': 'Sector 1, 90th Street, New Cairo, Egypt',
            'phone': '+20 2 2810 5000',
            'email': 'cairo.hq@nada-erp.com',
            'is_active': True,
        }
    )
    stdout_write(f"Branch ready: {branch}")

    # 2. Superuser / Admin
    admin_user, created = User.objects.get_or_create(
        username='admin',
        defaults={
            'email': 'admin@nada-erp.com',
            'first_name': 'Zeyad',
            'last_name': 'Admin',
            'role': User.Role.ADMIN,
            'branch': branch,
            'is_staff': True,
            'is_superuser': True,
            'phone': '+20 100 000 1122'
        }
    )
    if created:
        admin_user.set_password('admin123')
        admin_user.save()
        stdout_write("Created admin user: admin / admin123")
    else:
        admin_user.branch = branch
        admin_user.role = User.Role.ADMIN
        admin_user.save()
        stdout_write("Admin user verified: admin")

    # 3. Project
    project, _ = Project.objects.get_or_create(
        code='PRJ-001',
        defaults={
            'branch': branch,
            'name': 'Nada Heights Residence',
            'location': 'New Administrative Capital, R7 District, Cairo',
            'description': 'Flagship residential compound featuring modern architecture and smart amenities.',
            'start_date': timezone.now().date() - timedelta(days=180),
            'expected_completion_date': timezone.now().date() + timedelta(days=540),
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )
    stdout_write(f"Project ready: {project}")

    # Building
    bld, _ = Building.objects.get_or_create(
        project=project,
        building_number='BLD-01',
        defaults={
            'name': 'Tower Alpha',
            'total_floors': 5,
            'description': 'Residential & Retail Main Tower',
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    # 5 Sample Units
    unit_specs = [
        ('U-101', 1, Unit.UnitType.APARTMENT, Decimal('145.00'), Decimal('3200000.00'), Unit.UnitStatus.SOLD),
        ('U-102', 1, Unit.UnitType.APARTMENT, Decimal('165.00'), Decimal('3900000.00'), Unit.UnitStatus.RESERVED),
        ('U-201', 2, Unit.UnitType.APARTMENT, Decimal('150.00'), Decimal('3600000.00'), Unit.UnitStatus.AVAILABLE),
        ('COMM-01', 0, Unit.UnitType.COMMERCIAL, Decimal('85.00'), Decimal('5500000.00'), Unit.UnitStatus.AVAILABLE),
        ('V-01', 0, Unit.UnitType.VILLA, Decimal('360.00'), Decimal('12000000.00'), Unit.UnitStatus.AVAILABLE),
    ]

    seeded_units = []
    for code, floor, utype, area, price, status in unit_specs:
        unit, _ = Unit.objects.get_or_create(
            building=bld,
            unit_code=code,
            defaults={
                'floor': floor,
                'unit_type': utype,
                'area': area,
                'base_price': price,
                'status': status,
                'created_by': admin_user,
                'updated_by': admin_user,
            }
        )
        seeded_units.append(unit)
    stdout_write(f"Seeded {len(seeded_units)} sample units.")

    # Unit Booking for Unit U-101
    sold_unit = seeded_units[0]
    booking, b_created = UnitBooking.objects.get_or_create(
        unit=sold_unit,
        defaults={
            'client_name': 'Eng. Ahmed Mansour',
            'national_id': '28504120104598',
            'phone': '+20 100 234 5678',
            'email': 'ahmed.mansour@gmail.com',
            'booking_date': timezone.now().date() - timedelta(days=90),
            'total_contract_value': sold_unit.base_price,
            'notes': 'Booked under early-bird plan: 15% Down Payment + Monthly Installments.',
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    if b_created:
        # 1. Down Payment (PAID)
        Installment.objects.create(
            booking=booking,
            installment_type=Installment.InstallmentType.DOWN_PAYMENT,
            due_date=timezone.now().date() - timedelta(days=90),
            amount=Decimal('480000.00'),
            paid_amount=Decimal('480000.00'),
            status=Installment.InstallmentStatus.PAID,
            payment_date=timezone.now().date() - timedelta(days=88),
            notes='Paid via CIB Bank Transfer',
            created_by=admin_user,
            updated_by=admin_user,
        )
        # 2. Past Monthly Installment (OVERDUE for testing)
        Installment.objects.create(
            booking=booking,
            installment_type=Installment.InstallmentType.MONTHLY,
            due_date=timezone.now().date() - timedelta(days=20),
            amount=Decimal('45000.00'),
            paid_amount=Decimal('0.00'),
            status=Installment.InstallmentStatus.OVERDUE,
            notes='Follow-up reminder sent to client via SMS',
            created_by=admin_user,
            updated_by=admin_user,
        )
        # 3. Current Monthly Installment (PENDING)
        Installment.objects.create(
            booking=booking,
            installment_type=Installment.InstallmentType.MONTHLY,
            due_date=timezone.now().date() + timedelta(days=10),
            amount=Decimal('45000.00'),
            paid_amount=Decimal('0.00'),
            status=Installment.InstallmentStatus.PENDING,
            created_by=admin_user,
            updated_by=admin_user,
        )
        # 4. Delivery Handover (PENDING)
        Installment.objects.create(
            booking=booking,
            installment_type=Installment.InstallmentType.DELIVERY,
            due_date=timezone.now().date() + timedelta(days=500),
            amount=Decimal('320000.00'),
            paid_amount=Decimal('0.00'),
            status=Installment.InstallmentStatus.PENDING,
            created_by=admin_user,
            updated_by=admin_user,
        )
        stdout_write("Seeded booking installments (including overdue installment for KPI).")

    # 4. Contractors (2)
    cont1, _ = Contractor.objects.get_or_create(
        company_name='Al-Ahram Foundation Contracting Co.',
        defaults={
            'commercial_registration': 'CR-104928',
            'tax_id': 'TAX-920-111-402',
            'phone': '+20 2 3344 5566',
            'contact_person': 'Haj Mahmoud El-Sayed',
            'balance': Decimal('1250000.00'),
            'address': 'Km 28 Cairo-Alex Desert Road, Giza',
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    cont2, _ = Contractor.objects.get_or_create(
        company_name='Modern Steel & Concrete Works Ltd.',
        defaults={
            'commercial_registration': 'CR-205819',
            'tax_id': 'TAX-770-432-881',
            'phone': '+20 2 2400 9988',
            'contact_person': 'Eng. Tamer Fouad',
            'balance': Decimal('850000.00'),
            'address': 'Industrial Zone 3, 10th of Ramadan City',
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )
    stdout_write(f"Contractors ready: {cont1.company_name}, {cont2.company_name}")

    # Work Items
    wi_conc, _ = WorkItem.objects.get_or_create(
        item_code='CONC-01',
        defaults={
            'description': 'Reinforced concrete foundation works (350 kg/m3 cement content)',
            'measurement_unit': WorkItem.UnitOfMeasure.M3,
            'default_unit_rate': Decimal('4200.00'),
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )
    wi_plaster, _ = WorkItem.objects.get_or_create(
        item_code='PLAST-01',
        defaults={
            'description': 'Interior cement plastering and surface preparation',
            'measurement_unit': WorkItem.UnitOfMeasure.M2,
            'default_unit_rate': Decimal('95.00'),
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    # Contractor Extracts: 1 Draft (Pending) + 1 Approved (Pending payment)
    ContractorExtract.objects.get_or_create(
        contractor=cont1,
        project=project,
        extract_number='EXT-2026-001',
        defaults={
            'date': timezone.now().date() - timedelta(days=12),
            'gross_amount': Decimal('500000.00'),
            'retention_percentage': Decimal('5.00'),
            'advance_payment_deduction': Decimal('25000.00'),
            'status': ContractorExtract.ExtractStatus.DRAFT,
            'notes': 'Interim valuation for raft foundation pour milestone.',
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )
    ContractorExtract.objects.get_or_create(
        contractor=cont2,
        project=project,
        extract_number='EXT-2026-002',
        defaults={
            'date': timezone.now().date() - timedelta(days=5),
            'gross_amount': Decimal('300000.00'),
            'retention_percentage': Decimal('5.00'),
            'advance_payment_deduction': Decimal('15000.00'),
            'status': ContractorExtract.ExtractStatus.APPROVED,
            'notes': 'Rebar reinforcement supply milestone.',
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )
    stdout_write("Contractor extracts seeded.")

    # 5. Cash Safe (1) & Bank Account (1)
    safe, _ = CashAccount.objects.get_or_create(
        code='SAFE-HQ-01',
        defaults={
            'name': 'Main Office Safe',
            'branch': branch,
            'current_balance': Decimal('450000.00'),
            'custodian': 'Mostafa Kamal (Head Cashier)',
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )
    stdout_write(f"Cash Safe ready: {safe.name} ({safe.current_balance:,.2f} EGP)")

    bank, _ = BankAccount.objects.get_or_create(
        account_number='100045920349',
        defaults={
            'bank_name': 'Commercial International Bank (CIB)',
            'account_name': 'Nada Developments Operating EGP',
            'iban': 'EG38001000450000100045920349',
            'swift_code': 'CIBEEGCX',
            'current_balance': Decimal('3500000.00'),
            'currency': 'EGP',
            'branch': branch,
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    # Payment Voucher
    PaymentVoucher.objects.get_or_create(
        voucher_number='VCH-REC-2026-001',
        defaults={
            'voucher_type': PaymentVoucher.VoucherType.RECEIPT,
            'source': PaymentVoucher.PaymentSource.CASH,
            'cash_account': safe,
            'amount': Decimal('75000.00'),
            'date': timezone.now().date() - timedelta(days=3),
            'description': 'Reservation deposit received in cash for Commercial Unit COMM-01',
            'related_party_reference': 'Client: Dr. Kareem Fahmy',
            'is_posted': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    # Cheque
    Cheque.objects.get_or_create(
        cheque_number='CHQ-990421',
        defaults={
            'bank_name': 'Banque Misr',
            'due_date': timezone.now().date() + timedelta(days=25),
            'amount': Decimal('120000.00'),
            'cheque_type': Cheque.ChequeType.RECEIVABLE,
            'status': Cheque.ChequeStatus.IN_PORTFOLIO,
            'drawer_name': 'Delta Construction Partners',
            'bank_account': bank,
            'notes': 'Quarterly progress deposit cheque received.',
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    # 6. Supplier & Purchase Invoice
    supplier, _ = Supplier.objects.get_or_create(
        code='SUP-CEM-01',
        defaults={
            'name': 'Suez Cement & Building Materials Co.',
            'contact_person': 'Mohamed Shoukry',
            'phone': '+20 2 2700 1122',
            'email': 'orders@suezcement.com.eg',
            'address': 'Ain Sokhna Road, Suez, Egypt',
            'tax_number': 'TAX-101-884-290',
            'balance': Decimal('320000.00'),
            'is_active': True,
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    PurchaseInvoice.objects.get_or_create(
        supplier=supplier,
        invoice_number='INV-SZ-2026-88',
        defaults={
            'project': project,
            'date': timezone.now().date() - timedelta(days=8),
            'due_date': timezone.now().date() + timedelta(days=22),
            'total_amount': Decimal('320000.00'),
            'paid_amount': Decimal('100000.00'),
            'payment_status': PurchaseInvoice.PaymentStatus.PARTIALLY_PAID,
            'notes': 'Delivery of 150 tons Portland Cement CEM I 42.5N to Nada Heights site.',
            'created_by': admin_user,
            'updated_by': admin_user,
        }
    )

    stdout_write(">>> Nada ERP Database seeding completed successfully! <<<")
