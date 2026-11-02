"""Vercel entry point: every API request requires the server-side bearer key."""

from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from artha_api import Handler


class handler(Handler):
    protected = True

    def do_GET(self):
        url = urlsplit(self.path)
        params = parse_qsl(url.query, keep_blank_values=True)
        route = unquote(url.path.removeprefix("/api/v1/"))
        if ("path", route) in params:
            params.remove(("path", route))  # Vercel adds the rewrite capture to the query.
            self.path = urlunsplit(("", "", url.path, urlencode(params), ""))
        super().do_GET()

    do_HEAD = do_GET
