"""Shared HTTP helpers for the outgoing requests Spulenheld makes."""

import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Turn redirects into HTTPError.

    Callers either check each target before following it (catalogs) or must
    never forward credentials to another location (Bambu Cloud, webhooks,
    PrusaLink).
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
