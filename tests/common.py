from odoo.tests import TransactionCase


class NoNegativeCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.child_location = cls.env['stock.location'].create({
            'name': 'NN Child', 'location_id': cls.stock.id, 'usage': 'internal',
        })
        cls.supplier = cls.env.ref('stock.stock_location_suppliers')
        cls.customer = cls.env.ref('stock.stock_location_customers')
        cls.category = cls.env['product.category'].create({'name': 'NN Category'})
        cls.sub_category = cls.env['product.category'].create({
            'name': 'NN Sub', 'parent_id': cls.category.id,
        })
        cls.product = cls._product('NN Product')

    @classmethod
    def _product(cls, name, categ=None):
        return cls.env['product.product'].create({
            'name': name, 'is_storable': True, 'type': 'consu',
            'categ_id': (categ or cls.env.ref('product.product_category_goods')).id,
        })

    def _qty(self, product, location):
        return sum(self.env['stock.quant'].search([
            ('product_id', '=', product.id), ('location_id', '=', location.id),
        ]).mapped('quantity'))

    def _seed(self, product, location, qty):
        self.env['stock.quant'].with_context(allow_negative_stock=True)._update_available_quantity(
            product, location, qty)

    def _move(self, product, qty, src, dest, picking_type):
        picking = self.env['stock.picking'].create({
            'picking_type_id': picking_type.id,
            'location_id': src.id,
            'location_dest_id': dest.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': qty,
                'product_uom': product.uom_id.id,
                'location_id': src.id,
                'location_dest_id': dest.id,
            })],
        })
        picking.action_confirm()
        picking.action_assign()
        picking.move_ids.quantity = qty
        picking.move_ids.picked = True
        picking.button_validate()
        return picking

    def _deliver(self, product, qty, src=None):
        return self._move(product, qty, src or self.stock, self.customer, self.warehouse.out_type_id)

    def _receive(self, product, qty, dest=None):
        return self._move(product, qty, self.supplier, dest or self.stock, self.warehouse.in_type_id)
