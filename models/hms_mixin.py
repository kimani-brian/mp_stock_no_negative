from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools import float_compare


class ACSHmsMixin(models.AbstractModel):
    _inherit = 'acs.hms.mixin'

    def consume_material(self, source_location_id, dest_location_id, product_data):
        self._mp_check_enough_stock(source_location_id, product_data)
        return super().consume_material(source_location_id, dest_location_id, product_data)

    def _mp_check_enough_stock(self, source_location_id, product_data):
        """Stop HMS consumption that would take the source location below zero.

        The stock.move.line check would refuse it anyway; checking first lets us
        say how much is required and how much is on hand.
        """
        product = product_data['product']
        location = self.env['stock.location'].browse(source_location_id)
        qty = product_data.get('qty', 1.0)
        if not qty or not location._mp_negative_stock_blocked(product):
            return
        on_hand = sum(self.env['stock.quant'].sudo().search([
            ('product_id', '=', product.id),
            ('location_id', '=', location.id),
        ]).mapped('quantity'))
        if float_compare(on_hand - qty, 0, precision_rounding=product.uom_id.rounding) < 0:
            raise UserError(_(
                "Not enough stock of %(product)s at %(location)s: %(needed)s required, "
                "%(available)s on hand. Receive stock or adjust the inventory first.",
                product=product.display_name,
                location=location.complete_name,
                needed=f"{qty:,.2f}",
                available=f"{on_hand:,.2f}",
            ))
