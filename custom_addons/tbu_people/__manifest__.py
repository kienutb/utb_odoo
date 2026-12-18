{
    'name': 'TBU People',
    'version': '20.0.1.0.0',
    'summary': 'Hồ sơ Sinh viên, Giảng viên & Tài khoản Portal TBU-UIS',
    'category': 'Education',
    'author': 'TBU-UIS Team',
    'license': 'LGPL-3',
    'depends': ['tbu_catalog', 'hr', 'portal'],
    'data': [
        'security/ir.access.csv',
        'views/tbu_portal_account_wizard_views.xml',
        'views/tbu_student_views.xml',
        'views/tbu_lecturer_views.xml',
        'views/tbu_admin_class_views.xml',
        'views/tbu_people_menus.xml',
    ],
    'installable': True,
    'application': False,
}
