from odoo import _, api, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare

SCOPE_KEY = 'mp_nn_scope'


class WatchScope:
    """One operation being judged: the starting balance of every protected pair it touches.

    The scope lives in the context so nested stock updates join it. It expires when the operation
    ends, so a record that escapes with the context still attached can never switch checks off.
    """
    __slots__ = ('baseline', 'active')

    def __init__(self):
        self.baseline = {}
        self.active = True

    def remember(self, env, pairs):
        new = {pair for pair in pairs if pair not in self.baseline}
        if new:
            Quant = env['stock.quant']
            self.baseline.update(Quant._mp_snapshot(Quant._mp_watched(new)))


def in_one_operation(records, pairs, run):
    """Run `run(records)`; refuse it if it leaves a protected balance negative and lower than it began.

    Inside a larger operation (a transfer being validated, a nested stock update) the balances are
    only remembered and the outermost operation does the check, so only the net result counts.
    """
    env = records.env
    if env.context.get('allow_negative_stock'):
        return run(records)
    scope = env.context.get(SCOPE_KEY)
    if scope is not None and scope.active:
        scope.remember(env, pairs)
        return run(records)
    scope = WatchScope()
    flagged = records.with_context(**{SCOPE_KEY: scope})
    try:
        scope.remember(env, pairs)
        result = run(flagged)
        env['stock.quant']._mp_check(scope.baseline)
    finally:
        scope.active = False
    return result.with_env(env) if isinstance(result, models.BaseModel) else result


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    # ------------------------------------------------------------------
    # Every change of stock ends in create / write / unlink on the stock
    # record (transfers, scrap, inventory adjustments, invoices, HMS
    # consumption, direct calls), so that is where negative stock is stopped.
    #
    # A balance is the total of a product in a location (all lots, like
    # the Odoo Enterprise rule). The first time a balance is touched in
    # an operation its starting value is remembered; the operation is refused
    # if the balance ends below zero AND lower than it started. Stock that is
    # already negative can therefore still be topped up, but never made worse.
    # ------------------------------------------------------------------

    @api.model
    def _mp_snapshot(self, pairs):
        """{(product_id, location_id): total on hand} for the given pairs."""
        if not pairs:
            return {}
        groups = self.env['stock.quant'].sudo()._read_group(
            [('product_id', 'in', [p for p, _l in pairs]),
             ('location_id', 'in', [loc for _p, loc in pairs])],
            ['product_id', 'location_id'],
            ['quantity:sum'],
        )
        totals = {(product.id, location.id): qty for product, location, qty in groups}
        return {pair: totals.get(pair, 0.0) for pair in pairs}

    @api.model
    def _mp_watched(self, pairs):
        """The pairs that must not go negative (storable product, protected location)."""
        Product = self.env['product.product'].sudo()
        Location = self.env['stock.location'].sudo()
        return {
            (product_id, location_id) for product_id, location_id in pairs
            if product_id and location_id
            and Location.browse(location_id)._mp_negative_stock_blocked(Product.browse(product_id))
        }

    @api.model
    def _mp_check(self, baseline):
        """Raise if a balance is negative and lower than it was at the start of the operation."""
        if not baseline:
            return
        after = self._mp_snapshot(set(baseline))
        Product = self.env['product.product'].sudo()
        Location = self.env['stock.location'].sudo()
        problems = []
        for (product_id, location_id), new_qty in after.items():
            product = Product.browse(product_id)
            rounding = product.uom_id.rounding
            old_qty = baseline[(product_id, location_id)]
            if (float_compare(new_qty, 0, precision_rounding=rounding) < 0
                    and float_compare(new_qty, old_qty, precision_rounding=rounding) < 0):
                problems.append((product, Location.browse(location_id), old_qty, new_qty))
        if problems:
            lines = [
                _("- %(product)s at %(location)s: %(old)s on hand, would become %(new)s",
                  product=product.display_name, location=location.complete_name,
                  old=f'{old:,.2f}', new=f'{new:,.2f}')
                for product, location, old, new in problems
            ]
            raise ValidationError(
                _("Not enough stock to complete this operation. Negative stock is not allowed:\n%s",
                  "\n".join(lines)))

    @api.model_create_multi
    def create(self, vals_list):
        pairs = {(vals.get('product_id'), vals.get('location_id')) for vals in vals_list if vals.get('quantity')}
        return in_one_operation(self, pairs, lambda quants: super(StockQuant, quants).create(vals_list))

    def write(self, vals):
        if not ({'quantity', 'product_id', 'location_id'} & set(vals)):
            return super().write(vals)
        pairs = set()
        for quant in self:
            pairs.add((quant.product_id.id, quant.location_id.id))
            pairs.add((vals.get('product_id', quant.product_id.id), vals.get('location_id', quant.location_id.id)))
        return in_one_operation(self, pairs, lambda quants: super(StockQuant, quants).write(vals))

    def unlink(self):
        pairs = {(quant.product_id.id, quant.location_id.id) for quant in self if quant.quantity}
        return in_one_operation(self, pairs, lambda quants: super(StockQuant, quants).unlink())
