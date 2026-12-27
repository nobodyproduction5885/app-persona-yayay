from django.conf import settings


def google_maps_api_key(request):
    """Expose the Google Maps API key to templates that need map widgets."""
    return {
        'GOOGLE_MAPS_API_KEY': getattr(settings, 'GOOGLE_MAPS_API_KEY', ''),
    }
