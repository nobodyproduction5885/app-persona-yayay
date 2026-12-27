from django.urls import path

from .views import (
    AboutView,
    BlogView,
    ContactView,
    FAQView,
    FeedListView,
    FilterFeedsView,
    HomeView,
    IndexView,
    LandingPageView,
    PricingView,
    PrivacyView,
    SupportView,
    TermsView,
)

app_name = "home"

urlpatterns = [
    path("", HomeView.as_view(), name="home"),
    path("index/", IndexView.as_view(), name="index"),
    path("landing/", LandingPageView.as_view(), name="landing_page"),
    path("about/", AboutView.as_view(), name="about"),
    path("blog/", BlogView.as_view(), name="blog"),
    path("contact/", ContactView.as_view(), name="contact"),
    path("faq/", FAQView.as_view(), name="faq"),
    path("pricing/", PricingView.as_view(), name="pricing"),
    path("privacy/", PrivacyView.as_view(), name="privacy"),
    path("support/", SupportView.as_view(), name="support"),
    path("terms/", TermsView.as_view(), name="terms"),
    path("feeds/", FeedListView.as_view(), name="feeds"),
    path("filter-feeds/", FilterFeedsView.as_view(), name="filter_feeds"),
]
