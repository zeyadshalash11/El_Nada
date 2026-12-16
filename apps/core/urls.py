"""
URL routing configuration for apps.core.
Includes Operations & Master Data standalone frontend routes under /operations/.
"""
from django.urls import path
from django.views.generic import RedirectView

from .views import (
    DashboardView,
    OperationsDataEntryView,
    htmx_stats_partial,
    switch_branch,
    universal_search,
    # Contracts & Rate Schedules CRUD
    ContractScheduleListView,
    ContractScheduleCreateView,
    ContractScheduleUpdateView,
    ContractScheduleDeleteView,
    ContractScheduleItemCreateView,
    ContractScheduleItemUpdateView,
    ContractScheduleItemDeleteView,
    # Suppliers & Vendors CRUD
    SupplierListView,
    SupplierCreateView,
    SupplierUpdateView,
    SupplierDeleteView,
    # Drivers & Heavy Fleet CRUD
    DriverFleetListView,
    DriverCreateView,
    DriverUpdateView,
    DriverDeleteView,
    VehicleCreateView,
    VehicleUpdateView,
    VehicleDeleteView,
    # Petroleum Clients / Operators CRUD
    ClientListView,
    ClientCreateView,
    ClientUpdateView,
    ClientDeleteView,
    # Field Concessions & Rigs / Sites CRUD
    SiteListView,
    SiteCreateView,
    SiteUpdateView,
    SiteDeleteView,
    # Petroleum Client Projects Master Data CRUD
    ProjectListView,
    ProjectCreateView,
    ProjectUpdateView,
    ProjectDeleteView,
)

app_name = 'core'

urlpatterns = [
    # Dashboard and global utilities
    path('', DashboardView.as_view(), name='dashboard'),
    path('htmx/stats/', htmx_stats_partial, name='htmx_stats'),
    path('switch-branch/<int:pk>/', switch_branch, name='switch_branch'),
    path('core/switch-branch/<int:pk>/', switch_branch, name='switch_branch_core_alias'),
    path('search/', universal_search, name='universal_search'),
    path('core/search/', universal_search, name='universal_search_core_alias'),

    # Master Data Entry Hub (Backward-Compatible Overview)
    path('operations/data-entry/', OperationsDataEntryView.as_view(), name='operations_data_entry'),

    # 1. Contracts & Rate Schedules
    path('operations/contracts/', ContractScheduleListView.as_view(), name='operations_contracts'),
    path('operations/contracts/', ContractScheduleListView.as_view(), name='contract_list'),
    path('operations/contracts/create/', ContractScheduleCreateView.as_view(), name='operations_contract_create'),
    path('operations/contracts/create/', ContractScheduleCreateView.as_view(), name='contract_create'),
    path('operations/contracts/<int:pk>/edit/', ContractScheduleUpdateView.as_view(), name='operations_contract_edit'),
    path('operations/contracts/<int:pk>/edit/', ContractScheduleUpdateView.as_view(), name='contract_edit'),
    path('operations/contracts/<int:pk>/delete/', ContractScheduleDeleteView.as_view(), name='operations_contract_delete'),
    path('operations/contracts/<int:pk>/delete/', ContractScheduleDeleteView.as_view(), name='contract_delete'),
    path('operations/contracts/<int:contract_pk>/items/create/', ContractScheduleItemCreateView.as_view(), name='operations_contract_item_create'),
    path('operations/contracts/<int:contract_pk>/items/create/', ContractScheduleItemCreateView.as_view(), name='contract_item_create'),
    path('operations/contracts/items/<int:pk>/edit/', ContractScheduleItemUpdateView.as_view(), name='operations_contract_item_edit'),
    path('operations/contracts/items/<int:pk>/edit/', ContractScheduleItemUpdateView.as_view(), name='contract_item_edit'),
    path('operations/contracts/items/<int:pk>/delete/', ContractScheduleItemDeleteView.as_view(), name='operations_contract_item_delete'),
    path('operations/contracts/items/<int:pk>/delete/', ContractScheduleItemDeleteView.as_view(), name='contract_item_delete'),

    # 2. Suppliers & Vendors
    path('operations/suppliers/', SupplierListView.as_view(), name='operations_suppliers'),
    path('operations/suppliers/', SupplierListView.as_view(), name='supplier_list'),
    path('operations/suppliers/create/', SupplierCreateView.as_view(), name='operations_supplier_create'),
    path('operations/suppliers/create/', SupplierCreateView.as_view(), name='supplier_create'),
    path('operations/suppliers/<int:pk>/edit/', SupplierUpdateView.as_view(), name='operations_supplier_edit'),
    path('operations/suppliers/<int:pk>/edit/', SupplierUpdateView.as_view(), name='supplier_edit'),
    path('operations/suppliers/<int:pk>/delete/', SupplierDeleteView.as_view(), name='operations_supplier_delete'),
    path('operations/suppliers/<int:pk>/delete/', SupplierDeleteView.as_view(), name='supplier_delete'),

    # 3. Drivers & Heavy Fleet
    path('operations/drivers/', DriverFleetListView.as_view(), name='operations_drivers'),
    path('operations/drivers/', DriverFleetListView.as_view(), name='driver_list'),
    path('operations/drivers/create/', DriverCreateView.as_view(), name='operations_driver_create'),
    path('operations/drivers/create/', DriverCreateView.as_view(), name='driver_create'),
    path('operations/drivers/<int:pk>/edit/', DriverUpdateView.as_view(), name='operations_driver_edit'),
    path('operations/drivers/<int:pk>/edit/', DriverUpdateView.as_view(), name='driver_edit'),
    path('operations/drivers/<int:pk>/delete/', DriverDeleteView.as_view(), name='operations_driver_delete'),
    path('operations/drivers/<int:pk>/delete/', DriverDeleteView.as_view(), name='driver_delete'),
    path('operations/vehicles/', RedirectView.as_view(url='/operations/drivers/?tab=vehicles', permanent=False), name='operations_vehicles'),
    path('operations/vehicles/', RedirectView.as_view(url='/operations/drivers/?tab=vehicles', permanent=False), name='vehicle_list'),
    path('operations/vehicles/create/', VehicleCreateView.as_view(), name='operations_vehicle_create'),
    path('operations/vehicles/create/', VehicleCreateView.as_view(), name='vehicle_create'),
    path('operations/vehicles/<int:pk>/edit/', VehicleUpdateView.as_view(), name='operations_vehicle_edit'),
    path('operations/vehicles/<int:pk>/edit/', VehicleUpdateView.as_view(), name='vehicle_edit'),
    path('operations/vehicles/<int:pk>/delete/', VehicleDeleteView.as_view(), name='operations_vehicle_delete'),
    path('operations/vehicles/<int:pk>/delete/', VehicleDeleteView.as_view(), name='vehicle_delete'),

    # 4. Petroleum Operators / Clients
    path('operations/clients/', ClientListView.as_view(), name='operations_clients'),
    path('operations/clients/', ClientListView.as_view(), name='client_list'),
    path('operations/clients/create/', ClientCreateView.as_view(), name='operations_client_create'),
    path('operations/clients/create/', ClientCreateView.as_view(), name='client_create'),
    path('operations/clients/<int:pk>/edit/', ClientUpdateView.as_view(), name='operations_client_edit'),
    path('operations/clients/<int:pk>/edit/', ClientUpdateView.as_view(), name='client_edit'),
    path('operations/clients/<int:pk>/delete/', ClientDeleteView.as_view(), name='operations_client_delete'),
    path('operations/clients/<int:pk>/delete/', ClientDeleteView.as_view(), name='client_delete'),

    # 5. Field Concessions & Rigs / Sites
    path('operations/sites/', SiteListView.as_view(), name='operations_sites'),
    path('operations/sites/', SiteListView.as_view(), name='site_list'),
    path('operations/sites/create/', SiteCreateView.as_view(), name='operations_site_create'),
    path('operations/sites/create/', SiteCreateView.as_view(), name='site_create'),
    path('operations/sites/<int:pk>/edit/', SiteUpdateView.as_view(), name='operations_site_edit'),
    path('operations/sites/<int:pk>/edit/', SiteUpdateView.as_view(), name='site_edit'),
    path('operations/sites/<int:pk>/delete/', SiteDeleteView.as_view(), name='operations_site_delete'),
    path('operations/sites/<int:pk>/delete/', SiteDeleteView.as_view(), name='site_delete'),

    # 6. Petroleum Client Projects Master Data
    path('operations/projects/', ProjectListView.as_view(), name='operations_projects'),
    path('operations/projects/', ProjectListView.as_view(), name='project_list'),
    path('operations/projects/create/', ProjectCreateView.as_view(), name='operations_project_create'),
    path('operations/projects/create/', ProjectCreateView.as_view(), name='project_create'),
    path('operations/projects/<int:pk>/edit/', ProjectUpdateView.as_view(), name='operations_project_edit'),
    path('operations/projects/<int:pk>/edit/', ProjectUpdateView.as_view(), name='project_edit'),
    path('operations/projects/<int:pk>/delete/', ProjectDeleteView.as_view(), name='operations_project_delete'),
    path('operations/projects/<int:pk>/delete/', ProjectDeleteView.as_view(), name='project_delete'),
]

