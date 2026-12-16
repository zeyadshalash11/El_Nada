from django.urls import path
from .views import (
    InventoryItemListView,
    InventoryItemDetailView,
    InventoryItemCreateView,
    InventoryItemUpdateView,
    InventoryItemDeleteView,
    WarehouseStockListView,
    WarehouseStockCreateView,
    WarehouseStockUpdateView,
    WarehouseStockDeleteView,
    StockMovementListView,
    StockMovementCreateView,
)

app_name = 'inventory_supplies'

urlpatterns = [
    # 1. Inventory Catalog CRUD
    path('items/', InventoryItemListView.as_view(), name='item_list'),
    path('items/create/', InventoryItemCreateView.as_view(), name='item_create'),
    path('items/<int:pk>/', InventoryItemDetailView.as_view(), name='item_detail'),
    path('items/<int:pk>/edit/', InventoryItemUpdateView.as_view(), name='item_edit'),
    path('items/<int:pk>/delete/', InventoryItemDeleteView.as_view(), name='item_delete'),

    # 2. Warehouse Stock CRUD
    path('stocks/', WarehouseStockListView.as_view(), name='warehouse_stock_list'),
    path('warehouse_stocks/', WarehouseStockListView.as_view(), name='warehouse_stocks_alias'),
    path('stocks/create/', WarehouseStockCreateView.as_view(), name='warehouse_stock_create'),
    path('stocks/<int:pk>/edit/', WarehouseStockUpdateView.as_view(), name='warehouse_stock_edit'),
    path('stocks/<int:pk>/delete/', WarehouseStockDeleteView.as_view(), name='warehouse_stock_delete'),

    # 3. Stock Movements Ledger & Form
    path('movements/', StockMovementListView.as_view(), name='stock_movement_list'),
    path('stock_movements/', StockMovementListView.as_view(), name='stock_movements_alias'),
    path('movements/add/', StockMovementCreateView.as_view(), name='stock_movement_create'),
]
