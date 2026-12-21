import re

from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class StudentFieldRequest(models.Model):
    _name = 'student.field.request'
    _description = 'Student Dynamic Field Request'
    _order = 'id desc'

    field_name = fields.Char(
        string='Technical Field Name',
        required=True,
    )

    field_label = fields.Char(
        string='Field Label',
        required=True,
    )

    field_type = fields.Selection(
        [
            ('char', 'Text'),
            ('text', 'Multiline Text'),
            ('integer', 'Integer'),
            ('float', 'Decimal'),
            ('boolean', 'Checkbox'),
            ('date', 'Date'),
            ('datetime', 'Date & Time'),
        ],
        string='Field Type',
        required=True,
    )

    state = fields.Selection(
        [
            ('pending', 'Pending'),
            ('done', 'Done'),
            ('error', 'Error'),
        ],
        default='pending',
        required=True,
    )

    error_message = fields.Text(string='Error Message')

    @api.model
    def _cron_process_pending_requests(self):
        requests = self.sudo().search(
            [('state', '=', 'pending')],
            order='id asc',
            limit=20,
        )

        for request in requests:
            try:
                with self.env.cr.savepoint():
                    request._create_student_field()

                request.write({
                    'state': 'done',
                    'error_message': False,
                })

            except Exception as error:
                request.write({
                    'state': 'error',
                    'error_message': str(error),
                })

    def _create_student_field(self):
        self.ensure_one()

        if not re.fullmatch(
            r'x_[a-z][a-z0-9_]*',
            self.field_name or '',
        ):
            raise ValidationError(
                'Field name must start with x_ and contain lowercase letters, numbers or underscores.'
            )

        if not self.field_label or not self.field_label.strip():
            raise ValidationError('Field label is required.')

        if self.field_type not in [
            'char', 'text', 'integer', 'float',
            'boolean', 'date', 'datetime',
        ]:
            raise ValidationError('Unsupported field type.')

        model_record = self.env['ir.model'].sudo().search(
            [('model', '=', 'student.student')],
            limit=1,
        )

        if not model_record:
            raise ValidationError('Student model was not found.')

        existing_field = self.env['ir.model.fields'].sudo().search(
            [
                ('model', '=', 'student.student'),
                ('name', '=', self.field_name),
            ],
            limit=1,
        )

        if existing_field:
            raise ValidationError('This field already exists.')

        self.env['ir.model.fields'].sudo().create({
            'name': self.field_name,
            'field_description': self.field_label.strip(),
            'model_id': model_record.id,
            'ttype': self.field_type,
            'state': 'manual',
        })

        form_view = self.env.ref(
            'student_management.view_student_student_form'
        )

        view_model = self.env['ir.ui.view'].sudo()

        dynamic_view = view_model.search(
            [
                ('name', '=', 'student.student.dynamic.custom_fields'),
                ('model', '=', 'student.student'),
                ('inherit_id', '=', form_view.id),
            ],
            limit=1,
        )

        if dynamic_view:
            arch = etree.fromstring(dynamic_view.arch_db)

            custom_group = arch.xpath(
                ".//group[@name='dynamic_custom_fields']"
            )

            if custom_group:
                field_element = etree.Element(
                    'field',
                    name=self.field_name,
                )
                custom_group[0].append(field_element)
            else:
                xpath_element = etree.SubElement(
                    arch,
                    'xpath',
                    expr='//sheet',
                    position='inside',
                )

                group_element = etree.SubElement(
                    xpath_element,
                    'group',
                    name='dynamic_custom_fields',
                    string='Custom Fields',
                )

                etree.SubElement(
                    group_element,
                    'field',
                    name=self.field_name,
                )

            dynamic_view.write({
                'arch_db': etree.tostring(
                    arch,
                    encoding='unicode',
                ),
            })

        else:
            view_arch = (
                '<data>'
                '<xpath expr="//sheet" position="inside">'
                '<group name="dynamic_custom_fields" '
                'string="Custom Fields">'
                '<field name="%s"/>'
                '</group>'
                '</xpath>'
                '</data>'
            ) % self.field_name

            view_model.create({
                'name': 'student.student.dynamic.custom_fields',
                'type': 'form',
                'model': 'student.student',
                'inherit_id': form_view.id,
                'mode': 'extension',
                'arch_db': view_arch,
                'active': True,
            })
