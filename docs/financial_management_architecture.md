# Al Nada Oil Services Free Zone ERP (`nada_erp`)
## Financial Management Domain — Technical Architecture & Specification

**Document Version**: 1.0.0  
**Status**: APPROVED & IMPLEMENTED  
**Application Label**: `apps.finance`  
**Target Platform**: Python 3.14.6 / Django 5.2.19 / SQLite (Dev) & PostgreSQL (Prod)  
**Author**: Worker M1 (Data Models, Core Business Logic, Admin, Migrations & Architecture Spec)  

---

## 1. Domain Overview & Architecture

### 1.1. Business Context & Regulatory Environment
Al Nada Oil Services Free Zone operates under Egyptian Free Zone Law No. 72 of 2017. As an integrated petroleum services contractor, Al Nada provides downhole drilling tubular rentals, overland heavy freight and water/crude hauling, warehousing and specialty inventory supplies, manpower outsourcing, and technical rig services across major Egyptian oil provinces:
- Western Desert (Meleiha, Qarun, BAPETCO concessions)
- Gulf of Suez (Morgan Marine, Ras Gharib, Ras Shukheir, Belayim)
- Sinai (Abu Rudeis, Sudr)
- Mediterranean Offshore (Zohr, West Nile Delta)
- Nile Delta & Upper Egypt concessions

The Financial Management Domain (`apps.finance`) serves as the commercial backbone of the ERP, establishing unified accounting entities, transaction ingestion pipelines, supplier accounts payable, contract line-item scope validation, site cash custody float liquidation, and drop-ship supply workflows.

### 1.2. Domain Boundaries
```
+-----------------------------------------------------------------------------------+
|                            apps.core                                              |
|  - Branch (CAI-HQ, CAI-FZ-01)   - TimeStampedModel   - AuditModel (created_by/updated_by) |
+-----------------------------------------------------------------------------------+
                                       ▲
                                       │
     +---------------------------------+---------------------------------+
     │                                 │                                 │
+----+---------------------+ +---------+----------------+ +--------------+------------+
|  apps.drilling_rentals   | |  apps.inventory_supplies | |  apps.logistics_freight   |
|  - DrillingTool          | |  - InventoryItem (SKU)   | |  - FreeZoneShipment       |
|  - RentalContract        | |  - WarehouseStock (Yard) | |  - DispatchManifest       |
|  - MobilizationTicket    | |  - StockMovement (Audit) | |    (Overland Transit)     |
+--------------------------+ +--------------------------+ +---------------------------+
     ▲                                 ▲                                 ▲
     │                                 │                                 │
     │ Rental billing references       │ Catalog SKU linkage             │ Transport ticket
     │ Mob/Demob logistics fees        │ (STRICT: Zero stock mutation)   │ manifest linkage
     │                                 │                                 │
+----+---------------------------------+---------------------------------+------------+
|                            apps.finance (Commercial Layer)                         |
|  1. Commercial Master: Client, Project, Site, Supplier                              |
|  2. Billing & Ingestion: ClientInvoice, InvoiceLineItem, TimesheetEntry, TripTicket|
|  3. Supplier AP: SupplierBill, SupplierBillLineItem                                 |
|  4. Back-to-Back Deals: BackToBackDeal (Gross Profit, Profit Margin %)              |
|  5. Site Custody: SiteCustodyFloat, CustodyLiquidation, CustodyExpenseLine         |
|  6. Pass-Through Supply: PassThroughSupply (Drop-Ship direct to client site)       |
|  7. Scope Engine: ContractSchedule, ContractScheduleItem, ScopeValidationResult    |
+-------------------------------------------------------------------------------------+
```

---

## 2. Data Models, Fields, Types & Constraints

### 2.1. Commercial Master Entities
1. **`Client`**:
   - `code`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `CLI-GUPCO-01`).
   - `name`: `CharField(max_length=200)` (e.g. `Gulf of Suez Petroleum Company (GUPCO)`).
   - `contact_person`: `CharField(max_length=150, blank=True)`.
   - `email`: `EmailField(blank=True)`.
   - `phone`: `CharField(max_length=50, blank=True)`.
   - `billing_address`: `TextField(blank=True)`.
   - `tax_id`: `CharField(max_length=100, blank=True)`.
   - `default_currency`: `CharField(max_length=3, choices=[('USD', 'US Dollar'), ('EGP', 'Egyptian Pound')], default='USD')`.
   - `payment_terms_days`: `PositiveIntegerField(default=30)`.
   - `is_active`: `BooleanField(default=True, db_index=True)`.
   - *Inherits*: `TimeStampedModel`, `AuditModel`.

2. **`Project`**:
   - `code`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `PRJ-GUPCO-MORGAN-2026`).
   - `name`: `CharField(max_length=200)`.
   - `client`: `ForeignKey('finance.Client', on_delete=models.PROTECT, related_name='projects')`.
   - `branch`: `ForeignKey('core.Branch', on_delete=models.PROTECT, related_name='finance_projects')`.
   - `start_date`: `DateField()`.
   - `end_date`: `DateField(null=True, blank=True)`.
   - `budget_usd`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `status`: `CharField(max_length=20, choices=[('PLANNING', 'Planning'), ('ACTIVE', 'Active'), ('COMPLETED', 'Completed'), ('ON_HOLD', 'On Hold'), ('CANCELLED', 'Cancelled')], default='ACTIVE', db_index=True)`.
   - *Inherits*: `TimeStampedModel`, `AuditModel`.

3. **`Site`**:
   - `code`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `STE-MRG-14`).
   - `name`: `CharField(max_length=200)` (e.g. `Morgan Marine Platform 14`).
   - `project`: `ForeignKey('finance.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='sites')`.
   - `client`: `ForeignKey('finance.Client', on_delete=models.SET_NULL, null=True, blank=True, related_name='sites')`.
   - `region`: `CharField(max_length=50, choices=[('WESTERN_DESERT', 'Western Desert'), ('GULF_OF_SUEZ', 'Gulf of Suez'), ('SINAI', 'Sinai Peninsula'), ('MEDITERRANEAN', 'Mediterranean Deepwater'), ('NILE_DELTA', 'Nile Delta'), ('UPPER_EGYPT', 'Upper Egypt'), ('FREE_ZONE_HUB', 'Free Zone Logistics Hub')], default='GULF_OF_SUEZ')`.
   - `coordinates`: `CharField(max_length=100, blank=True)` (GPS latitude/longitude).
   - `is_offshore`: `BooleanField(default=False)`.
   - *Inherits*: `TimeStampedModel`, `AuditModel`.

4. **`Supplier`**:
   - `code`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `SUP-VALLOUREC-01`).
   - `name`: `CharField(max_length=200)`.
   - `supplier_type`: `CharField(max_length=30, choices=[('MANUFACTURER', 'Equipment / Tubular Manufacturer'), ('TRANSPORT_CARRIER', 'Heavy Transport & Logistics Carrier'), ('MANPOWER_AGENCY', 'Specialized Manpower Agency'), ('SERVICE_CONTRACTOR', 'Technical Service Contractor'), ('LOCAL_VENDOR', 'Local Consumables Vendor')], default='MANUFACTURER')`.
   - `contact_person`: `CharField(max_length=150, blank=True)`.
   - `email`: `EmailField(blank=True)`.
   - `phone`: `CharField(max_length=50, blank=True)`.
   - `tax_id`: `CharField(max_length=100, blank=True)`.
   - `payment_terms_days`: `PositiveIntegerField(default=30)`.
   - `is_active`: `BooleanField(default=True, db_index=True)`.
   - *Inherits*: `TimeStampedModel`, `AuditModel`.

---

### 2.2. Client Invoicing & Operational Activity Ingestion
1. **`ClientInvoice`**:
   - `invoice_number`: `CharField(max_length=50, unique=True, db_index=True)`.
   - `client`: `ForeignKey('finance.Client', on_delete=models.PROTECT, related_name='invoices')`.
   - `project`: `ForeignKey('finance.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices')`.
   - `site`: `ForeignKey('finance.Site', on_delete=models.SET_NULL, null=True, blank=True, related_name='invoices')`.
   - `issue_date`: `DateField()`.
   - `due_date`: `DateField()`.
   - `currency`: `CharField(max_length=3, choices=[('USD', 'US Dollar'), ('EGP', 'Egyptian Pound')], default='USD')`.
   - `subtotal`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `tax_rate_percent`: `DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))` (0.00% under Free Zone Law 72).
   - `tax_amount`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `discount_amount`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `total_amount`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `status`: `CharField(max_length=20, choices=[('DRAFT', 'Draft'), ('SUBMITTED', 'Submitted to Client'), ('APPROVED', 'Client Approved'), ('PARTIALLY_PAID', 'Partially Paid'), ('PAID', 'Fully Paid'), ('CANCELLED', 'Cancelled')], default='DRAFT', db_index=True)`.
   - `notes`: `TextField(blank=True)`.
   - *Method*: `recalculate_totals()` sums line items, applies tax and discounts, and updates `subtotal`, `tax_amount`, and `total_amount`.

2. **`InvoiceLineItem`**:
   - `invoice`: `ForeignKey('finance.ClientInvoice', on_delete=models.CASCADE, related_name='line_items')`.
   - `line_type`: `CharField(max_length=30, choices=[('TIMESHEET', 'Field Personnel Timesheet'), ('TRIP_TICKET', 'Overland Logistics Trip Ticket'), ('EQUIPMENT_RENTAL', 'Drilling Equipment Day-Rate Rental'), ('MANPOWER_SUPPLY', 'Rig Crew Manpower Supply'), ('SPARE_PARTS', 'Warehouse Spare Parts / Consumables'), ('PASS_THROUGH_SUPPLY', 'Third-Party Drop-Ship Pass-Through'), ('OTHER', 'Standby / Demurrage / Laboratory Fees')])`.
   - `description`: `CharField(max_length=255)`.
   - `quantity`: `DecimalField(max_digits=12, decimal_places=2, default=Decimal('1.00'))`.
   - `unit_of_measure`: `CharField(max_length=50, default='EACH')`.
   - `unit_price`: `DecimalField(max_digits=14, decimal_places=2)`.
   - `total_price`: `DecimalField(max_digits=14, decimal_places=2)`.
   - `operational_reference`: `CharField(max_length=100, blank=True)` (e.g. `TRP-2026-101`, `TS-2026-042`, `CON-2026-003`).

3. **`TimesheetEntry`**:
   - `entry_number`: `CharField(max_length=50, unique=True, db_index=True)`.
   - `employee_name`: `CharField(max_length=150)`.
   - `role_title`: `CharField(max_length=150)` (e.g. Senior Directional Driller, Mud Engineer).
   - `date`: `DateField()`.
   - `hours_regular`: `DecimalField(max_digits=5, decimal_places=2, default=Decimal('8.00'))`.
   - `hours_overtime`: `DecimalField(max_digits=5, decimal_places=2, default=Decimal('0.00'))`.
   - `day_rate`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`.
   - `hourly_rate`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`.
   - `client`: `ForeignKey('finance.Client', on_delete=models.PROTECT, related_name='timesheets')`.
   - `project`: `ForeignKey('finance.Project', on_delete=models.PROTECT, related_name='timesheets')`.
   - `site`: `ForeignKey('finance.Site', on_delete=models.PROTECT, related_name='timesheets')`.
   - `is_billed`: `BooleanField(default=False, db_index=True)`.
   - `invoice`: `ForeignKey('finance.ClientInvoice', on_delete=models.SET_NULL, null=True, blank=True, related_name='billed_timesheets')`.
   - *Method*: `calculate_billable_amount()`: Evaluates day-rate or hourly billing `(hours_regular * hourly_rate) + (hours_overtime * hourly_rate * 1.5)`.

4. **`TripTicket`**:
   - `ticket_number`: `CharField(max_length=50, unique=True, db_index=True)`.
   - `dispatch_manifest`: `ForeignKey('logistics_freight.DispatchManifest', on_delete=models.SET_NULL, null=True, blank=True, related_name='trip_tickets')`.
   - `client`: `ForeignKey('finance.Client', on_delete=models.PROTECT, related_name='trip_tickets')`.
   - `project`: `ForeignKey('finance.Project', on_delete=models.PROTECT, related_name='trip_tickets')`.
   - `site`: `ForeignKey('finance.Site', on_delete=models.PROTECT, related_name='trip_tickets')`.
   - `origin`: `CharField(max_length=150)`.
   - `destination`: `CharField(max_length=150)`.
   - `departure_date`: `DateField()`.
   - `arrival_date`: `DateField(null=True, blank=True)`.
   - `cargo_type`: `CharField(max_length=30, choices=[('CRUDE_OIL', 'Crude Oil Hauling'), ('DRILLING_WATER', 'Drilling Water Hauling'), ('POTABLE_WATER', 'Potable Camp Water'), ('TUBULARS', 'Drill Pipe / Casing Tubulars'), ('HEAVY_EQUIPMENT', 'Rig Heavy Machinery')])`.
   - `truck_plate`: `CharField(max_length=50)`.
   - `driver_name`: `CharField(max_length=150)`.
   - `start_odometer_km`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`.
   - `end_odometer_km`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`.
   - `distance_km`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`.
   - `rate_per_km`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`.
   - `base_trip_charge`: `DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))`.
   - `is_billed`: `BooleanField(default=False, db_index=True)`.
   - `invoice`: `ForeignKey('finance.ClientInvoice', on_delete=models.SET_NULL, null=True, blank=True, related_name='billed_trip_tickets')`.
   - *Method*: `calculate_trip_cost()`: `(distance_km * rate_per_km) + base_trip_charge`. Auto-computes `distance_km = max(0, end_odometer_km - start_odometer_km)` when odometers are populated.

---

### 2.3. Supplier Accounts Payable (AP)
1. **`SupplierBill`**:
   - `bill_number`: `CharField(max_length=50, unique=True, db_index=True)`.
   - `supplier`: `ForeignKey('finance.Supplier', on_delete=models.PROTECT, related_name='bills')`.
   - `project`: `ForeignKey('finance.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='supplier_bills')`.
   - `reference_po`: `CharField(max_length=100, blank=True)`.
   - `bill_date`: `DateField()`.
   - `due_date`: `DateField()`.
   - `currency`: `CharField(max_length=3, choices=[('USD', 'US Dollar'), ('EGP', 'Egyptian Pound')], default='USD')`.
   - `subtotal`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `tax_amount`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `total_amount`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
   - `status`: `CharField(max_length=20, choices=[('DRAFT', 'Draft'), ('APPROVED', 'Approved for Payment'), ('PAID', 'Settled / Paid'), ('CANCELLED', 'Cancelled')], default='DRAFT', db_index=True)`.
   - `notes`: `TextField(blank=True)`.
   - *Method*: `recalculate_totals()` sums bill lines.

2. **`SupplierBillLineItem`**:
   - `bill`: `ForeignKey('finance.SupplierBill', on_delete=models.CASCADE, related_name='line_items')`.
   - `description`: `CharField(max_length=255)`.
   - `expense_category`: `CharField(max_length=30, choices=[('EQUIPMENT_SUBLEASE', 'Tubular & Tool Sublease'), ('FREIGHT_CARRIER', 'Third-Party Freight Carrier'), ('MANPOWER_SUBCONTRACT', 'Manpower Subcontracting'), ('SPARE_PARTS_PROCUREMENT', 'Spare Parts Procurement'), ('SITE_SERVICES', 'Rig Site Technical Services'), ('OTHER', 'General Procurement')])`.
   - `quantity`: `DecimalField(max_digits=12, decimal_places=2, default=Decimal('1.00'))`.
   - `unit_cost`: `DecimalField(max_digits=14, decimal_places=2)`.
   - `total_cost`: `DecimalField(max_digits=14, decimal_places=2)`.

---

### 2.4. Back-to-Back Deals Profitability
**`BackToBackDeal`**:
- `deal_number`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `B2B-2026-001`).
- `title`: `CharField(max_length=200)`.
- `client`: `ForeignKey('finance.Client', on_delete=models.PROTECT, related_name='back_to_back_deals')`.
- `supplier`: `ForeignKey('finance.Supplier', on_delete=models.PROTECT, related_name='back_to_back_deals')`.
- `project`: `ForeignKey('finance.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='back_to_back_deals')`.
- `site`: `ForeignKey('finance.Site', on_delete=models.SET_NULL, null=True, blank=True, related_name='back_to_back_deals')`.
- `deal_type`: `CharField(max_length=30, choices=[('EQUIPMENT_SUBLEASE', 'Downhole Tool Sublease'), ('FREIGHT_SUBCONTRACT', 'Heavy Transport Subcontract'), ('PASS_THROUGH_SUPPLY', 'Pass-Through Drop-Ship Supply'), ('MANPOWER_OUTSOURCE', 'Specialist Rig Crew Outsource'), ('COMMODITY_BROKERAGE', 'Chemicals / Fuel Brokerage')])`.
- `client_invoice`: `ForeignKey('finance.ClientInvoice', on_delete=models.SET_NULL, null=True, blank=True, related_name='back_to_back_deals')`.
- `supplier_bill`: `ForeignKey('finance.SupplierBill', on_delete=models.SET_NULL, null=True, blank=True, related_name='back_to_back_deals')`.
- `client_revenue`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
- `supplier_cost`: `DecimalField(max_digits=14, decimal_places=2, default=Decimal('0.00'))`.
- `currency`: `CharField(max_length=3, choices=[('USD', 'US Dollar'), ('EGP', 'Egyptian Pound')], default='USD')`.
- `status`: `CharField(max_length=20, choices=[('DRAFT', 'Draft'), ('ACTIVE', 'Active in Execution'), ('SETTLED', 'Financially Settled'), ('CANCELLED', 'Cancelled')], default='DRAFT', db_index=True)`.
- `notes`: `TextField(blank=True)`.
- **Mathematical Business Logic**:
  - `calculate_gross_profit() -> Decimal`:
    $$\text{Gross Profit} = \text{Client Revenue} - \text{Supplier Cost}$$
  - `calculate_profit_margin() -> Decimal`:
    $$\text{Profit Margin \%} = \frac{\text{Client Revenue} - \text{Supplier Cost}}{\text{Client Revenue}} \times 100$$
    *Zero-Division Guard*: If `client_revenue <= Decimal('0.00')`, returns `Decimal('0.00')`. Result rounded to 2 decimal places.
  - `@property is_profitable -> bool`: `calculate_gross_profit() > 0`.
  - `@property is_loss_making -> bool`: `calculate_gross_profit() < 0`.

---

### 2.5. Site Custody Liquidation (تصفية العهدة)
1. **`SiteCustodyFloat`**:
   - `float_number`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `CST-2026-015`).
   - `custodian`: `ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='custody_floats')`.
   - `project`: `ForeignKey('finance.Project', on_delete=models.PROTECT, related_name='custody_floats')`.
   - `site`: `ForeignKey('finance.Site', on_delete=models.PROTECT, related_name='custody_floats')`.
   - `advance_amount`: `DecimalField(max_digits=12, decimal_places=2)` (e.g. 50,000.00 EGP).
   - `advance_date`: `DateField()`.
   - `currency`: `CharField(max_length=3, choices=[('EGP', 'Egyptian Pound'), ('USD', 'US Dollar')], default='EGP')`.
   - `status`: `CharField(max_length=25, choices=[('ACTIVE', 'Active / Disbursed'), ('PENDING_LIQUIDATION', 'Pending Liquidation Audit'), ('LIQUIDATED', 'Fully Liquidated & Reconciled'), ('CLOSED', 'Closed')], default='ACTIVE', db_index=True)`.
   - `notes`: `TextField(blank=True)`.
   - *Methods*:
     - `total_liquidated() -> Decimal`: Sum of approved/audited expenses from all associated liquidations.
     - `remaining_balance() -> Decimal`: `advance_amount - total_liquidated()`.

2. **`CustodyLiquidation`**:
   - `liquidation_number`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `LIQ-2026-088`).
   - `custody_float`: `ForeignKey('finance.SiteCustodyFloat', on_delete=models.PROTECT, related_name='liquidations')`.
   - `liquidation_date`: `DateField()`.
   - `status`: `CharField(max_length=20, choices=[('DRAFT', 'Draft'), ('SUBMITTED', 'Submitted by Custodian'), ('AUDITED', 'Audited by Finance'), ('APPROVED', 'Approved'), ('REJECTED', 'Rejected')], default='DRAFT', db_index=True)`.
   - `notes`: `TextField(blank=True)`.
   - **Reconciliation & Classification Methods**:
     - `calculate_total_opex() -> Decimal`:
       $$\sum \text{line.amount} \quad \forall \text{ line where } \text{expense\_type} = \text{OPEX}$$
     - `calculate_total_g_and_a() -> Decimal`:
       $$\sum \text{line.amount} \quad \forall \text{ line where } \text{expense\_type} = \text{G\_AND\_A}$$
     - `calculate_total_expenses() -> Decimal`:
       $$\text{Total Expenses} = \text{calculate\_total\_opex()} + \text{calculate\_total\_g\_and\_a()}$$
     - `calculate_settlement_balance() -> Decimal`:
       $$\text{Settlement Balance} = \text{custody\_float.advance\_amount} - \text{calculate\_total\_expenses()}$$
       - If $\text{Balance} > 0$: Cash surplus returned by custodian to treasury.
       - If $\text{Balance} < 0$: Deficit / overspend; company owes custodian reimbursement.

3. **`CustodyExpenseLine`**:
   - `liquidation`: `ForeignKey('finance.CustodyLiquidation', on_delete=models.CASCADE, related_name='expense_lines')`.
   - `expense_date`: `DateField()`.
   - `expense_type`: `CharField(max_length=10, choices=[('OPEX', 'Operating Expense (مصروفات تشغيلية)'), ('G_AND_A', 'General & Administrative (مصروفات إدارية)')], db_index=True)`.
   - `expense_category`: `CharField(max_length=35, choices=[('RIG_FUEL_LUBRICANTS', 'Rig Generator Fuel & Lubricants'), ('EQUIPMENT_REPAIR', 'Emergency Field Equipment Repair'), ('LOCAL_TRANSPORT_TOLLS', 'Desert Transit Road Tolls & Escort'), ('CREW_MEALS_CATERING', 'Site Crew Meals & Field Catering'), ('SITE_PPE_SAFETY', 'Emergency Rig Site PPE & Safety Supplies'), ('WELLSITE_CONSUMABLES', 'Wellsite Consumables & Minor Hardware'), ('OFFICE_SUPPLIES', 'Site Office Supplies & Stationery'), ('COMMUNICATIONS', 'Field Satellite/Mobile Communication Cards'), ('SUPERVISOR_TRAVEL', 'Field Supervisor Travel & Lodging'), ('GOVERNMENT_PERMITS', 'Local Concession Permits & Stamping'), ('MISC_ADMIN', 'Miscellaneous Site Administration')])`.
   - `description`: `CharField(max_length=255)`.
   - `receipt_number`: `CharField(max_length=100)` (tax invoice / cash receipt number).
   - `vendor_name`: `CharField(max_length=150)`.
   - `amount`: `DecimalField(max_digits=12, decimal_places=2)`.
   - `receipt_attachment`: `FileField(upload_to='custody_receipts/', blank=True, null=True)`.

---

### 2.6. Third-Party Pass-Through Supply (Drop-Ship)
**`PassThroughSupply`**:
- `transaction_number`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `PTS-2026-004`).
- `supplier`: `ForeignKey('finance.Supplier', on_delete=models.PROTECT, related_name='pass_through_supplies')`.
- `client`: `ForeignKey('finance.Client', on_delete=models.PROTECT, related_name='pass_through_supplies')`.
- `project`: `ForeignKey('finance.Project', on_delete=models.PROTECT, related_name='pass_through_supplies')`.
- `site`: `ForeignKey('finance.Site', on_delete=models.PROTECT, related_name='pass_through_supplies')`.
- `inventory_item`: `ForeignKey('inventory_supplies.InventoryItem', on_delete=models.SET_NULL, null=True, blank=True, related_name='pass_through_records')`. Reference to catalog SKU specification without physical inventory interaction.
- `item_description`: `CharField(max_length=255)`.
- `quantity`: `DecimalField(max_digits=12, decimal_places=2, default=Decimal('1.00'))`.
- `unit_of_measure`: `CharField(max_length=50, default='PIECE')`.
- `supplier_unit_cost`: `DecimalField(max_digits=14, decimal_places=2)`.
- `supplier_total_cost`: `DecimalField(max_digits=14, decimal_places=2)`.
- `client_unit_price`: `DecimalField(max_digits=14, decimal_places=2)`.
- `client_total_price`: `DecimalField(max_digits=14, decimal_places=2)`.
- `supplier_po_reference`: `CharField(max_length=100, blank=True)`.
- `client_delivery_ticket`: `CharField(max_length=100, blank=True)`.
- `delivery_date`: `DateField()`.
- `status`: `CharField(max_length=25, choices=[('DRAFT', 'Draft'), ('ORDERED_WITH_SUPPLIER', 'Ordered with Supplier'), ('IN_TRANSIT_DIRECT', 'In Direct Transit to Site'), ('DELIVERED_TO_SITE', 'Delivered & Accepted at Site'), ('BILLED_TO_CLIENT', 'Billed to Client'), ('CANCELLED', 'Cancelled')], default='DRAFT', db_index=True)`.
- `notes`: `TextField(blank=True)`.
- **Profitability Logic**:
  - `calculate_gross_profit() -> Decimal`: `client_total_price - supplier_total_cost`.
  - `calculate_profit_margin() -> Decimal`:
    $$\text{Margin \%} = \frac{\text{client\_total\_price} - \text{supplier\_total\_cost}}{\text{client\_total\_price}} \times 100$$
    (returns `Decimal('0.00')` if `client_total_price <= 0`).
- **Physical Warehouse Neutrality Invariant**:
  - This transaction represents goods shipped directly from supplier to rig site.
  - Under NO circumstances does this model invoke `StockMovement.apply_movement()`.
  - `WarehouseStock.quantity_on_hand` at all branches remains strictly unaffected.

---

### 2.7. Contract Line-Item Scope Verification Engine
1. **`ContractSchedule`**:
   - `schedule_number`: `CharField(max_length=50, unique=True, db_index=True)` (e.g. `SCH-2026-GUPCO-01`).
   - `contract_reference`: `CharField(max_length=100)` (e.g. `CTR-GUPCO-DRL-2026`).
   - `client`: `ForeignKey('finance.Client', on_delete=models.PROTECT, related_name='contract_schedules')`.
   - `project`: `ForeignKey('finance.Project', on_delete=models.SET_NULL, null=True, blank=True, related_name='contract_schedules')`.
   - `title`: `CharField(max_length=200)` (e.g. "Master Drilling Tubular & Flowline Rate Schedule").
   - `start_date`: `DateField()`.
   - `end_date`: `DateField()`.
   - `ceiling_budget_usd`: `DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)`.
   - `is_active`: `BooleanField(default=True, db_index=True)`.
   - *Inherits*: `TimeStampedModel`, `AuditModel`.

2. **`ContractScheduleItem`**:
   - `schedule`: `ForeignKey('finance.ContractSchedule', on_delete=models.CASCADE, related_name='line_items')`.
   - `item_code`: `CharField(max_length=100, db_index=True)` (e.g. `TOOL-DP-500`, `SRV-PER-KM`, `PART-VLV-10K`).
   - `description`: `CharField(max_length=255)`.
   - `service_category`: `CharField(max_length=30, choices=[('DRILLING_TOOL', 'Downhole Drilling Tubular Rental'), ('EQUIPMENT_RENTAL', 'Handling & Surface Equipment Rental'), ('SPARE_PARTS', 'Warehouse Spare Parts / Consumables'), ('PER_KM_TRANSPORT', 'Overland Per-KM Heavy Haulage'), ('MANPOWER_SUPPLY', 'Specialized Rig Crew Manpower'), ('PASS_THROUGH_SUPPLY', 'Drop-Ship Pass-Through Supply'), ('OTHER', 'Standby & Technical Services')])`.
   - `agreed_unit_rate`: `DecimalField(max_digits=14, decimal_places=2)`.
   - `max_authorized_quantity`: `DecimalField(max_digits=12, decimal_places=2)`.
   - `consumed_quantity`: `DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))`.
   - `unit_of_measure`: `CharField(max_length=50, default='DAY')`.
   - `is_active`: `BooleanField(default=True, db_index=True)`.
   - *Properties*:
     - `remaining_quantity -> Decimal`: `max(Decimal('0.00'), max_authorized_quantity - consumed_quantity)`.
     - `is_exhausted -> bool`: `consumed_quantity >= max_authorized_quantity`.

3. **`ScopeValidationResult` Data Class**:
   ```python
   @dataclass
   class ScopeValidationResult:
       is_in_scope: bool
       status_code: str  # IN_SCOPE, SCHEDULE_EXPIRED, OUT_OF_SCOPE_UNLISTED, OUT_OF_SCOPE_INACTIVE, QUANTITY_EXCEEDED, RATE_MISMATCH
       message: str
       schedule_item: Optional[ContractScheduleItem] = None
       authorized_rate: Optional[Decimal] = None
       available_quantity: Optional[Decimal] = None
   ```

4. **Validation Logic Algorithm (`validate_service_request`)**:
   ```python
   def validate_service_request(self, item_code, requested_quantity, proposed_rate=None, as_of_date=None) -> ScopeValidationResult:
       # Step 1: Check Schedule Active Status and Effective Dates
       if not self.is_active:
           return ScopeValidationResult(False, 'SCHEDULE_EXPIRED', f"Contract schedule {self.schedule_number} is inactive.")
       if as_of_date is not None:
           if as_of_date < self.start_date or as_of_date > self.end_date:
               return ScopeValidationResult(False, 'SCHEDULE_EXPIRED', f"Date {as_of_date} falls outside schedule term ({self.start_date} to {self.end_date}).")

       # Step 2: Check Item Listed in Schedule
       try:
           item = self.line_items.get(item_code=item_code)
       except ContractScheduleItem.DoesNotExist:
           return ScopeValidationResult(False, 'OUT_OF_SCOPE_UNLISTED', f"Item code '{item_code}' is not listed in schedule {self.schedule_number}.")

       # Step 3: Check Item Active Status
       if not item.is_active:
           return ScopeValidationResult(False, 'OUT_OF_SCOPE_INACTIVE', f"Schedule line item '{item_code}' is inactive/suspended.", schedule_item=item)

       # Step 4: Check Quantity Cap
       if item.consumed_quantity + requested_quantity > item.max_authorized_quantity:
           available = item.remaining_quantity
           return ScopeValidationResult(False, 'QUANTITY_EXCEEDED', f"Requested quantity {requested_quantity} exceeds remaining authorized cap ({available}).", schedule_item=item, available_quantity=available, authorized_rate=item.agreed_unit_rate)

       # Step 5: Check Rate Compatibility
       if proposed_rate is not None and proposed_rate != item.agreed_unit_rate:
           return ScopeValidationResult(False, 'RATE_MISMATCH', f"Proposed rate {proposed_rate} does not match contract rate {item.agreed_unit_rate}.", schedule_item=item, authorized_rate=item.agreed_unit_rate, available_quantity=item.remaining_quantity)

       # Step 6: Success
       return ScopeValidationResult(True, 'IN_SCOPE', f"Item '{item_code}' is fully authorized and in-scope.", schedule_item=item, authorized_rate=item.agreed_unit_rate, available_quantity=item.remaining_quantity)
   ```

---

## 3. Workflow State Transitions

### 3.1. Client Invoicing Workflow
```
[DRAFT] ───(Submit)───> [SUBMITTED] ───(Client Approval)───> [APPROVED]
   │                         │                                  │
   │ (Cancel)                │ (Reject/Cancel)                  ├──(Partial Pay)──> [PARTIALLY_PAID]
   ▼                         ▼                                  │                        │
[CANCELLED]               [CANCELLED]                           └──(Full Pay)────► [PAID] ◄──┘
```

### 3.2. Supplier Accounts Payable Workflow
```
[DRAFT] ───(Finance Review)───> [APPROVED] ───(Treasury Settlement)───> [PAID]
   │                               │
   └──(Cancel)─────────────────────┴──> [CANCELLED]
```

### 3.3. Site Custody Float Workflow
```
[ACTIVE] (Cash Disbursed to Engineer)
   │
   ▼
[PENDING_LIQUIDATION] (Expenses Submitted with Receipts)
   │
   ├─► [AUDITED] (Finance Verification)
   │      │
   │      ▼
   │   [APPROVED] ───(Surplus Returned / Deficit Reimbursed)───> [LIQUIDATED] ───> [CLOSED]
   │
   └─► [REJECTED] (Returned to Custodian for Correction)
```

### 3.4. Pass-Through Drop-Ship Workflow
```
[DRAFT] ───(Issue PO)───> [ORDERED_WITH_SUPPLIER] ───(Carrier Dispatched)───> [IN_TRANSIT_DIRECT]
                                                                                      │
[BILLED_TO_CLIENT] ◄───(Generate Invoice)─── [DELIVERED_TO_SITE] ◄───(Site Receiving Eng)──┘
```

---

## 4. Integration Touchpoints with Existing ERP Apps

1. **`apps.core`**:
   - Master Branches (`Branch`): Linked via `Project.branch`.
   - Audit Models (`TimeStampedModel`, `AuditModel`): Base class for all 13 finance models providing `created_at`, `updated_at`, `created_by`, and `updated_by`.
   - Administration (`BaseAuditAdmin`): Auto-injects `request.user` into audit fields during admin creates and updates.

2. **`apps.drilling_rentals`**:
   - `ClientInvoice` line items (`EQUIPMENT_RENTAL`) reference active `RentalContract` terms.
   - Rental days and total fees derived from `RentalContract.calculate_total_rental_cost()`.
   - Scope engine verifies `TOOL-*` rental codes against authorized contract tubular schedules.

3. **`apps.inventory_supplies`**:
   - `PassThroughSupply.inventory_item` optionally links to `InventoryItem` for item master catalog identification and specification matching.
   - **Critical Invariant**: Pass-through supply drop-ships directly to wellhead sites and NEVER generates `StockMovement` entries or mutates `WarehouseStock.quantity_on_hand`.

4. **`apps.logistics_freight`**:
   - `TripTicket` optionally links to `DispatchManifest` for overland transit tracking.
   - Calculates overland heavy transport and liquid cargo hauling bills: $\text{distance\_km} \times \text{rate\_per\_km} + \text{base\_trip\_charge}$.
