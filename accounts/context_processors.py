from django.conf import settings
from django.urls import NoReverseMatch, reverse
from django.utils.text import slugify


def nav_links(request):
    """Builds the sidebar from settings.MODELMESH_NAV so each app can add its own link.

    Each link's icon is static/img/icons.svg#i-<slugified label>, for example i-api-keys.
    Signed-in users also get their latest requests for the sidebar's "Recent" list; the
    query only runs when a page actually shows the sidebar.
    """
    links = []
    for label, url_name in settings.MODELMESH_NAV:
        try:
            url = reverse(url_name)
        except NoReverseMatch:
            continue
        links.append({"label": label, "url": url, "active": request.path.startswith(url), "icon": slugify(label)})
    context = {"nav_links": links}
    if request.user.is_authenticated:
        context["recent_requests"] = request.user.request_logs.only("id", "prompt", "status", "created_at")[:6]
    return context
