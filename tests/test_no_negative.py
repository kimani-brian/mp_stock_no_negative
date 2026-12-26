from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import NoNegativeCommon


@tagged('post_install', '-at_install')
class TestNoNegativeStock(NoNegativeCommon):

    def test_delivery_without_stock_is_blocked(self):
        with self.assertRaises(ValidationError) as cm:
            self._deliver(self.product, 5)
        self.assertIn('Negative stock is not allowed', str(cm.exception))
        self.assertIn('NN Product', str(cm.exception))
        self.assertEqual(self._qty(self.product, self.stock), 0)

    def test_delivery_more_than_on_hand_is_blocked(self):
        self._seed(self.product, self.stock, 3)
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 5)
        self.assertEqual(self._qty(self.product, self.stock), 3)

    def test_delivery_with_enough_stock_works(self):
        self._seed(self.product, self.stock, 10)
        self._deliver(self.product, 4)
        self.assertEqual(self._qty(self.product, self.stock), 6)

    def test_delivering_exactly_all_stock_works(self):
        self._seed(self.product, self.stock, 4)
        self._deliver(self.product, 4)
        self.assertEqual(self._qty(self.product, self.stock), 0)

    def test_receipt_into_negative_location_is_allowed(self):
        self._seed(self.product, self.stock, -10)
        self._receive(self.product, 4)
        self.assertEqual(self._qty(self.product, self.stock), -6)

    def test_further_delivery_from_negative_location_is_blocked(self):
        self._seed(self.product, self.stock, -10)
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 1)

    def test_internal_transfer_out_of_empty_location_is_blocked(self):
        with self.assertRaises(ValidationError):
            self._move(self.product, 2, self.stock, self.child_location,
                       self.warehouse.int_type_id)

    def test_negative_inventory_adjustment_is_blocked(self):
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.product.id,
            'location_id': self.stock.id,
            'inventory_quantity': -3,
        })
        with self.assertRaises(ValidationError):
            quant.action_apply_inventory()

    def test_positive_inventory_adjustment_works(self):
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.product.id,
            'location_id': self.stock.id,
            'inventory_quantity': 7,
        })
        quant.action_apply_inventory()
        self.assertEqual(self._qty(self.product, self.stock), 7)

    def test_location_exception(self):
        self.child_location.allow_negative_stock = True
        self._deliver(self.product, 2, src=self.child_location)
        self.assertEqual(self._qty(self.product, self.child_location), -2)
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 2, src=self.stock)

    def test_parent_location_exception_covers_sub_locations(self):
        self.stock.allow_negative_stock = True
        self._deliver(self.product, 2, src=self.child_location)
        self.assertEqual(self._qty(self.product, self.child_location), -2)

    def test_category_exception_and_sub_category(self):
        self.category.allow_negative_stock = True
        in_category = self._product('NN In Category', self.category)
        in_sub_category = self._product('NN In Sub', self.sub_category)
        self._deliver(in_category, 1)
        self._deliver(in_sub_category, 1)
        self.assertEqual(self._qty(in_category, self.stock), -1)
        self.assertEqual(self._qty(in_sub_category, self.stock), -1)
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 1)

    def test_context_bypass(self):
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 1)
        self.env['stock.quant'].with_context(allow_negative_stock=True)._update_available_quantity(
            self.product, self.stock, -1)
        self.assertEqual(self._qty(self.product, self.stock), -1)

    def test_product_without_category_is_still_checked(self):
        product = self._product('NN No Category')
        product.categ_id = False
        with self.assertRaises(ValidationError):
            self._deliver(product, 1)

    def test_consumable_products_are_not_checked(self):
        consumable = self.env['product.product'].create({
            'name': 'NN Not Storable', 'is_storable': False, 'type': 'consu',
        })
        self._deliver(consumable, 5)

    def test_non_internal_source_is_not_checked(self):
        self._receive(self.product, 5)
        self.assertEqual(self._qty(self.product, self.stock), 5)
        self.assertEqual(self._qty(self.product, self.supplier), -5)

    def _consume(self, product, qty, source):
        patient = self.env['hms.patient'].create({'name': 'NN Patient'})
        dest = product.property_stock_inventory
        return patient.consume_material(source.id, dest.id, {'product': product, 'qty': qty})

    def test_hms_consumption_with_stock_works(self):
        self._seed(self.product, self.stock, 5)
        move = self._consume(self.product, 2, self.stock)
        self.assertEqual(move.state, 'done')
        self.assertEqual(self._qty(self.product, self.stock), 3)

    def test_hms_consumption_short_stock_raises_clear_error(self):
        self._seed(self.product, self.stock, 1)
        with self.assertRaises(UserError) as cm:
            self._consume(self.product, 2, self.stock)
        message = str(cm.exception)
        self.assertIn('NN Product', message)
        self.assertIn(self.stock.complete_name, message)
        self.assertIn('2.00 required', message)
        self.assertIn('1.00 on hand', message)

    def test_hms_consumption_short_stock_allowed_location_does_not_raise(self):
        self.stock.allow_negative_stock = True
        move = self._consume(self.product, 2, self.stock)
        self.assertEqual(move.state, 'done')
        self.assertEqual(self._qty(self.product, self.stock), -2)

    def test_hms_consumption_leaves_no_partial_move_when_refused(self):
        moves_before = self.env['stock.move'].search_count([('product_id', '=', self.product.id)])
        with self.assertRaises(UserError):
            self._consume(self.product, 2, self.stock)
        self.assertEqual(
            self.env['stock.move'].search_count([('product_id', '=', self.product.id)]),
            moves_before)
