from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    ApprovedArticleLogView,
    ArticleViewSet,
    NewsletterViewSet,
    PublisherViewSet,
    article_detail,
    editor_approve_article,
    editor_pending_articles,
    home,
    newsletter_list,
)

router = DefaultRouter()
router.register('articles', ArticleViewSet, basename='articles')
router.register('publishers', PublisherViewSet, basename='publishers')
router.register('newsletters', NewsletterViewSet, basename='newsletters')

urlpatterns = [
    path('', home, name='home'),
    path('articles/<int:pk>/', article_detail, name='article-detail'),
    path('newsletters/', newsletter_list, name='newsletter-list'),
    path('editor/pending/', editor_pending_articles, name='editor-pending-articles'),
    path('editor/approve/<int:pk>/', editor_approve_article, name='editor-approve-article'),
    path('api/', include(router.urls)),
    path('api/approved/', ApprovedArticleLogView.as_view(), name='approved-log'),
]
