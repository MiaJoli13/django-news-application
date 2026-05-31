"""
newsapp.models
==============

Database models for the Django News Application.

Defines the custom user model with role-based access, along with Publisher,
Article, and Newsletter models.
"""

from django.contrib.auth.models import AbstractUser, Group
from django.db import models


ROLE_CHOICES = (
	('reader', 'Reader'),
	('editor', 'Editor'),
	('journalist', 'Journalist'),
)

ROLE_GROUP_MAP = {
	'reader': 'Reader',
	'editor': 'Editor',
	'journalist': 'Journalist',
}


class Publisher(models.Model):
	"""Represents a news publisher or organisation."""

	name = models.CharField(max_length=255)

	def __str__(self):
		"""Return the publisher's name as its string representation."""
		return self.name


class CustomUser(AbstractUser):
	"""
	Extended user model with a role field and subscription relationships.

	Roles: reader, editor, journalist.
	Readers may subscribe to publishers and journalists.
	"""

	role = models.CharField(max_length=20, choices=ROLE_CHOICES)
	subscribed_publishers = models.ManyToManyField(Publisher, blank=True)
	subscribed_journalists = models.ManyToManyField('self', blank=True, symmetrical=False)

	def save(self, *args, **kwargs):
		super().save(*args, **kwargs)
		self._sync_group_with_role()
		self._sync_role_specific_fields()

	def _sync_group_with_role(self):
		"""Assign the user to the Django group that matches their role."""
		group_name = ROLE_GROUP_MAP.get(self.role)
		if not group_name:
			return

		group, _ = Group.objects.get_or_create(name=group_name)
		self.groups.set([group])

	def _sync_role_specific_fields(self):
		"""Clear subscription fields for roles that do not support them."""
		if self.role == 'journalist':
			self.subscribed_publishers.clear()
			self.subscribed_journalists.clear()


class Article(models.Model):
	"""
	A news article written by a journalist.

	Articles require editor approval before becoming publicly visible.
	"""

	title = models.CharField(max_length=255)
	content = models.TextField()
	author = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
	created_at = models.DateTimeField(auto_now_add=True)
	approved = models.BooleanField(default=False)
	publisher = models.ForeignKey(Publisher, on_delete=models.SET_NULL, null=True, blank=True)

	def __str__(self):
		return self.title

	def subscriber_emails(self):
		"""
		Return a list of email addresses for readers subscribed to this
		article's author or publisher.
		"""
		from django.contrib.auth import get_user_model

		User = get_user_model()
		queryset = User.objects.filter(role='reader')
		if self.publisher_id:
			queryset = queryset.filter(
				models.Q(subscribed_publishers=self.publisher)
				| models.Q(subscribed_journalists=self.author)
			)
		else:
			queryset = queryset.filter(subscribed_journalists=self.author)

		return list(queryset.exclude(email='').values_list('email', flat=True).distinct())


class Newsletter(models.Model):
	"""
	A curated collection of approved articles grouped under a single title.
	"""

	title = models.CharField(max_length=255)
	description = models.TextField()
	created_at = models.DateTimeField(auto_now_add=True)
	author = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
	articles = models.ManyToManyField(Article)

	def __str__(self):
		return self.title
