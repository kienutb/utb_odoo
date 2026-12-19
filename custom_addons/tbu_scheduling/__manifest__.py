{
    'name': 'TBU-UIS Scheduling',
    'version': '20.0.1.0.0',
    'summary': 'Lớp học phần, phân công giảng viên và thời khóa biểu',
    'category': 'Education',
    'author': 'TBU-UIS Team',
    'license': 'LGPL-3',
    'depends': ['tbu_curriculum', 'tbu_people'],
    'data': [
        'security/ir.access.csv',
        'views/tbu_class_section_views.xml',
        'views/tbu_class_schedule_views.xml',
        'views/tbu_auto_schedule_wizard_views.xml',
        'views/tbu_timetable_grid_actions.xml',
        'views/tbu_scheduling_import_wizard_views.xml',
        'views/tbu_scheduling_menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'tbu_scheduling/static/src/timetable/**/*',
        ],
    },
    'application': False,
    'installable': True,
}
