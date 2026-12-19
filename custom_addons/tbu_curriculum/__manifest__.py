{
    'name': 'TBU-UIS Curriculum',
    'version': '20.0.1.0.0',
    'summary': 'Học phần và Chương trình đào tạo TBU-UIS',
    'category': 'Education',
    'author': 'TBU-UIS Team',
    'license': 'LGPL-3',
    'depends': ['tbu_catalog'],
    'data': [
        'security/ir.access.csv',
        'views/tbu_course_views.xml',
        'views/tbu_curriculum_views.xml',
        'views/tbu_curriculum_import_wizard_views.xml',
        'views/tbu_curriculum_menus.xml',
    ],
    'application': False,
    'installable': True,
}
