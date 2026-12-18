{
    'name': 'TBU-UIS Catalog',
    'version': '20.0.1.0.0',
    'summary': 'Danh mục đào tạo TBU-UIS',
    'category': 'Education',
    'author': 'TBU-UIS Team',
    'license': 'LGPL-3',
    'depends': ['tbu_base'],
    'data': [
        'security/ir.access.csv',
        'views/tbu_organization_views.xml',
        'views/tbu_calendar_facility_views.xml',
        'views/res_users_views.xml',
        'views/tbu_catalog_import_wizard_views.xml',
        'views/tbu_catalog_menus.xml',
    ],
    'installable': True,
    'application': False,
}
