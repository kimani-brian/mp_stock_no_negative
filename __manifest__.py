{
    'name': 'MP Stock No Negative',
    'version': '19.0.1.1.0',
    'category': 'Inventory/Inventory',
    'summary': 'Block stock operations that would take an internal location below zero',
    'description': """
Prevents negative stock for storable products in internal and transit locations.

How it works
------------
The rule sits on the stock records (stock.quant) themselves, where every change of stock
ends: deliveries, receipts and vendor returns, internal transfers, scrap, inventory
adjustments, invoices that create stock moves, HMS consumption, edits to transfers that are
already done, and direct calls from code or imports.

A balance is the total of a product in a location (all lots). An operation is refused if it
leaves a balance below zero AND lower than it was when the operation began. A transfer is
judged on its net result, so the order of its lines cannot cause a refusal. Stock that is
already negative can still be topped up, but never made worse. Nothing of a refused
operation is kept.

HMS consumption (consumable lines on appointments, procedures, prescriptions, lab and
radiology requests) stops with an error naming the product, the location and the quantity
missing.

Exceptions
----------
Tick "Allow Negative Stock" on a stock location (applies to its sub-locations) or on a
product category (applies to its sub-categories).
""",
    'author': 'MobiPine Limited',
    'website': 'https://mobipine.com',
    'depends': ['stock', 'acs_hms_base'],
    'data': [
        'views/stock_location_views.xml',
        'views/product_category_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
