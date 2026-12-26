from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import NoNegativeCommon


@tagged('post_install', '-at_install')
class TestNoNegativeAudit(NoNegativeCommon):
    """Every route stock can take into the negative, one by one."""

    def _done_move_line(self, picking):
        return picking.move_line_ids

    def _on_hand(self, product, location):
        self.env.invalidate_all()
        return self._qty(product, location)

    # ---- editing operations that are already done ---------------------------------

    def test_raising_the_quantity_of_a_done_delivery_is_blocked(self):
        self._seed(self.product, self.stock, 5)
        picking = self._deliver(self.product, 3)
        with self.assertRaises(ValidationError):
            self._done_move_line(picking).write({'quantity': 8})
        self.assertEqual(self._on_hand(self.product, self.stock), 2)

    def test_lowering_a_done_receipt_below_what_was_delivered_is_blocked(self):
        receipt = self._receive(self.product, 10)
        self._deliver(self.product, 8)
        with self.assertRaises(ValidationError):
            self._done_move_line(receipt).write({'quantity': 3})   # 3 received, 8 gone
        self.assertEqual(self._on_hand(self.product, self.stock), 2)

    def test_lowering_a_done_receipt_within_what_is_left_is_allowed(self):
        receipt = self._receive(self.product, 10)
        self._deliver(self.product, 4)
        self._done_move_line(receipt).write({'quantity': 8})       # 8 received, 4 gone
        self.assertEqual(self._on_hand(self.product, self.stock), 4)

    def test_moving_a_done_delivery_to_an_empty_location_is_blocked(self):
        self._seed(self.product, self.stock, 5)
        picking = self._deliver(self.product, 3)
        empty = self.env['stock.location'].create({
            'name': 'NN Empty', 'location_id': self.stock.id, 'usage': 'internal'})
        with self.assertRaises(ValidationError):
            self._done_move_line(picking).write({'location_id': empty.id})
        self.assertEqual(self._on_hand(self.product, empty), 0)

    def test_changing_the_product_of_a_done_delivery_is_blocked(self):
        self._seed(self.product, self.stock, 5)
        other = self._product('NN Other')
        picking = self._deliver(self.product, 3)
        with self.assertRaises(UserError):     # refused by Odoo itself; stock must be untouched either way
            self._done_move_line(picking).write({'product_id': other.id})
        self.assertEqual(self._on_hand(other, self.stock), 0)

    # ---- the stock records themselves ------------------------------------------

    def _quants(self):
        return self.env['stock.quant']

    def test_updating_available_quantity_below_zero_is_blocked(self):
        with self.assertRaises(ValidationError):
            self._quants()._update_available_quantity(self.product, self.stock, -3)
        self.assertEqual(self._on_hand(self.product, self.stock), 0)

    def test_updating_available_quantity_beyond_on_hand_is_blocked(self):
        self._seed(self.product, self.stock, 4)
        with self.assertRaises(ValidationError):
            self._quants()._update_available_quantity(self.product, self.stock, -5)
        self.assertEqual(self._on_hand(self.product, self.stock), 4)

    def test_updating_available_quantity_within_on_hand_is_allowed(self):
        self._seed(self.product, self.stock, 4)
        self._quants()._update_available_quantity(self.product, self.stock, -4)
        self._quants()._update_available_quantity(self.product, self.stock, 6)
        self.assertEqual(self._on_hand(self.product, self.stock), 6)

    def test_writing_a_negative_quantity_on_a_stock_record_is_blocked(self):
        self._seed(self.product, self.stock, 4)
        quant = self.env['stock.quant'].search([
            ('product_id', '=', self.product.id), ('location_id', '=', self.stock.id)])
        with self.assertRaises(ValidationError):
            quant.write({'quantity': -2})
        self.assertEqual(self._on_hand(self.product, self.stock), 4)

    def test_creating_a_negative_stock_record_is_blocked(self):
        with self.assertRaises(ValidationError):
            self.env['stock.quant'].create({
                'product_id': self.product.id, 'location_id': self.stock.id, 'quantity': -2})

    def test_creating_a_positive_stock_record_is_allowed(self):
        self.env['stock.quant'].create({
            'product_id': self.product.id, 'location_id': self.stock.id, 'quantity': 2})
        self.assertEqual(self._on_hand(self.product, self.stock), 2)

    def test_stock_record_write_that_does_not_make_it_worse_is_allowed(self):
        self._seed(self.product, self.stock, -6)
        quant = self.env['stock.quant'].search([
            ('product_id', '=', self.product.id), ('location_id', '=', self.stock.id)])
        quant.write({'quantity': -4})        # less negative: an improvement
        self.assertEqual(self._on_hand(self.product, self.stock), -4)
        with self.assertRaises(ValidationError):
            quant.write({'quantity': -5})    # worse than -4

    def test_stock_record_checks_follow_the_exceptions(self):
        self.stock.allow_negative_stock = True
        self._quants()._update_available_quantity(self.product, self.stock, -3)
        self.assertEqual(self._on_hand(self.product, self.stock), -3)

    def test_non_internal_locations_may_go_negative_on_stock_records(self):
        self._quants()._update_available_quantity(self.product, self.customer, -3)
        self.assertEqual(self._on_hand(self.product, self.customer), -3)

    # ---- other operations -----------------------------------------------------------

    def test_scrapping_more_than_on_hand_is_blocked(self):
        self._seed(self.product, self.stock, 2)
        scrap = self.env['stock.scrap'].create({
            'product_id': self.product.id, 'scrap_qty': 5,
            'product_uom_id': self.product.uom_id.id, 'location_id': self.stock.id})
        with self.assertRaises(ValidationError):
            scrap.do_scrap()          # the forced path, after the "insufficient quantity" warning
        self.assertEqual(self._on_hand(self.product, self.stock), 2)

    def test_scrapping_within_on_hand_is_allowed(self):
        self._seed(self.product, self.stock, 5)
        scrap = self.env['stock.scrap'].create({
            'product_id': self.product.id, 'scrap_qty': 2,
            'product_uom_id': self.product.uom_id.id, 'location_id': self.stock.id})
        scrap.do_scrap()
        self.assertEqual(self._on_hand(self.product, self.stock), 3)

    def test_return_to_supplier_beyond_stock_is_blocked(self):
        self._receive(self.product, 3)
        self._deliver(self.product, 2)
        with self.assertRaises(ValidationError):
            self._move(self.product, 2, self.stock, self.supplier, self.warehouse.out_type_id)
        self.assertEqual(self._on_hand(self.product, self.stock), 1)

    def test_transit_locations_are_protected_too(self):
        transit = self.env['stock.location'].create({'name': 'NN Transit', 'usage': 'transit'})
        with self.assertRaises(ValidationError):
            self._move(self.product, 2, transit, self.stock, self.warehouse.int_type_id)
        self.assertEqual(self._on_hand(self.product, self.stock), 0)

    def test_one_short_product_cancels_the_whole_operation(self):
        other = self._product('NN Other 2')
        self._seed(self.product, self.stock, 10)
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.stock.id, 'location_dest_id': self.customer.id,
            'move_ids': [Command.create({
                'product_id': p.id, 'product_uom_qty': 5, 'product_uom': p.uom_id.id,
                'location_id': self.stock.id, 'location_dest_id': self.customer.id,
            }) for p in (self.product, other)],
        })
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = 5
            move.picked = True
        with self.assertRaises(ValidationError) as cm:
            picking.button_validate()
        self.assertIn('NN Other 2', str(cm.exception))
        self.assertEqual(self._on_hand(self.product, self.stock), 10)   # the fine product was not taken either

    def test_error_lists_every_short_product(self):
        a, b = self._product('NN Short A'), self._product('NN Short B')
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.stock.id, 'location_dest_id': self.customer.id,
            'move_ids': [Command.create({
                'product_id': p.id, 'product_uom_qty': 1, 'product_uom': p.uom_id.id,
                'location_id': self.stock.id, 'location_dest_id': self.customer.id,
            }) for p in (a, b)],
        })
        picking.action_confirm()
        picking.action_assign()
        for move in picking.move_ids:
            move.quantity = 1
            move.picked = True
        with self.assertRaises(ValidationError) as cm:
            picking.button_validate()
        self.assertIn('NN Short A', str(cm.exception))
        self.assertIn('NN Short B', str(cm.exception))

    def test_unit_of_measure_conversion_is_respected(self):
        dozen = self.env.ref('uom.product_uom_dozen')
        dozen.active = True
        self._seed(self.product, self.stock, 20)              # 20 units on hand
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.stock.id, 'location_dest_id': self.customer.id,
            'move_ids': [Command.create({
                'product_id': self.product.id, 'product_uom_qty': 2, 'product_uom': dozen.id,
                'location_id': self.stock.id, 'location_dest_id': self.customer.id})],
        })
        picking.action_confirm()
        picking.action_assign()
        picking.move_ids.quantity = 2                            # 2 dozen = 24 units
        picking.move_ids.picked = True
        with self.assertRaises(ValidationError):
            picking.button_validate()
        picking.move_ids.quantity = 1                            # 1 dozen = 12 units
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(self._on_hand(self.product, self.stock), 8)

    def test_decimal_quantities_do_not_cause_false_alarms(self):
        self._seed(self.product, self.stock, 0.3)
        for _i in range(3):
            self._deliver(self.product, 0.1)
        self.assertAlmostEqual(self._on_hand(self.product, self.stock), 0, places=6)
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 0.1)

    def test_worsening_an_existing_negative_balance_is_blocked_even_slightly(self):
        self._seed(self.product, self.stock, -10)
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 0.5)

    def test_validating_two_transfers_together_cannot_overdraw(self):
        self._seed(self.product, self.stock, 5)
        first = self._prepare_delivery(self.product, 3)
        second = self._prepare_delivery(self.product, 3)
        with self.assertRaises(ValidationError):
            (first | second).button_validate()
        self.assertEqual(self._on_hand(self.product, self.stock), 5)

    def _prepare_delivery(self, product, qty):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.stock.id, 'location_dest_id': self.customer.id,
            'move_ids': [Command.create({
                'product_id': product.id, 'product_uom_qty': qty, 'product_uom': product.uom_id.id,
                'location_id': self.stock.id, 'location_dest_id': self.customer.id})],
        })
        picking.action_confirm()
        picking.move_ids.quantity = qty
        picking.move_ids.picked = True
        return picking

    def test_lot_tracked_product_is_checked_on_the_location_total(self):
        tracked = self.env['product.product'].create({
            'name': 'NN Tracked', 'is_storable': True, 'type': 'consu', 'tracking': 'lot'})
        lot = self.env['stock.lot'].create({'name': 'NN-LOT-1', 'product_id': tracked.id})
        self.env['stock.quant'].with_context(allow_negative_stock=True)._update_available_quantity(
            tracked, self.stock, 5, lot_id=lot)
        # dispensing 3 without picking a lot (the hospital allows this) leaves the total positive: allowed
        self.env['stock.quant']._update_available_quantity(tracked, self.stock, -3)
        total = sum(self.env['stock.quant'].search([
            ('product_id', '=', tracked.id), ('location_id', '=', self.stock.id)]).mapped('quantity'))
        self.assertEqual(total, 2)
        # but taking the total itself below zero is not
        with self.assertRaises(ValidationError):
            self.env['stock.quant']._update_available_quantity(tracked, self.stock, -3)

    # ---- who is doing it ---------------------------------------------------------

    def test_a_user_without_stock_record_access_gets_the_clear_message(self):
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'NN Stock User', 'login': 'nn_stock_user',
            'group_ids': [Command.set([
                self.env.ref('base.group_user').id, self.env.ref('stock.group_stock_user').id])],
        })
        picking = self._prepare_delivery(self.product, 2)
        with self.assertRaises(ValidationError) as cm:
            picking.with_user(user).button_validate()
        self.assertIn('Negative stock is not allowed', str(cm.exception))

    # ---- invoices that move stock ---------------------------------------------------

    def test_invoice_that_delivers_product_cannot_overdraw(self):
        partner = self.env['res.partner'].create({'name': 'NN Customer'})
        product = self._product('NN Invoiced')
        product.list_price = 10

        def invoice():
            move = self.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': partner.id,
                'invoice_line_ids': [Command.create({'product_id': product.id, 'quantity': 3, 'price_unit': 10})]})
            move.create_stock_moves = True
            move.onchange_warehouse()
            move.onchange_picking_type()
            return move
        first = invoice()
        source = first.acs_location_id
        with self.assertRaises(ValidationError):
            first.action_post()
        self.env['stock.quant'].with_context(allow_negative_stock=True)._update_available_quantity(product, source, 10)
        second = invoice()
        second.action_post()
        self.assertEqual(second.state, 'posted')
        self.assertEqual(self._on_hand(product, source), 7)

    # ---- the guard cannot be switched off by accident ---------------------------------

    def test_a_record_returned_by_create_does_not_disable_later_checks(self):
        quant = self.env['stock.quant'].create({
            'product_id': self.product.id, 'location_id': self.stock.id, 'quantity': 5})
        self.assertFalse(quant.env.context.get('mp_nn_scope'))
        with self.assertRaises(ValidationError):
            quant.write({'quantity': -1})

    def test_records_from_an_inventory_adjustment_keep_being_checked(self):
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.product.id, 'location_id': self.stock.id, 'inventory_quantity': 4})
        quant.action_apply_inventory()
        self.assertEqual(self._on_hand(self.product, self.stock), 4)
        with self.assertRaises(ValidationError):
            self._deliver(self.product, 9)

    def test_an_expired_operation_scope_checks_nothing_so_it_cannot_hide_a_leak(self):
        from ..models.stock_quant import WatchScope
        scope = WatchScope()
        scope.active = False
        quants = self.env['stock.quant'].with_context(mp_nn_scope=scope)
        with self.assertRaises(ValidationError):
            quants._update_available_quantity(self.product, self.stock, -2)

    def test_operations_do_not_leave_a_scope_on_what_they_return(self):
        self._seed(self.product, self.stock, 5)
        picking = self._prepare_delivery(self.product, 2)
        picking.button_validate()
        self.assertFalse(picking.env.context.get('mp_nn_scope'))
        self.assertFalse(picking.move_line_ids.env.context.get('mp_nn_scope'))

    def test_the_order_of_lines_in_one_transfer_does_not_matter(self):
        # 5 on hand: the transfer delivers 7 (first line) and receives 4 (second line): net 2 left
        self._seed(self.product, self.stock, 5)
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.int_type_id.id,
            'location_id': self.stock.id, 'location_dest_id': self.stock.id,
            'move_ids': [
                Command.create({'product_id': self.product.id, 'product_uom_qty': 7,
                                'product_uom': self.product.uom_id.id,
                                'location_id': self.stock.id, 'location_dest_id': self.customer.id}),
                Command.create({'product_id': self.product.id, 'product_uom_qty': 4,
                                'product_uom': self.product.uom_id.id,
                                'location_id': self.supplier.id, 'location_dest_id': self.stock.id}),
            ],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.button_validate()
        self.assertEqual(self._on_hand(self.product, self.stock), 2)

    def test_context_bypass_still_lets_administrators_correct_data(self):
        self.env['stock.quant'].with_context(allow_negative_stock=True)._update_available_quantity(
            self.product, self.stock, -4)
        self.assertEqual(self._on_hand(self.product, self.stock), -4)

    # ---- everyday purchase and sales flows must keep working ----------------------

    def test_purchase_receipt_adds_stock_normally(self):
        vendor = self.env['res.partner'].create({'name': 'NN Vendor'})
        product = self._product('NN Bought')
        order = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'order_line': [Command.create({
                'product_id': product.id, 'product_qty': 6, 'price_unit': 2.0})],
        })
        order.button_confirm()
        receipt = order.picking_ids
        receipt.move_ids.quantity = 6
        receipt.move_ids.picked = True
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        warehouse_stock = receipt.location_dest_id
        self.assertEqual(self._on_hand(product, warehouse_stock), 6)
