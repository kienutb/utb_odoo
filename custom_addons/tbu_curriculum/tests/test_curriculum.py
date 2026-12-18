from psycopg2 import IntegrityError

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import CurriculumCase


@tagged('post_install', '-at_install')
class TestCurriculum(CurriculumCase):

    @mute_logger('odoo.sql_db')
    def test_04_group_tree_and_unique_keys(self):
        """TC-CUR-04: Nested groups, scope consistency and version/course keys."""
        curriculum = self.make_curriculum()
        root = self.make_group(curriculum)
        child = self.make_group(curriculum, 'CHILD', parent_id=root.id)
        grandchild = self.make_group(curriculum, 'LEAF', parent_id=child.id)
        line = self.make_line(curriculum, grandchild, self.course_a)
        self.assertTrue(root._fields['available_credits'].recursive)
        self.assertEqual(root.available_credits, 3)
        self.assertEqual(root.mandatory_credits, 3)
        line.is_mandatory = False
        self.assertEqual(root.mandatory_credits, 0)

        other = self.make_curriculum('CUR-V2', version=2)
        unrelated = self.make_group(other)
        with self.assertRaises(ValidationError):
            root.parent_id = grandchild
        with self.assertRaises(ValidationError):
            root.parent_id = unrelated
        with self.assertRaises(ValidationError):
            line.group_id = unrelated
        with self.assertRaises(UserError):
            root.curriculum_id = other
        with self.assertRaises(IntegrityError):
            self.make_group(curriculum, 'core')
        with self.assertRaises(ValidationError):
            self.make_group(curriculum, 'bad code')
        with self.assertRaises(IntegrityError):
            self.make_curriculum('DUPLICATE-VERSION')
        with self.assertRaises(IntegrityError):
            self.make_line(curriculum, root, self.course_a)

    def test_05_credit_validation_and_snapshots(self):
        """TC-CUR-05: Each approval condition and historical snapshot stability."""
        curriculum = self.make_curriculum(total_required_credits=0)
        with self.assertRaisesRegex(ValidationError, 'lớn hơn 0'):
            curriculum.action_approve()
        curriculum.total_required_credits = 3
        with self.assertRaisesRegex(ValidationError, 'ít nhất một'):
            curriculum.action_approve()
        root = self.make_group(curriculum, min_credits=4)
        child = self.make_group(curriculum, 'ELECTIVE', parent_id=root.id, group_type='elective', min_credits=2)
        line = self.make_line(curriculum, root, self.course_a)
        self.assertEqual(line.credits_snapshot, 3)
        with self.assertRaisesRegex(ValidationError, 'các khối gốc'):
            curriculum.action_approve()

        root.min_credits = 3
        with self.assertRaisesRegex(ValidationError, 'ELECTIVE'):
            curriculum.action_approve()
        elective = self.make_line(curriculum, child, self.course_c, is_mandatory=False)
        elective.course_id = self.course_b
        self.assertEqual(elective.credits_snapshot, 2)
        self.assertEqual(curriculum.total_available_credits, 5)
        curriculum.total_required_credits = 6
        with self.assertRaisesRegex(ValidationError, 'khả dụng'):
            curriculum.action_approve()
        curriculum.total_required_credits = 2
        with self.assertRaisesRegex(ValidationError, 'bắt buộc'):
            curriculum.action_approve()
        curriculum.total_required_credits = 3
        curriculum.action_approve()
        self.course_a.credits = 4
        self.assertEqual(line.course_credits, 4)
        self.assertEqual(line.credits_snapshot, 3)
        self.assertEqual(curriculum.total_mandatory_credits, 3)
        self.assertEqual(root.available_credits, 5)

    def test_06_lifecycle_and_versions(self):
        """TC-CUR-06: Approval, immutable metadata and children, and deep copy."""
        curriculum = self.make_curriculum()
        root = self.make_group(curriculum)
        child = self.make_group(curriculum, 'SECOND', parent_id=root.id)
        line = self.make_line(curriculum, child, self.course_a)
        with self.assertRaises(UserError):
            curriculum.with_context(_tbu_allow_approve=True).write({'state': 'approved'})
        with self.assertRaises(UserError):
            curriculum.write({'approved_by_id': self.office.id})
        curriculum.action_approve()
        self.assertEqual(curriculum.approved_by_id, self.office)
        self.assertTrue(curriculum.approved_at)

        action = curriculum.action_create_new_version()
        new = curriculum.browse(action['res_id'])
        self.assertEqual((new.state, new.version, new.code), ('draft', 2, 'CUR-V2'))
        self.assertEqual(new.group_ids.mapped('code'), root.code.split() + child.code.split())
        self.assertEqual(new.group_ids.filtered(lambda group: group.code == child.code).parent_id.code, root.code)
        self.assertEqual((new.line_ids.course_id, new.line_ids.group_id.code, new.line_ids.credits_snapshot),
                         (self.course_a, child.code, line.credits_snapshot))
        self.assertEqual(new.line_ids.group_id.curriculum_id, new)
        self.assertFalse(new.approved_by_id)
        with self.assertRaises(ValidationError):
            new.action_approve()

        for state in ('approved', 'archived'):
            self.assertEqual(curriculum.state, state)
            with self.assertRaises(UserError):
                curriculum.with_context(_tbu_allow_archive_version=True).write({'state': 'archived'})
            with self.assertRaises(UserError):
                curriculum.write({'note': 'Không được sửa'})
            with self.assertRaises(UserError):
                curriculum.write({'group_ids': [Command.clear()]})
            with self.assertRaises(UserError):
                self.make_group(curriculum, 'LATE')
            with self.assertRaises(UserError):
                self.make_line(curriculum, child, self.course_b)
            with self.assertRaises(UserError):
                child.write({'min_credits': 1})
            with self.assertRaises(UserError):
                line.write({'credits_snapshot': 9})
            with self.assertRaises(UserError):
                child.unlink()
            with self.assertRaises(UserError):
                line.unlink()
            if state == 'approved':
                curriculum.action_archive_version()
        self.assertEqual(curriculum.archived_by_id, self.office)
        self.assertTrue(curriculum.archived_at)
        from_archive = curriculum.browse(curriculum.action_create_new_version()['res_id'])
        self.assertEqual((from_archive.version, from_archive.state), (3, 'draft'))
        new.action_approve()
        self.assertEqual(new.state, 'approved')

    def test_07_unlink_integrity(self):
        """TC-CUR-07: Restrict referenced courses and delete draft trees leaf first."""
        self.make_rule(self.course_a, self.course_b, active=False)
        self.make_equivalence(self.course_a, self.course_c, active=False)
        for course in (self.course_a, self.course_b, self.course_c):
            with self.assertRaises(UserError):
                course.unlink()
        curriculum = self.make_curriculum()
        root = self.make_group(curriculum)
        child = self.make_group(curriculum, 'CHILD', parent_id=root.id)
        only_in_line = self.make_course('LINE-ONLY')
        line = self.make_line(curriculum, child, only_in_line)
        with self.assertRaises(UserError):
            only_in_line.unlink()
        with self.assertRaises(UserError):
            root.unlink()
        with self.assertRaises(UserError):
            child.unlink()
        approved = self.make_curriculum('CUR-V2', version=2)
        self.make_line(approved, self.make_group(approved), self.course_a)
        approved.action_approve()
        with self.assertRaises(UserError):
            approved.unlink()
        approved.action_archive_version()
        with self.assertRaises(UserError):
            approved.unlink()
        curriculum.unlink()
        for record in (curriculum, root, child, line):
            self.assertFalse(record.exists())
        only_in_line.unlink()
