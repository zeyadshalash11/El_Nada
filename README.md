# Nada ERP (`nada_erp`)
## Enterprise Real Estate & Contracting Platform

A modular, multi-branch ERP architecture engineered with **Django 5.x**, **PostgreSQL** (with dynamic SQLite fallback via `python-decouple` for zero-friction local development), **Django Templates**, **Tailwind CSS**, **HTMX**, **Alpine.js**, and **Lucide Icons**.

Styled with an **Eye-Comfort Modern FinTech Theme** (`bg-slate-50`, crisp `border-slate-200`, deep slate navy `#0F172A`, and semantic status pills).

---

## 🏛 System Architecture & Modular Layout

```
El_Nada/
├── config/                         # Core project configuration
│   ├── settings/
│   │   ├── __init__.py
│   │   ├── base.py                 # Core settings, custom User model, apps, DB router
│   │   ├── development.py          # Local dev overrides (DEBUG=True)
│   │   └── production.py           # Production security, SSL, HSTS, headers
│   ├── asgi.py
│   ├── wsgi.py
│   └── urls.py                     # Admin, auth routes, dashboard, static & media
├── apps/
│   ├── accounts/                   # Authentication & Role-Based Access Control
│   │   ├── models.py               # Custom User (email, phone, role, branch FK)
│   │   ├── forms.py                # CustomUserCreationForm, CustomUserChangeForm, LoginForm
│   │   ├── views.py                # UserLoginView, UserLogoutView
│   │   ├── urls.py                 # /accounts/login/, /accounts/logout/
│   │   └── admin.py                # CustomUserAdmin with role/branch fieldsets
│   ├── core/                       # Organization & Core Platform
│   │   ├── models.py               # Branch, TimeStampedModel, AuditModel, BranchAwareModel
│   │   ├── admin.py                # BranchAdmin with audit tracking & site headers
│   │   ├── views.py                # DashboardView (LoginRequired) & HTMX stats endpoint
│   │   ├── seeder.py               # Master database seeder logic
│   │   └── management/commands/seed_data.py
│   ├── real_estate/                # Property portfolio, units, sales & installments
│   │   ├── models.py               # Project, Building, Unit, UnitBooking, Installment
│   │   └── admin.py                # BuildingInline, UnitInline, InstallmentInline
│   ├── contracting/                # Subcontractors, BOQ work items, and extracts
│   │   ├── models.py               # Contractor, WorkItem, ContractorExtract
│   │   └── admin.py                # Extract valuation, retention % & approvals
│   ├── treasury/                   # Multi-safe drawers, banks, vouchers & cheques
│   │   ├── models.py               # CashAccount, BankAccount, PaymentVoucher, Cheque
│   │   └── admin.py                # Safe/Bank routing, voucher audit, cheque portfolio
│   └── procurement/                # Materials vendors & invoice settlements
│       ├── models.py               # Supplier, PurchaseInvoice
│       └── admin.py                # Invoice tracking, payment status badges & actions
├── templates/
│   ├── base.html                   # Eye-Comfort FinTech layout, collapsible sidebar, Cmd+K modal
│   ├── dashboard.html              # Executive 4-KPI Dashboard & operational feeds
│   ├── home.html                   # Dashboard alias
│   ├── partials/kpi_cards.html     # HTMX dynamic live reload card fragment
│   ├── auth/login.html             # Centered eye-comfort login page
│   └── admin/base_site.html        # Custom-branded Django admin portal header
├── static/css/custom_admin.css     # Clean enterprise theme for Django admin
├── seed_data.py                    # Standalone executable seeder script
├── manage.py
├── requirements.txt
├── .env.example & .env
└── README.md
```

---

## 🎨 UI/UX & Design Architecture (Eye-Comfort Modern FinTech Theme)

- **Canvas & Background**: Glare-free soft slate gray (`bg-slate-50` / `#F8FAFC`).
- **Cards & Surfaces**: Crisp solid white (`bg-white` / `#FFFFFF`) with subtle slate borders (`border-slate-200` / `#E2E8F0`).
- **Typography**: Deep charcoal (`text-slate-900` / `#0F172A`) for high contrast readability; muted slate (`text-slate-500`) for labels.
- **Primary Actions**: Calming deep slate navy (`bg-slate-900 text-white hover:bg-slate-800`).
- **Semantic Badges**:
  - **Paid / Cash In**: Muted Emerald (`text-emerald-700 bg-emerald-50 border border-emerald-200`).
  - **Pending / In Review**: Warm Amber (`text-amber-700 bg-amber-50 border border-amber-200`).
  - **Overdue / Alerts**: Muted Rose (`text-rose-700 bg-rose-50 border border-rose-200`).
- **Interactive UI**:
  - Persistent left sidebar with collapse/expand toggle and section navigation.
  - Sticky top bar with `Cmd + K` search dialog, active branch dropdown, and user menu.
  - Alpine.js dropdowns and Lucide SVG icons.

---

## ⚡ Quick Start

### 1. Environment Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Environment Configuration
Copy the sample environment file:
```bash
cp .env.example .env
```
Default `.env`:
```ini
SECRET_KEY=django-insecure-nada-erp-dev-key-7f49c0638b97dfa1928420e6a4ec7c2b
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1,0.0.0.0
DATABASE_URL=sqlite:///db.sqlite3
TIME_ZONE=Africa/Cairo
LANGUAGE_CODE=en-us
```
> For PostgreSQL, configure `DATABASE_URL` as:
> `DATABASE_URL=postgres://nada_user:nada_password@localhost:5432/nada_erp`

### 3. Run Migrations & Seed Data
```bash
python manage.py migrate
python manage.py seed_data
```
*(Or run `python seed_data.py` directly)*

### 4. Run Development Server
```bash
python manage.py runserver
```

- **Executive Dashboard**: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **Sign In Page**: [http://127.0.0.1:8000/accounts/login/](http://127.0.0.1:8000/accounts/login/)
- **Django Admin Console**: [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)

---

## 🔑 Default Credentials & Seeded Entities

- **Admin Username**: `admin`
- **Admin Password**: `admin123`
- **Role**: `ADMIN` (System Administrator)
- **Pre-populated Entities**:
  - **Branch**: `CAI-HQ` (Cairo Headquarters, New Cairo)
  - **Project**: `PRJ-001` (*Nada Heights Residence*, New Administrative Capital)
    - Building: `BLD-01` (Tower Alpha)
    - 5 Sample Units:
      - `U-101`: Floor 1, Apartment, 145 sqm, 3,200,000 EGP (`SOLD`)
      - `U-102`: Floor 1, Apartment, 165 sqm, 3,900,000 EGP (`RESERVED`)
      - `U-201`: Floor 2, Apartment, 150 sqm, 3,600,000 EGP (`AVAILABLE`)
      - `COMM-01`: Floor 0, Commercial, 85 sqm, 5,500,000 EGP (`AVAILABLE`)
      - `V-01`: Floor 0, Villa, 360 sqm, 12,000,000 EGP (`AVAILABLE`)
    - 1 Active Booking: Client Eng. Ahmed Mansour with scheduled installments (including paid down payment and overdue monthly installment for KPI tracking).
  - **Contractors (2)**:
    - *Al-Ahram Foundation Contracting Co.* (Balance: 1,250,000 EGP)
    - *Modern Steel & Concrete Works Ltd.* (Balance: 850,000 EGP)
    - Work Items: Reinforced Concrete (`CONC-01`), Plastering (`PLAST-01`)
    - 2 Contractor Extracts: Draft & Approved pending valuations
  - **Treasury (1 Safe + 1 Bank)**:
    - `SAFE-HQ-01`: Main Office Safe (450,000.00 EGP)
    - `CIB Corporate Account`: (3,500,000.00 EGP)
    - Receipt Voucher & Receivable Cheque
  - **Procurement**:
    - *Suez Cement & Building Materials Co.* with pending purchase invoice (`INV-SZ-2026-88`)

---

## 🧪 Testing

Run test suite:
```bash
python manage.py test apps
```
