{
    'name': 'TBU-UIS Academic Records',
    'version': '20.0.1.0.0',
    'category': 'Education',
    'author': 'TBU-UIS Team',
    'license': 'LGPL-3',
    'depends': ['tbu_curriculum', 'tbu_people'],
    'data': [
        'security/ir.access.csv',
        'views/tbu_academic_record_views.xml',
        'views/tbu_record_import_wizard_views.xml',
        'views/tbu_records_menus.xml',
    ],
    'application': False,
    'installable': True,
}
