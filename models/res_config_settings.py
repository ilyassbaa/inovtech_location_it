from odoo import models, fields, api
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    taux_penalite_location = fields.Float(
        string='Taux de pénalité de retard (%)',
        config_parameter='inovtech_location_it.taux_penalite',
        default=120.0
    )

    @api.constrains('taux_penalite_location')
    def _check_taux_penalite_location(self):
        for reglage in self:
            if reglage.taux_penalite_location < 0:
                raise ValidationError("Le taux de pénalité de retard ne peut pas être négatif.")
