from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'

    allow_negative_stock = fields.Boolean(
        string='Allow Negative Stock',
        help='If checked, stock operations may take storable products of this '
             'category and its sub-categories below zero.')

    def _mp_allows_negative_stock(self):
        """True if this category or one of its ancestors allows negative stock."""
        ancestor_ids = [int(i) for cat in self for i in (cat.parent_path or '').split('/') if i]
        return any(self.sudo().browse(ancestor_ids).mapped('allow_negative_stock'))
