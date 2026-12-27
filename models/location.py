from odoo import models, fields, api
from odoo.exceptions import ValidationError


class InovtechLocation(models.Model):
    _name = 'inovtech.location'
    _description = 'Contrat de Location Matériel IT'
    _order = 'date_debut desc, id desc'

    # Champs non modifiables une fois le matériel sorti (mêmes règles que le formulaire,
    # mais appliquées côté serveur : import, RPC, calendrier...).
    _CHAMPS_VERROUILLES_SORTIE = {'partner_id', 'warehouse_id', 'date_debut', 'date_fin_prevue', 'taux_penalite'}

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
        string='Date de retour réelle',
        copy=False
    )
    state = fields.Selection([
        ('draft', 'Brouillon'),
        ('confirmed', 'Confirmé'),
        ('ongoing', 'En cours (Sorti)'),
        ('returned', 'Retourné'),
        ('invoiced', 'Facturé'),
        ('cancelled', 'Annulé'),
    ], string='Statut', default='draft', required=True, copy=False)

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
        string='Jours de retard facturés',
        compute='_compute_montants',
        store=True
    )
    # Copié depuis les paramètres à la création : changer le réglage ne modifie pas
    # les contrats existants.
    taux_penalite = fields.Float(
        string='Taux de pénalité (%)',
        default=lambda self: self.env['ir.config_parameter'].sudo().get_float(
            'inovtech_location_it.taux_penalite', 120.0),
        readonly=True,
        copy=False
    )
    # Non stocké : dépend de la date du jour tant que le matériel n'est pas rendu.
    retard_actuel = fields.Integer(
        string='Jours de retard',
        compute='_compute_retard_actuel'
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
    frais_degats = fields.Float(
        string='Frais de dégâts (DH)',
        compute='_compute_montants',
        store=True
    )
    degat_sans_frais = fields.Boolean(compute='_compute_degat_sans_frais')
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
        contrats = super().create(vals_list)
        if any(rec.state != 'draft' or rec.invoice_id for rec in contrats):
            raise ValidationError("Un nouveau contrat doit être créé à l'état brouillon et sans facture.")
        return contrats

    def write(self, vals):
        # Le statut et la facture ne changent que par les boutons du workflow (_changer_etat).
        if 'state' in vals or 'invoice_id' in vals:
            raise ValidationError("Le statut et la facture d'un contrat ne se modifient que par les boutons d'action.")
        for rec in self:
            if rec.state in ('invoiced', 'cancelled'):
                raise ValidationError(f"Le contrat {rec.name} est facturé ou annulé : il n'est plus modifiable.")
            if rec.state in ('ongoing', 'returned') and self._CHAMPS_VERROUILLES_SORTIE & vals.keys():
                raise ValidationError(
                    f"Le matériel du contrat {rec.name} est déjà sorti : "
                    "le client, le hub, les dates prévues et le taux de pénalité ne sont plus modifiables."
                )
        return super().write(vals)

    def _changer_etat(self, state, **vals):
        """Transition interne : méthode privée, donc non appelable par RPC."""
        return super().write({'state': state, **vals})

    @api.ondelete(at_uninstall=False)
    def _unlink_sauf_contrat_actif(self):
        for rec in self:
            if rec.state not in ('draft', 'cancelled'):
                raise ValidationError(
                    f"Le contrat {rec.name} ne peut pas être supprimé : "
                    "seul un contrat en brouillon ou annulé peut l'être."
                )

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
        'taux_penalite',
        'ligne_ids.sous_total',
        'ligne_ids.tarif_journalier',
        'ligne_ids.quantite',
        'ligne_ids.etat_retour',
        'ligne_ids.frais_degat'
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
            rec.penalite_retard = retard * tarif_jour_global * rec.taux_penalite / 100
            rec.frais_degats = sum(line._frais_a_facturer() for line in rec.ligne_ids)
            rec.montant_total = sous_total + rec.penalite_retard + rec.frais_degats

    @api.depends('state', 'date_fin_prevue', 'date_retour_reelle')
    @api.depends_context('tz')
    def _compute_retard_actuel(self):
        today = fields.Date.context_today(self)
        for rec in self:
            retard = 0
            if rec.state in ('ongoing', 'returned', 'invoiced') and rec.date_fin_prevue:
                retard = ((rec.date_retour_reelle or today) - rec.date_fin_prevue).days
            rec.retard_actuel = max(retard, 0)

    @api.depends('ligne_ids.etat_retour', 'ligne_ids.frais_degat')
    def _compute_degat_sans_frais(self):
        for rec in self:
            rec.degat_sans_frais = any(
                line.etat_retour in ('damaged', 'missing') and not line.frais_degat
                for line in rec.ligne_ids
            )

    @api.constrains('date_debut', 'date_fin_prevue', 'date_retour_reelle')
    def _check_dates(self):
        for rec in self:
            if rec.date_debut and rec.date_fin_prevue and rec.date_fin_prevue < rec.date_debut:
                raise ValidationError("La date de retour prévue ne peut pas être antérieure à la date de début.")
            if rec.date_retour_reelle and rec.date_debut and rec.date_retour_reelle < rec.date_debut:
                raise ValidationError("La date de retour réelle ne peut pas être antérieure à la date de début.")

    def _periode_occupation(self):
        """Période pendant laquelle le matériel est indisponible. Un matériel sorti et
        non rendu reste indisponible même après la date de retour prévue."""
        self.ensure_one()
        if self.state == 'ongoing':
            today = fields.Date.context_today(self)
            return min(self.date_debut, today), max(self.date_fin_prevue, today)
        return self.date_debut, self.date_fin_prevue

    @api.constrains('state', 'date_debut', 'date_fin_prevue', 'ligne_ids')
    def _check_disponibilite(self):
        """Un même équipement (article + n° de série) ne peut pas être réservé ou sorti
        sur deux contrats dont les périodes se chevauchent."""
        for rec in self.filtered(lambda c: c.state in ('confirmed', 'ongoing')):
            debut, fin = rec._periode_occupation()
            lignes = rec.ligne_ids.filtered(lambda l: l._cle_equipement())
            autres = self.env['inovtech.location.ligne'].search([
                ('product_id', 'in', lignes.product_id.ids),
                ('numero_serie', '!=', False),
                ('location_id.state', 'in', ('confirmed', 'ongoing')),
            ])
            for line in lignes:
                for autre in autres - line:
                    if autre._cle_equipement() != line._cle_equipement():
                        continue
                    autre_debut, autre_fin = autre.location_id._periode_occupation()
                    if debut <= autre_fin and autre_debut <= fin:
                        raise ValidationError(
                            f"L'équipement {line.product_id.display_name} (n° {line.numero_serie}) "
                            f"est déjà réservé ou sorti sur le contrat {autre.location_id.name} "
                            f"du {autre_debut:%d/%m/%Y} au {autre_fin:%d/%m/%Y}."
                        )

    def action_confirm(self):
        for rec in self:
            if rec.state != 'draft':
                raise ValidationError("Seul un contrat en brouillon peut être confirmé.")
            if not rec.ligne_ids:
                raise ValidationError("Vous devez ajouter au moins un équipement avant de confirmer le contrat.")
            rec._changer_etat('confirmed')

    def action_start(self):
        for rec in self:
            if rec.state != 'confirmed':
                raise ValidationError("Seul un contrat confirmé peut être démarré.")
            rec._changer_etat('ongoing')

    def action_return(self):
        for rec in self:
            if rec.state != 'ongoing':
                raise ValidationError("Seul un contrat en cours peut être retourné.")
            if not rec.date_retour_reelle:
                rec.date_retour_reelle = fields.Date.context_today(self)
            rec._changer_etat('returned')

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
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': rec.partner_id.id,
                'invoice_origin': rec.name,
                'invoice_line_ids': invoice_lines,
            })
            supplements = rec._lignes_supplements(move)
            if supplements:
                move.write({'invoice_line_ids': supplements})
            rec._changer_etat('invoiced', invoice_id=move.id)

    def _lignes_supplements(self, move):
        """Lignes de pénalité et de dégâts, avec la même TVA que l'équipement concerné."""
        self.ensure_one()
        commandes = []
        penalites = {}
        for line, move_line in zip(self.ligne_ids, move.invoice_line_ids):
            taxes = move_line.tax_ids
            penalite = self.jours_retard * line.quantite * line.tarif_journalier * self.taux_penalite / 100
            penalites[taxes] = penalites.get(taxes, 0.0) + penalite
            if line._frais_a_facturer() > 0:
                etat = dict(line._fields['etat_retour'].selection)[line.etat_retour]
                commandes.append((0, 0, {
                    'name': f"Frais matériel {etat.lower()} : {line.product_id.display_name} - Contrat {self.name}",
                    'quantity': 1,
                    'price_unit': line.frais_degat,
                    'tax_ids': [(6, 0, taxes.ids)],
                }))
        for taxes, montant in penalites.items():
            if montant > 0:
                commandes.append((0, 0, {
                    'name': f"Pénalité de retard ({self.jours_retard} jours) - Contrat {self.name}",
                    'quantity': 1,
                    'price_unit': montant,
                    'tax_ids': [(6, 0, taxes.ids)],
                }))
        return commandes

    def action_view_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Facture',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
        }

    def action_cancel(self):
        for rec in self:
            if rec.state == 'invoiced':
                raise ValidationError("Impossible d'annuler un contrat déjà facturé.")
            rec._changer_etat('cancelled')

    def action_reset_draft(self):
        for rec in self:
            if rec.state != 'cancelled':
                raise ValidationError("Seul un contrat annulé peut être remis en brouillon.")
            # Nouveau départ : on efface le retour précédent, sinon l'ancienne pénalité réapparaît.
            rec._changer_etat('draft', date_retour_reelle=False)
            rec.ligne_ids.write({'etat_retour': 'ok', 'frais_degat': 0.0})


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
    frais_degat = fields.Float(
        string='Frais dégât (DH)',
        help="Montant total refacturé au client pour un matériel endommagé ou manquant."
    )
    sous_total = fields.Float(
        string='Sous-total (DH)',
        compute='_compute_sous_total',
        store=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        lignes = super().create(vals_list)
        lignes._verifier_modifiable()
        return lignes

    def write(self, vals):
        self._verifier_modifiable(vals)
        res = super().write(vals)
        if 'location_id' in vals:
            self._verifier_modifiable()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_sauf_contrat_clos(self):
        self._verifier_modifiable()

    def _verifier_modifiable(self, vals=()):
        """Après le retour, seuls l'état du matériel et les frais restent modifiables."""
        constat_retour = bool(vals) and set(vals) <= {'etat_retour', 'frais_degat'}
        for line in self:
            state = line.location_id.state
            if state in ('invoiced', 'cancelled') or (state == 'returned' and not constat_retour):
                raise ValidationError(
                    f"Les équipements du contrat {line.location_id.name} ne sont plus modifiables."
                )

    def _cle_equipement(self):
        """Identifie un équipement physique ; False si aucun n° de série n'est saisi."""
        self.ensure_one()
        numero = (self.numero_serie or '').strip().upper()
        return bool(numero) and (self.product_id.id, numero)

    def _frais_a_facturer(self):
        self.ensure_one()
        return self.frais_degat if self.etat_retour in ('damaged', 'missing') else 0.0

    @api.onchange('etat_retour')
    def _onchange_etat_retour(self):
        # Manquant : on propose la valeur de remplacement. Endommagé : montant à estimer.
        if self.etat_retour == 'missing':
            self.frais_degat = self.product_id.lst_price * self.quantite
        else:
            self.frais_degat = 0.0

    @api.constrains('product_id', 'numero_serie', 'location_id')
    def _check_disponibilite(self):
        self.location_id._check_disponibilite()

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.tarif_journalier:
            self.tarif_journalier = max(self.product_id.lst_price * 0.05, 50.0)

    @api.depends('quantite', 'tarif_journalier', 'location_id.duree_jours')
    def _compute_sous_total(self):
        for line in self:
            duree = line.location_id.duree_jours or 0
            line.sous_total = line.quantite * line.tarif_journalier * duree

    @api.constrains('quantite', 'tarif_journalier', 'frais_degat')
    def _check_positive_values(self):
        for line in self:
            if line.quantite <= 0:
                raise ValidationError("La quantité louée doit être strictement supérieure à 0.")
            if line.tarif_journalier < 0:
                raise ValidationError("Le tarif journalier ne peut pas être négatif.")
            if line.frais_degat < 0:
                raise ValidationError("Les frais de dégât ne peuvent pas être négatifs.")
