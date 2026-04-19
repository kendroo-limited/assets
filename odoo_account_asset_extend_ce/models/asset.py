# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import UserError


class Asset(models.Model):
    _inherit = 'account.asset.asset.custom'

    asset_product_id = fields.Many2one(
        'product.product',
        string='Stock Product',
        copy=False,
        help='Inventory product linked to this fixed asset.',
    )
    stock_on_hand = fields.Float(
        string='On Hand Qty',
        compute='_compute_stock_quantities',
        help='Current on hand quantity of the linked stock product.',
    )
    stock_available = fields.Float(
        string='Available Qty',
        compute='_compute_stock_quantities',
        help='Current available quantity of the linked stock product.',
    )
    asset_product_name = fields.Char(
        string='Stock Product Name',
        compute='_compute_asset_product_name',
    )
    stock_summary = fields.Char(
        string='Stock Summary',
        compute='_compute_stock_summary',
    )

    @api.onchange('invoice_id')
    def onchange_invoice_id(self):
        for rec in self:
            rec.partner_id = rec.invoice_id.partner_id.id
            rec.value = rec.invoice_id.amount_untaxed
#            rec.custom_receive_date = rec.invoice_id.date_invoice
            rec.custom_receive_date = rec.invoice_id.invoice_date

    custom_number = fields.Char(
        string='Number',
        readonly=True,
    )
    custom_description = fields.Text(
        string='Description',
    )
#     is_active = fields.Boolean(
#         string='Is Active',
#     )
    custom_record_brand = fields.Char(
        string='Record Brand',
    )
    custom_model_number = fields.Char(
        string='Model Number',
    )
    custom_serial_number = fields.Char(
        string='Serial Number',
    )
    custom_manufacturer_id = fields.Many2one(
        'res.partner',
        string='Manufacturer',
    )
    custom_purchase_id = fields.Many2one(
        'purchase.order',
        string='Purchase order',
    )
    custom_receive_date = fields.Date(
        string='Received Date',
    )
    custom_warranty_information = fields.Char(
        string='Warranty Information',
    )
    custom_warranty_expire_date = fields.Date(
        string='Warranty Date',
    )
    custom_warranty_service_provider = fields.Many2one(
        'res.partner',
        string='Warranty Service Provider',
    )

    custom_source_department_id = fields.Many2one(
        'hr.department',
        string="Source Location"
    )
    custom_source_partner_id = fields.Many2one(
        'res.partner',
        string="Source Custodian"
    )

    @api.depends('asset_product_id', 'asset_product_id.qty_available',
                 'asset_product_id.free_qty')
    def _compute_stock_quantities(self):
        quant_model = self.env['stock.quant'].sudo()
        for rec in self:
            rec.stock_on_hand = 0.0
            rec.stock_available = 0.0
            if not rec.asset_product_id:
                continue
            source_location = rec.company_id.custody_stock_source_location_id or getattr(
                rec.company_id, 'kio_source_location_id', False
            )
            product = rec.asset_product_id.with_company(rec.company_id)
            if source_location:
                on_hand = quant_model._get_available_quantity(
                    product,
                    source_location,
                    strict=False,
                )
                quants = quant_model.search([
                    ('product_id', '=', product.id),
                    ('location_id', 'child_of', source_location.id),
                    ('company_id', '=', rec.company_id.id),
                ])
                available = sum(quants.mapped('quantity')) - sum(quants.mapped('reserved_quantity'))
                rec.stock_on_hand = on_hand
                rec.stock_available = available
            else:
                rec.stock_on_hand = product.qty_available
                rec.stock_available = product.free_qty

    @api.depends('asset_product_id', 'asset_product_id.display_name')
    def _compute_asset_product_name(self):
        for rec in self:
            rec.asset_product_name = rec.asset_product_id.display_name or 'No Product'

    @api.depends('stock_on_hand', 'stock_available')
    def _compute_stock_summary(self):
        for rec in self:
            rec.stock_summary = '%s / %s' % (rec.stock_on_hand, rec.stock_available)

    def action_open_asset_product(self):
        self.ensure_one()
        if not self.asset_product_id:
            raise UserError('No stock product is linked to this asset.')
        return {
            'type': 'ir.actions.act_window',
            'name': 'Stock Product',
            'res_model': 'product.product',
            'res_id': self.asset_product_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _prepare_stock_product_vals(self):
        self.ensure_one()
        product_name = self.name or self.custom_number or self.code or 'Asset'
        return {
            'name': product_name,
            'default_code': self.custom_number or self.code,
            'detailed_type': 'product',
            'list_price': self.value or 0.0,
            'standard_price': self.value or 0.0,
            'company_id': self.company_id.id,
            'description': self.custom_description or False,
        }

    def _find_existing_stock_product(self):
        self.ensure_one()
        product_model = self.env['product.product'].with_company(self.company_id).sudo()
        code = self.custom_number or self.code
        domain = [('company_id', 'in', [False, self.company_id.id])]
        if code:
            product = product_model.search(domain + [('default_code', '=', code)], limit=1)
            if product:
                return product
        return product_model.search(domain + [('name', '=', self.name)], limit=1)

    def _sync_stock_product(self):
        for asset in self:
            if not asset.name and not asset.custom_number and not asset.code:
                continue
            product = asset.asset_product_id or asset._find_existing_stock_product()
            vals = asset._prepare_stock_product_vals()
            if product:
                # Never force company changes on existing products. Odoo blocks this
                # when stock moves already exist for another company.
                vals.pop('company_id', None)
                product.sudo().write(vals)
            else:
                product = self.env['product.product'].with_company(asset.company_id).sudo().create(vals)
            if asset.asset_product_id != product:
                asset.sudo().write({'asset_product_id': product.id})

    @api.model
    def _sync_all_assets_to_products(self):
        self.sudo().search([])._sync_stock_product()
        return True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('custom_number'):
                vals['custom_number'] = self.env['ir.sequence'].next_by_code('account.seq')
        assets = super(Asset, self).create(vals_list)
        assets._sync_stock_product()
        return assets

    def write(self, vals):
        res = super(Asset, self).write(vals)
        sync_fields = {
            'name', 'custom_number', 'code', 'value', 'company_id',
            'custom_description', 'asset_product_id',
        }
        if sync_fields.intersection(vals) or any(not asset.asset_product_id for asset in self):
            self._sync_stock_product()
        return res

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
