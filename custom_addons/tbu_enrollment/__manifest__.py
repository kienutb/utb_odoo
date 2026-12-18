{
    'name': 'TBU-UIS Enrollment',
    'version': '20.0.1.0.0',
    'summary': 'Đăng ký tín chỉ, rút/đổi lớp và thời khóa biểu Portal TBU-UIS',
    'category': 'Education',
    'author': 'TBU-UIS Team',
    'license': 'LGPL-3',
    'depends': ['tbu_records', 'tbu_scheduling', 'tbu_portal'],
    'data': [
        'security/ir.access.csv',
        'data/tbu_enrollment_data.xml',
        'views/tbu_enrollment_period_views.xml',
        'views/tbu_enrollment_views.xml',
        'views/tbu_enrollment_menus.xml',
        'views/tbu_enrollment_portal_templates.xml',
    ],
    'application': False,
    'installable': True,
}
