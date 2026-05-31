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
	name = models.CharField(max_length=255)

	def __str__(self):
		return self.name


class CustomUser(AbstractUser):
	role = models.CharField(max_length=20, choices=ROLE_CHOICES)
	subscribed_publishers = models.ManyToManyField(Publisher, blank=True)
	subscribed_journalists = models.ManyToManyField('self', blank=True, symmetrical=False)

	def save(self, *args, **kwargs):
		super().save(*args, **kwargs)
		self._sync_group_with_role()
		self._sync_role_specific_fields()

	def _sync_group_with_role(self):
		group_name = ROLE_GROUP_MAP.get(self.role)
		if not group_name:
			return

		group, _ = Group.objects.get_or_create(name=group_name)
		self.groups.set([group])

	def _sync_role_specific_fields(self):
		if self.role == 'journalist':
			self.subscribed_publishers.clear()
			self.subscribed_journalists.clear()


class Article(models.Model):
	title = models.CharField(max_length=255)
	content = models.TextField()
	author = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
	created_at = models.DateTimeField(auto_now_add=True)
	approved = models.BooleanField(default=False)
	publisher = models.ForeignKey(Publisher, on_delete=models.SET_NULL, null=True, blank=True)

	def __str__(self):
		return self.title

	def subscriber_emails(self):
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
	title = models.CharField(max_length=255)
	description = models.TextField()
	created_at = models.DateTimeField(auto_now_add=True)
	author = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
	articles = models.ManyToManyField(Article)

	def __str__(self):
		return self.title
