# Project: Al Nada Oil Services ERP — Financial Management Domain

## Architecture
- **Application Label**: `apps.finance` (Config: `apps.finance.apps.FinanceConfig`).
- **Domain Boundaries**:
  - `apps.finance` is the commercial, invoicing, vendor AP, custody float, and contract scope verification layer.
  - Integrates with `apps.core` via `Branch`, `AuditModel`, `TimeStampedModel`, and `BaseAuditAdmin`.
  - Integrates with `apps.drilling_rentals` via rental contract billing (`RentalContract.calculate_total_rental_cost`).
  - Integrates with `apps.inventory_supplies` via catalog SKU references (`InventoryItem`), while maintaining complete physical stock isolation for pass-through supplies.
  - Integrates with `apps.logistics_freight` via manifests and overland transit trip tickets (`DispatchManifest`).
- **Technical Specification Document**: `docs/financial_management_architecture.md`.

## Code Layout
```
apps/finance/
├── __init__.py
├── apps.py
├── admin.py
├── models.py
├── urls.py
├── views.py
├── tests.py
└── migrations/
    ├── __init__.py
    └── 0001_initial.py
docs/
└── financial_management_architecture.md
templates/
└── base.html (Sidebar navigation integration)
```

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Architecture & Spec Document | Technical architecture specification covering models, workflows, state transitions, integration points | M1 | Survey / R1 |
| 2 | App Configuration & Settings | Register `apps.finance` in `config/settings/base.py` and `config/urls.py` | M1 | Survey / R1 |
| 3 | Commercial Master Entities | `Client`, `Project`, `Site`, `Supplier` models | M1 | Survey / R2 |
| 4 | Client Billing (6 Streams) | `ClientInvoice` and `InvoiceLineItem` supporting timesheets, trip tickets, per-KM transport, rentals, manpower, spare parts | M1 | Survey / R2 |
| 5 | Operational Activity Ingestion | `TimesheetEntry` and `TripTicket` models with rate/km calculations | M1 | Survey / R2 |
| 6 | Supplier Accounts Payable | `SupplierBill` and `SupplierBillLineItem` | M1 | Survey / R2 |
| 7 | Back-to-Back Profitability | `BackToBackDeal` with `calculate_gross_profit()` and `calculate_profit_margin()` (zero division safe) | M1 | Survey / R2 |
| 8 | Site Custody Liquidation | `SiteCustodyFloat`, `CustodyLiquidation`, `CustodyExpenseLine` with OpEx vs G&A separation & reconciliation | M1 | Survey / R2 |
| 9 | Third-Party Pass-Through Supply | `PassThroughSupply` drop-ship directly to client site with zero warehouse stock increment | M1 | Survey / R3 |
| 10 | Contract Scope Verification | `ContractSchedule`, `ContractScheduleItem`, and `validate_service_request()` engine | M1 | Survey / R4 |
| 11 | Django Admin & Inlines | `BaseAuditAdmin` registration, audit tracking, inlines, and status badges | M1 | Survey / R2 |
| 12 | Django Migrations | Clean migration `0001_initial.py` applied without errors | M1 | Survey / R2 |
| 13 | Sidebar Navigation Integration | Section in `templates/base.html` adhering to design palette (`#253D4A`, `#CC3333`, `#2E88C0`, `#FDCE16`) | M2 | Survey / R5 |
| 14 | Navigation Responsive UX | Alpine.js collapse (`sidebarOpen`) and mobile drawer (`mobileSidebarOpen`) support | M2 | Survey / R5 |
| 15 | Automated Finance Test Suite | Django `TestCase` testing all models, calculations, validations, invariants, and edge cases | M3 | Survey / AC |
| 16 | Non-Regression Suite Verification | Ensure all 101 existing tests pass cleanly (`manage.py test apps`) | M3 | Survey / AC |
| 17 | Adversarial Hardening & Audit | Challenger tests and forensic integrity audit verification | M3 | Survey / AC |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M1 | Data Models, Business Logic & Spec | Features 1-12: Architecture spec, `apps.finance`, commercial entities, client billing, supplier AP, back-to-back deals, custody liquidation, pass-through supply, contract scope engine, admin inlines, clean migrations | None | IN_PROGRESS |
| M2 | Navigation Sidebar & UI Integration | Features 13-14: Navigation sidebar block in `templates/base.html`, brand color palette, Lucide icons, responsive Alpine.js support, URL routing | M1 | PLANNED |
| M3 | Comprehensive E2E Testing & Hardening | Features 15-17: Comprehensive automated tests in `apps/finance/tests.py`, zero regressions on 101 baseline tests, adversarial challenge, forensic integrity audit | M1, M2 | PLANNED |
