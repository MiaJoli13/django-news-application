"""newsapp.views
===============

View functions and DRF ViewSets for the Django News Application.

Includes role-based permission classes, article approval workflow,
newsletter listing, and an internal approved-article logging endpoint.
"""

import requests
from django.conf import settings
from django.core.mail import send_mail
from django.db.models import Q
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Article, Newsletter, Publisher
from .serializers import ArticleSerializer, NewsletterSerializer, PublisherSerializer


def post_approved_log(base_url, article):
	"""
	Send a POST request to the internal approved-article log endpoint.

	Silently ignores any network errors so as not to interrupt the main flow.

	:param base_url: The base URL of the running Django application.
	:param article: The :class:`~newsapp.models.Article` instance that was approved.
	"""
	try:
		url = f'{base_url}{reverse("approved-log")}'
		requests.post(
			url,
			json={
				'article_id': article.id,
				'title': article.title,
				'author': article.author.username,
				'publisher': article.publisher.name if article.publisher else None,
			},
			headers={'X-Internal-Token': getattr(settings, 'INTERNAL_API_TOKEN', 'internal-dev-token')},
			timeout=5,
		)
	except requests.RequestException:
		pass


class ArticleRolePermission(permissions.BasePermission):
	"""
	Custom DRF permission that restricts article write operations by role.

	- Safe methods (GET, HEAD, OPTIONS): allowed for all.
	- POST: staff or journalists only.
	- PUT/PATCH/DELETE: staff, editors, or the article's own journalist.
	"""

	def has_permission(self, request, view):
		if request.method in permissions.SAFE_METHODS:
			return True
		if not request.user or not request.user.is_authenticated:
			return False

		if request.method == 'POST':
			return request.user.is_staff or request.user.role == 'journalist'

		if request.method in {'PUT', 'PATCH'}:
			return request.user.is_staff or request.user.role in {'journalist', 'editor'}

		if request.method == 'DELETE':
			return request.user.is_staff or request.user.role in {'journalist', 'editor'}

		return False

	def has_object_permission(self, request, view, obj):
		if request.method in permissions.SAFE_METHODS:
			return True

		if request.user.is_staff:
			return True

		if request.user.role == 'editor':
			return True

		if request.user.role == 'journalist' and request.method in {'PUT', 'PATCH'}:
			return obj.author_id == request.user.id

		if request.user.role == 'journalist' and request.method == 'DELETE':
			return obj.author_id == request.user.id

		return False


class NewsletterRolePermission(permissions.BasePermission):
	"""
	Custom DRF permission that restricts newsletter write operations.

	Write access is limited to staff, editors, and journalists.
	"""

	def has_permission(self, request, view):
		if request.method in permissions.SAFE_METHODS:
			return True
		if not request.user or not request.user.is_authenticated:
			return False
		return request.user.is_staff or request.user.role in {'editor', 'journalist'}


class ArticleViewSet(viewsets.ModelViewSet):
	"""
	ViewSet for listing, creating, updating, and deleting articles.

	Custom actions:
	- ``subscribed``: returns articles filtered by the reader's subscriptions.
	- ``approve``: marks an article as approved (editors only).
	"""

	serializer_class = ArticleSerializer
	permission_classes = [permissions.IsAuthenticated, ArticleRolePermission]

	def get_queryset(self):
		user = self.request.user
		if user.is_staff or user.role in {'editor', 'journalist'}:
			if user.role == 'journalist':
				return Article.objects.filter(Q(approved=True) | Q(author=user)).order_by('-created_at')
			return Article.objects.all().order_by('-created_at')
		return Article.objects.filter(approved=True).order_by('-created_at')

	def perform_create(self, serializer):
		serializer.save(author=self.request.user, approved=False)

	@action(detail=False, methods=['get'], url_path='subscribed')
	def subscribed(self, request):
		if request.user.role != 'reader' and not request.user.is_staff:
			return Response({'detail': 'Only readers can access subscribed articles.'}, status=status.HTTP_403_FORBIDDEN)

		queryset = Article.objects.filter(
			approved=True
		).filter(
			Q(author__in=request.user.subscribed_journalists.all())
			| Q(publisher__in=request.user.subscribed_publishers.all())
		).distinct().order_by('-created_at')

		serializer = self.get_serializer(queryset, many=True)
		return Response(serializer.data)

	@action(detail=True, methods=['post'], url_path='approve', permission_classes=[permissions.IsAuthenticated])
	def approve(self, request, pk=None):
		if not (request.user.is_staff or request.user.role == 'editor'):
			return Response({'detail': 'Only editors can approve articles.'}, status=status.HTTP_403_FORBIDDEN)

		article = self.get_object()
		article.approved = True
		article.save(update_fields=['approved'])

		subscriber_emails = article.subscriber_emails()
		if subscriber_emails:
			send_mail(
				subject=f'Approved article: {article.title}',
				message=(
					f'The article "{article.title}" has been approved and published.\n\n'
					f'Author: {article.author.username}\n'
				),
				from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@newsapp.local'),
				recipient_list=subscriber_emails,
				fail_silently=True,
			)

		self._post_approved_log(request, article)
		return Response(self.get_serializer(article).data, status=status.HTTP_200_OK)

	def _post_approved_log(self, request, article):
		base_url = request.build_absolute_uri('/')[:-1]
		post_approved_log(base_url, article)


class PublisherViewSet(viewsets.ModelViewSet):
	queryset = Publisher.objects.all().order_by('name')
	serializer_class = PublisherSerializer
	permission_classes = [permissions.IsAuthenticated]


class NewsletterViewSet(viewsets.ModelViewSet):
	queryset = Newsletter.objects.all().order_by('-created_at')
	serializer_class = NewsletterSerializer
	permission_classes = [permissions.IsAuthenticated, NewsletterRolePermission]

	def perform_create(self, serializer):
		serializer.save(author=self.request.user)


class ApprovedArticleLogView(APIView):
	permission_classes = [permissions.AllowAny]

	def post(self, request):
		token = request.headers.get('X-Internal-Token')
		expected = getattr(settings, 'INTERNAL_API_TOKEN', 'internal-dev-token')
		if token != expected:
			return Response({'detail': 'Invalid internal token.'}, status=status.HTTP_403_FORBIDDEN)

		article_id = request.data.get('article_id')
		title = request.data.get('title')
		if not article_id or not title:
			return Response({'detail': 'article_id and title are required.'}, status=status.HTTP_400_BAD_REQUEST)

		return Response({'status': 'logged', 'article_id': article_id}, status=status.HTTP_200_OK)


def home(request):
	"""Render the homepage with a list of all approved articles."""
	articles = Article.objects.filter(approved=True).select_related('author', 'publisher').order_by('-created_at')
	return render(request, 'newsapp/home.html', {'articles': articles})


def article_detail(request, pk):
	"""Render the detail page for a single approved article."""
	article = get_object_or_404(Article.objects.select_related('author', 'publisher'), pk=pk, approved=True)
	return render(request, 'newsapp/article_detail.html', {'article': article})


def newsletter_list(request):
	"""Render a page listing all newsletters with their linked articles."""
	newsletters = Newsletter.objects.select_related('author').prefetch_related('articles').order_by('-created_at')
	return render(request, 'newsapp/newsletter_list.html', {'newsletters': newsletters})


def _is_editor(user):
	return user.is_authenticated and (
		user.is_staff
		or user.role == 'editor'
		or user.groups.filter(name='Editor').exists()
	)


def editor_pending_articles(request):
	if not _is_editor(request.user):
		return HttpResponseForbidden('Editors only')

	pending_articles = Article.objects.filter(approved=False).select_related('author', 'publisher').order_by('-created_at')
	return render(request, 'newsapp/editor_pending.html', {'pending_articles': pending_articles})


@require_POST
def editor_approve_article(request, pk):
	if not _is_editor(request.user):
		return HttpResponseForbidden('Editors only')

	article = get_object_or_404(Article, pk=pk)
	article.approved = True
	article.save(update_fields=['approved'])

	subscriber_emails = article.subscriber_emails()
	if subscriber_emails:
		send_mail(
			subject=f'Approved article: {article.title}',
			message=f'The article "{article.title}" is now available.',
			from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@newsapp.local'),
			recipient_list=subscriber_emails,
			fail_silently=True,
		)

	base_url = request.build_absolute_uri('/')[:-1]
	post_approved_log(base_url, article)

	return redirect('editor-pending-articles')
