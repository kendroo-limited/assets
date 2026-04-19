from odoo import api, fields, models, _


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset.custom'

    custody_property_ids = fields.One2many(
        'custody.property',
        'linked_asset_id',
        string='Custody Properties',
        help='Custody property records connected to this fixed asset.',
    )
    custody_property_count = fields.Integer(
        compute='_compute_custody_links',
        string='Custody Properties',
    )
    custody_count = fields.Integer(
        compute='_compute_custody_links',
        string='Custodies',
    )
    stock_picking_count = fields.Integer(
        compute='_compute_custody_links',
        string='Employee Transfers',
    )
    custody_property_id = fields.Many2one(
        'custody.property',
        compute='_compute_current_custody_data',
        string='Custody Property',
        help='Primary custody property linked to this asset.',
    )
    current_custody_id = fields.Many2one(
        'hr.custody',
        compute='_compute_current_custody_data',
        string='Current Custody',
        help='Latest active custody linked to this asset.',
    )
    current_employee_id = fields.Many2one(
        'hr.employee',
        compute='_compute_current_custody_data',
        string='Current Employee',
        help='Employee currently holding this asset through custody.',
    )
    current_department_id = fields.Many2one(
        'hr.department',
        compute='_compute_current_custody_data',
        string='Current Department',
        help='Department of the current custodian.',
    )
    current_work_location_id = fields.Many2one(
        'hr.work.location',
        compute='_compute_current_custody_data',
        string='Current Work Location',
        help='Work location of the current custodian.',
    )
    current_custodian_partner_id = fields.Many2one(
        'res.partner',
        compute='_compute_current_custody_data',
        string='Current Custodian',
        help='Partner record resolved from the current custody employee.',
    )
    current_return_date = fields.Date(
        compute='_compute_current_custody_data',
        string='Expected Return Date',
        help='Return date of the latest active custody.',
    )

    @api.depends('custody_property_ids')
    def _compute_custody_links(self):
        custody_model = self.env['hr.custody']
        for asset in self:
            domain = [('custody_property_id', 'in', asset.custody_property_ids.ids)]
            custodies = custody_model.search(domain)
            asset.custody_property_count = len(asset.custody_property_ids)
            asset.custody_count = len(custodies)
            asset.stock_picking_count = len((custodies.mapped('stock_picking_id') | custodies.mapped('stock_return_picking_id')).filtered(lambda p: p))

    @api.depends(
        'custody_property_ids',
        'custody_property_ids.current_custody_id',
        'custody_property_ids.current_employee_id',
        'custody_property_ids.current_department_id',
        'custody_property_ids.current_work_location_id',
    )
    def _compute_current_custody_data(self):
        for asset in self:
            properties = asset.custody_property_ids.sorted('id')
            current_property = properties.filtered('current_custody_id')[:1] or properties[:1]
            employee = current_property.current_employee_id
            asset.custody_property_id = current_property
            asset.current_custody_id = current_property.current_custody_id
            asset.current_employee_id = employee
            asset.current_department_id = current_property.current_department_id
            asset.current_work_location_id = current_property.current_work_location_id
            asset.current_return_date = current_property.current_custody_id.return_date
            asset.current_custodian_partner_id = self.env['hr.custody']._get_employee_partner(employee)

    def action_view_custody_properties(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("hr_custody.custody_property_action")
        properties = self.custody_property_ids
        if len(properties) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': properties.id,
                'domain': [('id', '=', properties.id)],
            })
        else:
            action['domain'] = [('id', 'in', properties.ids)]
        return action

    def action_view_custodies(self):
        self.ensure_one()
        custodies = self.env['hr.custody'].search([
            ('custody_property_id', 'in', self.custody_property_ids.ids),
        ])
        action = self.env["ir.actions.actions"]._for_xml_id("hr_custody.hr_custody_action")
        if len(custodies) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': custodies.id,
                'domain': [('id', '=', custodies.id)],
            })
        else:
            action['domain'] = [('id', 'in', custodies.ids)]
        return action

    def action_view_employee_stock_moves(self):
        self.ensure_one()
        custodies = self.env['hr.custody'].search([
            ('custody_property_id', 'in', self.custody_property_ids.ids),
        ])
        pickings = (custodies.mapped('stock_picking_id') | custodies.mapped('stock_return_picking_id')).filtered(lambda p: p)
        action = self.env['ir.actions.actions']._for_xml_id('stock.action_picking_tree_all')
        if len(pickings) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': pickings.id,
                'domain': [('id', '=', pickings.id)],
            })
        else:
            action['domain'] = [('id', 'in', pickings.ids)]
        return action
