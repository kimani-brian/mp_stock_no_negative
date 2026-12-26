from odoo import models

from .stock_quant import in_one_operation

WATCHED_FIELDS = {'quantity', 'quantity_product_uom', 'product_id', 'location_id', 'location_dest_id'}


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    # Validating a transfer updates the stock line by line. Judging it as ONE operation means the
    # order of the lines cannot cause a refusal the operation as a whole would not deserve.

    def _action_done(self):
        return in_one_operation(self, set(), lambda lines: super(StockMoveLine, lines)._action_done())

    def write(self, vals):
        if WATCHED_FIELDS & set(vals) and any(line.state == 'done' for line in self):
            return in_one_operation(self, set(), lambda lines: super(StockMoveLine, lines).write(vals))
        return super().write(vals)
