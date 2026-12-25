from odoo import models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def unlink(self):
        # Si la facture d'une location est supprimée, le contrat redevient facturable.
        # sudo : un comptable n'a pas forcément de droits sur les contrats de location.
        contrats = self.env['inovtech.location'].sudo().search([
            ('invoice_id', 'in', self.ids),
            ('state', '=', 'invoiced'),
        ])
        res = super().unlink()
        if contrats:
            contrats._changer_etat('returned', invoice_id=False)
        return res
