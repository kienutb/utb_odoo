{
    'name': 'TBU-UIS Base',
    'version': '20.0.1.0.0',
    'summary': 'Nền tảng hệ thống, phân quyền 6 vai trò và tham số cấu hình phiên bản hóa cho TBU-UIS',
    'category': 'Technical',
    'author': 'TBU-UIS Team',
    'license': 'LGPL-3',
    'depends': ['base'],
    'data': [
        'security/tbu_base_security.xml',
        'security/ir.access.csv',
        'data/tbu_base_data.xml',
        'views/tbu_system_parameter_views.xml',
        'views/tbu_base_menus.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
