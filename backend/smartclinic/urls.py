from django.contrib import admin
from django.urls import path, include, re_path
from django.views.generic import TemplateView
from django.conf import settings
from django.contrib.staticfiles.views import serve
from django.views.static import serve as static_serve
import os

# NOTE: No media URL serving — all files use Supabase Storage signed URLs

FRONTEND_DIR = os.path.join(settings.BASE_DIR, '..') # app2 folder

def serve_frontend_file(filename, content_type):
    """Serve a specific frontend file with the correct MIME type."""
    from django.http import FileResponse, Http404
    def view(request):
        filepath = os.path.join(FRONTEND_DIR, filename)
        if not os.path.exists(filepath):
            raise Http404
        response = FileResponse(open(filepath, 'rb'), content_type=content_type)
        return response
    return view

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', include('clinic.urls')),

    # ── Frontend static assets served directly ───────────────────────────────
    path('style.css', serve_frontend_file('style.css', 'text/css')),
    path('script.js', serve_frontend_file('script.js', 'application/javascript')),

    # ── Frontend SPA entry point ─────────────────────────────────────────────
    path('', TemplateView.as_view(template_name='index.html'), name='home'),
]

