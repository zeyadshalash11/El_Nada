"""
URL Routing Configuration for apps.finance.
Defines standalone frontend CRUD routes for all 8 Financial Management service streams
under Al Nada ERP (nada_erp).

Namespace: 'finance' (included via config/urls.py: path('finance/', include('apps.finance.urls', namespace='finance')))
"""

from django.urls import path

from .views import (
    FinanceDashboardView,
    # Stream 1: Equipment Rental Invoicing
    EquipmentRentalListView,
    EquipmentRentalCreateView,
    EquipmentRentalUpdateView,
    EquipmentRentalDeleteView,
    # Stream 2: Manpower Supply Billing
    ManpowerSupplyListView,
    ManpowerSupplyCreateView,
    ManpowerSupplyUpdateView,
    ManpowerSupplyDeleteView,
    # Stream 3: Transport by Trip Billing
    TransportTripListView,
    TransportTripCreateView,
    TransportTripUpdateView,
    TransportTripDeleteView,
    TransportTripsListView,
    TransportTripsCreateView,
    TransportTripsUpdateView,
    TransportTripsDeleteView,
    # Stream 4: Liquid Hauling by KM Billing
    LiquidHaulingListView,
    LiquidHaulingCreateView,
    LiquidHaulingUpdateView,
    LiquidHaulingDeleteView,
    # Stream 5: Site Maintenance Billing
    SiteMaintenanceListView,
    SiteMaintenanceCreateView,
    SiteMaintenanceUpdateView,
    SiteMaintenanceDeleteView,
    # Stream 6: Spare Parts Drop-Ship Supply
    SparePartsDropShipListView,
    SparePartsDropShipCreateView,
    SparePartsDropShipUpdateView,
    SparePartsDropShipDeleteView,
    SparePartsListView,
    SparePartsCreateView,
    SparePartsUpdateView,
    SparePartsDeleteView,
    # Stream 7: Client Invoicing & Receivables
    ClientInvoiceListView,
    ClientInvoiceCreateView,
    ClientInvoiceUpdateView,
    ClientInvoiceDeleteView,
    ClientInvoiceItemCreateView,
    ClientInvoiceItemDeleteView,
    ClientInvoicePrintView,
    # Stream 8: Supplier Payables
    SupplierBillListView,
    SupplierBillCreateView,
    SupplierBillUpdateView,
    SupplierBillDeleteView,
    SupplierPayablesListView,
    SupplierPayablesCreateView,
    SupplierPayablesUpdateView,
    SupplierPayablesDeleteView,
    SupplierBillItemCreateView,
    SupplierBillItemDeleteView,
)

app_name = 'finance'

urlpatterns = [
    # --------------------------------------------------------------------------
    # 0. Financial Command Dashboard
    # --------------------------------------------------------------------------
    path('', FinanceDashboardView.as_view(), name='dashboard'),

    # --------------------------------------------------------------------------
    # 1. Equipment Rental Invoicing
    # --------------------------------------------------------------------------
    path('equipment-rentals/', EquipmentRentalListView.as_view(), name='equipment_rentals_list'),
    path('equipment-rentals/alt/', EquipmentRentalListView.as_view(), name='equipment_rental_list'),
    path('equipment-rentals/create/', EquipmentRentalCreateView.as_view(), name='equipment_rentals_create'),
    path('equipment-rentals/create/alt/', EquipmentRentalCreateView.as_view(), name='equipment_rental_create'),
    path('equipment-rentals/<int:pk>/edit/', EquipmentRentalUpdateView.as_view(), name='equipment_rentals_edit'),
    path('equipment-rentals/<int:pk>/edit/alt/', EquipmentRentalUpdateView.as_view(), name='equipment_rental_edit'),
    path('equipment-rentals/<int:pk>/delete/', EquipmentRentalDeleteView.as_view(), name='equipment_rentals_delete'),
    path('equipment-rentals/<int:pk>/delete/alt/', EquipmentRentalDeleteView.as_view(), name='equipment_rental_delete'),

    # --------------------------------------------------------------------------
    # 2. Manpower Supply Billing
    # --------------------------------------------------------------------------
    path('manpower-supply/', ManpowerSupplyListView.as_view(), name='manpower_supply_list'),
    path('manpower-supply/alt/', ManpowerSupplyListView.as_view(), name='manpower_timesheet_list'),
    path('manpower-supply/create/', ManpowerSupplyCreateView.as_view(), name='manpower_supply_create'),
    path('manpower-supply/create/alt/', ManpowerSupplyCreateView.as_view(), name='manpower_timesheet_create'),
    path('manpower-supply/<int:pk>/edit/', ManpowerSupplyUpdateView.as_view(), name='manpower_supply_edit'),
    path('manpower-supply/<int:pk>/edit/alt/', ManpowerSupplyUpdateView.as_view(), name='manpower_timesheet_edit'),
    path('manpower-supply/<int:pk>/delete/', ManpowerSupplyDeleteView.as_view(), name='manpower_supply_delete'),
    path('manpower-supply/<int:pk>/delete/alt/', ManpowerSupplyDeleteView.as_view(), name='manpower_timesheet_delete'),

    # --------------------------------------------------------------------------
    # 3. Transport by Trip Billing (بونات النقل)
    # --------------------------------------------------------------------------
    path('transport-trips/', TransportTripsListView.as_view(), name='transport_trips_list'),
    path('transport-trips/alt/', TransportTripsListView.as_view(), name='transport_trip_list'),
    path('transport-trips/create/', TransportTripsCreateView.as_view(), name='transport_trips_create'),
    path('transport-trips/create/alt/', TransportTripsCreateView.as_view(), name='transport_trip_create'),
    path('transport-trips/<int:pk>/edit/', TransportTripsUpdateView.as_view(), name='transport_trips_edit'),
    path('transport-trips/<int:pk>/edit/alt/', TransportTripsUpdateView.as_view(), name='transport_trip_edit'),
    path('transport-trips/<int:pk>/delete/', TransportTripsDeleteView.as_view(), name='transport_trips_delete'),
    path('transport-trips/<int:pk>/delete/alt/', TransportTripsDeleteView.as_view(), name='transport_trip_delete'),

    # --------------------------------------------------------------------------
    # 4. Liquid Hauling by KM Billing
    # --------------------------------------------------------------------------
    path('liquid-hauling/', LiquidHaulingListView.as_view(), name='liquid_hauling_list'),
    path('liquid-hauling/alt/', LiquidHaulingListView.as_view(), name='liquid_haul_list'),
    path('liquid-hauling/create/', LiquidHaulingCreateView.as_view(), name='liquid_hauling_create'),
    path('liquid-hauling/create/alt/', LiquidHaulingCreateView.as_view(), name='liquid_haul_create'),
    path('liquid-hauling/<int:pk>/edit/', LiquidHaulingUpdateView.as_view(), name='liquid_hauling_edit'),
    path('liquid-hauling/<int:pk>/edit/alt/', LiquidHaulingUpdateView.as_view(), name='liquid_haul_edit'),
    path('liquid-hauling/<int:pk>/delete/', LiquidHaulingDeleteView.as_view(), name='liquid_hauling_delete'),
    path('liquid-hauling/<int:pk>/delete/alt/', LiquidHaulingDeleteView.as_view(), name='liquid_haul_delete'),

    # --------------------------------------------------------------------------
    # 5. Site Maintenance Billing
    # --------------------------------------------------------------------------
    path('site-maintenance/', SiteMaintenanceListView.as_view(), name='site_maintenance_list'),
    path('site-maintenance/alt/', SiteMaintenanceListView.as_view(), name='site_maintenance_deal_list'),
    path('site-maintenance/create/', SiteMaintenanceCreateView.as_view(), name='site_maintenance_create'),
    path('site-maintenance/create/alt/', SiteMaintenanceCreateView.as_view(), name='site_maintenance_deal_create'),
    path('site-maintenance/<int:pk>/edit/', SiteMaintenanceUpdateView.as_view(), name='site_maintenance_edit'),
    path('site-maintenance/<int:pk>/edit/alt/', SiteMaintenanceUpdateView.as_view(), name='site_maintenance_deal_edit'),
    path('site-maintenance/<int:pk>/delete/', SiteMaintenanceDeleteView.as_view(), name='site_maintenance_delete'),
    path('site-maintenance/<int:pk>/delete/alt/', SiteMaintenanceDeleteView.as_view(), name='site_maintenance_deal_delete'),

    # --------------------------------------------------------------------------
    # 6. Spare Parts Drop-Ship Supply
    # --------------------------------------------------------------------------
    path('spare-parts/', SparePartsListView.as_view(), name='spare_parts_list'),
    path('spare-parts/alt/', SparePartsListView.as_view(), name='spare_part_list'),
    path('spare-parts/passthrough/', SparePartsListView.as_view(), name='passthrough_supply_list'),
    path('spare-parts/create/', SparePartsCreateView.as_view(), name='spare_parts_create'),
    path('spare-parts/create/alt/', SparePartsCreateView.as_view(), name='spare_part_create'),
    path('spare-parts/<int:pk>/edit/', SparePartsUpdateView.as_view(), name='spare_parts_edit'),
    path('spare-parts/<int:pk>/edit/alt/', SparePartsUpdateView.as_view(), name='spare_part_edit'),
    path('spare-parts/<int:pk>/delete/', SparePartsDeleteView.as_view(), name='spare_parts_delete'),
    path('spare-parts/<int:pk>/delete/alt/', SparePartsDeleteView.as_view(), name='spare_part_delete'),

    # --------------------------------------------------------------------------
    # 7. Client Invoicing & Receivables
    # --------------------------------------------------------------------------
    path('client-invoices/', ClientInvoiceListView.as_view(), name='client_invoices_list'),
    path('client-invoices/alt/', ClientInvoiceListView.as_view(), name='client_invoice_list'),
    path('client-invoices/create/', ClientInvoiceCreateView.as_view(), name='client_invoices_create'),
    path('client-invoices/create/alt/', ClientInvoiceCreateView.as_view(), name='client_invoice_create'),
    path('client-invoices/<int:pk>/edit/', ClientInvoiceUpdateView.as_view(), name='client_invoices_edit'),
    path('client-invoices/<int:pk>/edit/alt/', ClientInvoiceUpdateView.as_view(), name='client_invoice_edit'),
    path('client-invoices/<int:pk>/delete/', ClientInvoiceDeleteView.as_view(), name='client_invoices_delete'),
    path('client-invoices/<int:pk>/delete/alt/', ClientInvoiceDeleteView.as_view(), name='client_invoice_delete'),
    # Item sub-routes
    path('client-invoices/<int:invoice_pk>/items/create/', ClientInvoiceItemCreateView.as_view(), name='client_invoices_item_create'),
    path('client-invoices/items/<int:pk>/delete/', ClientInvoiceItemDeleteView.as_view(), name='client_invoices_item_delete'),
    # Print Invoice Route
    path('client-invoices/<int:pk>/print/', ClientInvoicePrintView.as_view(), name='client_invoice_print'),
    path('client-invoices/<int:pk>/print/alt/', ClientInvoicePrintView.as_view(), name='client_invoices_print'),

    # --------------------------------------------------------------------------
    # 8. Supplier Payables (Vendor AP)
    # --------------------------------------------------------------------------
    path('supplier-payables/', SupplierPayablesListView.as_view(), name='supplier_payables_list'),
    path('supplier-payables/alt/', SupplierPayablesListView.as_view(), name='supplier_payable_list'),
    path('supplier-payables/bills/', SupplierPayablesListView.as_view(), name='supplier_bill_list'),
    path('supplier-payables/create/', SupplierPayablesCreateView.as_view(), name='supplier_payables_create'),
    path('supplier-payables/create/alt/', SupplierPayablesCreateView.as_view(), name='supplier_payable_create'),
    path('supplier-payables/<int:pk>/edit/', SupplierPayablesUpdateView.as_view(), name='supplier_payables_edit'),
    path('supplier-payables/<int:pk>/edit/alt/', SupplierPayablesUpdateView.as_view(), name='supplier_payable_edit'),
    path('supplier-payables/<int:pk>/delete/', SupplierPayablesDeleteView.as_view(), name='supplier_payables_delete'),
    path('supplier-payables/<int:pk>/delete/alt/', SupplierPayablesDeleteView.as_view(), name='supplier_payable_delete'),
    # Item sub-routes
    path('supplier-payables/<int:bill_pk>/items/create/', SupplierBillItemCreateView.as_view(), name='supplier_payables_item_create'),
    path('supplier-payables/items/<int:pk>/delete/', SupplierBillItemDeleteView.as_view(), name='supplier_payables_item_delete'),
]
