"""newsapp.signals
=================

Django signal handlers for the newsapp.

Creates role-based permission groups (Reader, Editor, Journalist) and
assigns appropriate permissions to each group after each migration run.
"""

from django.contrib.auth.models import Group, Permission
from django.db.models.signals import post_migrate
from django.dispatch import receiver


ROLE_PERMISSIONS = {
    'Reader': [
        'view_article',
        'view_newsletter',
        'view_publisher',
    ],
    'Editor': [
        'view_article',
        'change_article',
        'delete_article',
        'view_newsletter',
        'change_newsletter',
        'delete_newsletter',
    ],
    'Journalist': [
        'add_article',
        'view_article',
        'change_article',
        'delete_article',
        'add_newsletter',
        'view_newsletter',
        'change_newsletter',
        'delete_newsletter',
    ],
}


@receiver(post_migrate)
def create_role_groups(sender, **kwargs):
    """
    Create role groups and assign permissions after each database migration.

    Runs only for the ``newsapp`` app label to avoid redundant execution.
    Groups created: Reader, Editor, Journalist — each with a defined set
    of Django model permissions.
    """
    app_label = kwargs.get('app_config').label if kwargs.get('app_config') else ''
    if app_label != 'newsapp':
        return

    for group_name, codenames in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=group_name)
        permissions = Permission.objects.filter(codename__in=codenames)
        group.permissions.set(permissions)
