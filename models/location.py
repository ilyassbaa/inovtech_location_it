from odoo import models, fields, api
from odoo.exceptions import ValidationError


class InovtechLocation(models.Model):
    _name = 'inovtech.location'
    _description = 'Contrat de Location Matériel IT'
    _order = 'date_debut desc, id desc'

    name = fields.Char(
        string='Référence Contrat',
        required=True,
        copy=False,
        readonly=True,
        default='Nouveau'
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Client B2B',
        required=True
    )
    warehouse_id = fields.Many2one(
        'stock.warehouse',
        string='Hub Logistique',
        required=True,
        default=lambda self: self.env['stock.warehouse'].search([], limit=1)
    )
    user_id = fields.Many2one(
        'res.users',
        string='Responsable Contrat',
        default=lambda self: self.env.user
    )
    date_debut = fields.Date(
        string='Date de début',
        required=True,
        default=fields.Date.context_today
    )
    date_fin_prevue = fields.Date(
        string='Date de retour prévue',
        required=True
    )
    date_retour_reelle = fields.Date(
        string='Date de retour réelle'
    )
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmé'),
        ('ongoing', 'En cours (Sorti)'),
        ('returned', 'Retourné'),
        ('invoiced', 'Facturé'),
        ('cancelled', 'Annulé'),
    ], string='Statut', default='draft', required=True)

    ligne_ids = fields.One2many(
        'inovtech.location.ligne',
        'location_id',
        string='Équipements loués'
    )
    invoice_id = fields.Many2one(
        'account.move',
        string='Facture associée',
        readonly=True,
        copy=False
    )
    notes = fields.Text(string='Conditions & Remarques')

    duree_jours = fields.Integer(
        string='Durée prévue (jours)',
        compute='_compute_duree',
        store=True
    )
    jours_retard = fields.Integer(
        string='Jours de retard',
        compute='_compute_montants',
        store=True
    )
    sous_total_location = fields.Float(
        string='Sous-total Location (DH)',
        compute='_compute_montants',
        store=True
    )
    penalite_retard = fields.Float(
        string='Pénalité de retard (DH)',
        compute='_compute_montants',
        store=True
    )
    montant_total = fields.Float(
        string='Total HT (DH)',
        compute='_compute_montants',
        store=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        # La référence est attribuée à l'enregistrement (et non en valeur par défaut)
        # pour ne pas consommer un numéro de séquence à chaque ouverture de formulaire.
        for vals in vals_list:
            if vals.get('name', 'Nouveau') == 'Nouveau':
                vals['name'] = self.env['ir.sequence'].next_by_code('inovtech.location') or 'Nouveau'
        return super().create(vals_list)

    @api.depends('date_debut', 'date_fin_prevue')
    def _compute_duree(self):
        for rec in self:
            if rec.date_debut and rec.date_fin_prevue and rec.date_fin_prevue >= rec.date_debut:
                rec.duree_jours = (rec.date_fin_prevue - rec.date_debut).days + 1
            else:
                rec.duree_jours = 0

    @api.depends(
        'date_fin_prevue',
        'date_retour_reelle',
        'ligne_ids.sous_total',
        'ligne_ids.tarif_journalier',
        'ligne_ids.quantite'
    )
    def _compute_montants(self):
        for rec in self:
            sous_total = sum(line.sous_total for line in rec.ligne_ids)
            rec.sous_total_location = sous_total

            retard = 0
            if rec.date_retour_reelle and rec.date_fin_prevue and rec.date_retour_reelle > rec.date_fin_prevue:
                retard = (rec.date_retour_reelle - rec.date_fin_prevue).days
            rec.jours_retard = retard

            tarif_jour_global = sum(line.quantite * line.tarif_journalier for line in rec.ligne_ids)
            rec.penalite_retard = retard * tarif_jour_global * 1.20
            rec.montant_total = sous_total + rec.penalite_retard

    @api.constrains('date_debut', 'date_fin_prevue', 'date_retour_reelle')
    def _check_dates(self):
        for rec in self:
            if rec.date_debut and rec.date_fin_prevue and rec.date_fin_prevue < rec.date_debut:
                raise ValidationError("La date de retour prévue ne peut pas être antérieure à la date de début.")
            if rec.date_retour_reelle and rec.date_debut and rec.date_retour_reelle < rec.date_debut:
                raise ValidationError("La date de retour réelle ne peut pas être antérieure à la date de début.")

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError("Seul un contrat en brouillon peut être confirmé.")
            if not rec.ligne_ids:
                raise ValidationError("Vous devez ajouter au moins un équipement avant de confirmer le contrat.")
            rec.state = 'confirmed'

    def action_start(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise ValidationError("Seul un contrat confirmé peut être démarré.")
            rec.state = 'ongoing'

    def action_return(self):
        for rec in self:
            if rec.state != 'ongoing':
                raise ValidationError("Seul un contrat en cours peut être retourné.")
            if not rec.date_retour_reelle:
                rec.date_retour_reelle = fields.Date.context_today(self)
            rec.state = 'returned'

    def action_create_invoice(self):
        for rec in self:
            if rec.state != 'returned':
                raise ValidationError("Seul un contrat retourné peut être facturé.")
            if rec.invoice_id:
                raise ValidationError("Une facture est déjà associée à ce contrat.")
            invoice_lines = []
            for line in rec.ligne_ids:
                invoice_lines.append((0, 0, {
                    'product_id': line.product_id.id,
                    'name': f"Location {line.product_id.display_name} ({rec.duree_jours} jours) - Contrat {rec.name}",
                    'quantity': line.quantite * rec.duree_jours,
                    'price_unit': line.tarif_journalier,
                }))
            if rec.penalite_retard > 0:
                invoice_lines.append((0, 0, {
                    'name': f"Pénalité de retard ({rec.jours_retard} jours) - Contrat {rec.name}",
                    'quantity': 1,
                    'price_unit': rec.penalite_retard,
                }))
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': rec.partner_id.id,
                'invoice_origin': rec.name,
                'invoice_line_ids': invoice_lines,
            })
            rec.invoice_id = move.id
            rec.state = 'invoiced'

    def action_cancel(self):
        for rec in self:
            if rec.state == 'invoiced':
                raise ValidationError("Impossible d'annuler un contrat déjà facturé.")
            rec.state = 'cancelled'

    def action_reset_draft(self):
        for rec in self:
            if rec.state != 'cancelled':
                raise ValidationError("Seul un contrat annulé peut être remis en brouillon.")
            rec.state = 'draft'


class InovtechLocationLigne(models.Model):
    _name = 'inovtech.location.ligne'
    _description = 'Ligne Équipement Loué'

    location_id = fields.Many2one(
        'inovtech.location',
        string='Contrat de Location',
        required=True,
        ondelete='cascade'
    )
    product_id = fields.Many2one(
        'product.product',
        string='Matériel IT',
        required=True
    )
    numero_serie = fields.Char(string='N° Série / Asset Tag')
    quantite = fields.Integer(string='Quantité', default=1, required=True)
    tarif_journalier = fields.Float(string='Tarif / Jour (DH)', required=True)
    etat_retour = fields.Selection([
        ('ok', 'Bon état'),
        ('damaged', 'Endommagé'),
        ('missing', 'Manquant'),
    ], string='État au retour', default='ok')
    sous_total = fields.Float(
        string='Sous-total (DH)',
        compute='_compute_sous_total',
        store=True
    )

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.tarif_journalier:
            self.tarif_journalier = max(self.product_id.lst_price * 0.05, 50.0)

    @api.depends('quantite', 'tarif_journalier', 'location_id.duree_jours')
    def _compute_sous_total(self):
        for line in self:
            duree = line.location_id.duree_jours or 0
            line.sous_total = line.quantite * line.tarif_journalier * duree

    @api.constrains('quantite', 'tarif_journalier')
    def _check_positive_values(self):
        for line in self:
            if line.quantite <= 0:
                raise ValidationError("La quantité louée doit être strictement supérieure à 0.")
            if line.tarif_journalier < 0:
                raise ValidationError("Le tarif journalier ne peut pas être négatif.")
