{
    'name': 'InovTech - Location Matériel IT',
    'version': '1.0',
    'summary': 'Gestion des contrats de location de matériel informatique B2B',
    'description': """
        Module personnalisé pour InovTech permettant de gérer la location
        d'équipements informatiques (serveurs, postes, réseau) avec suivi des dates,
        calcul automatique des tarifs et pénalités de retard, facturation intégrée
        et édition de contrat PDF QWeb.
    """,
    'category': 'Services/Rental',
    'author': 'Yassine Lhamidi, Mohamed El Amine Jayed, Ilyass Bahri, Yahya Ahbala',
    'website': 'https://github.com/ilyassbaa/inovtech_location_it',,
    'depends': ['base', 'product', 'stock', 'account'],
    'data': [
        'security/location_security.xml',
        'security/ir.access.csv',
        'views/location_views.xml',
        'report/location_report.xml',
    ],
    'demo': [
        'demo/location_demo.xml',
    ],
    'installable': True,
    'application': True,
    'license': 'LGPL-3',
}