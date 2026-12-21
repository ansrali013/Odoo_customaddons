from odoo import api, fields, models


class HospitalPrescriptionLine(models.Model):
    _name = 'hospital.prescription.line'
    _description = 'Prescription Medicine Line'

    _prescription_medicine_unique = models.Constraint(
        'unique(prescription_id, medicine_id)',
        'The same medicine cannot be added twice to one prescription.')
    _quantity_positive = models.Constraint('CHECK(quantity > 0)', 'Quantity must be greater than zero.')

    prescription_id = fields.Many2one(
        'hospital.prescription', string='Prescription', required=True, ondelete='cascade', index=True)
    patient_id = fields.Many2one(related='prescription_id.patient_id', store=True, index=True)
    medicine_id = fields.Many2one(
        'hospital.medicine', string='Medicine', required=True, ondelete='restrict')
    quantity = fields.Float(string='Quantity', default=1.0, required=True)
    dosage = fields.Char()
    frequency = fields.Char()
    duration = fields.Char()
    instructions = fields.Text()
    dispensed_qty = fields.Float(compute='_compute_dispensed', string='Dispensed')
    remaining_qty = fields.Float(compute='_compute_dispensed', string='Remaining')

    @api.depends('prescription_id.dispensing_ids.state', 'prescription_id.dispensing_ids.quantity',
                 'quantity')
    def _compute_dispensed(self):
        for rec in self:
            done = rec.prescription_id.dispensing_ids.filtered(
                lambda d: d.state == 'dispensed' and d.medicine_id == rec.medicine_id)
            rec.dispensed_qty = sum(done.mapped('quantity'))
            rec.remaining_qty = max(rec.quantity - rec.dispensed_qty, 0.0)
