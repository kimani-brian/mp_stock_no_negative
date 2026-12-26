from odoo import fields, models

PROTECTED_USAGES = ('internal', 'transit')


class StockLocation(models.Model):
    _inherit = 'stock.location'

    allow_negative_stock = fields.Boolean(
        string='Allow Negative Stock',
        help='If checked, stock operations may take storable products in this '
             'location and its sub-locations below zero.')

    def _mp_negative_stock_blocked(self, product):
        """True if `product` must not go below zero at this location."""
        if not self or self.env.context.get('allow_negative_stock'):
            return False
        self.ensure_one()
        if self.usage not in PROTECTED_USAGES or not product.is_storable:
            return False
        if product.categ_id._mp_allows_negative_stock():
            return False
        ancestor_ids = [int(i) for i in (self.parent_path or '').split('/') if i]
        return not any(self.sudo().browse(ancestor_ids).mapped('allow_negative_stock'))
