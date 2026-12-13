"""Local preview: <slug>.localhost:8765 -> apps/<slug>, localhost:8765 -> site root. Mirrors cPanel's per-app document roots."""
import http.server, os, sys, functools
ROOT = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/ashbuild.app-site'
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        host = (self.headers.get('Host') or '').split(':')[0]
        base = ROOT
        if host.endswith('.localhost'):
            sub = host[:-len('.localhost')]
            cand = os.path.join(ROOT, 'apps', sub)
            if os.path.isdir(cand):
                base = cand
        path = path.split('?', 1)[0].split('#', 1)[0]
        p = os.path.normpath(os.path.join(base, path.lstrip('/')))
        if not p.startswith(base):
            return base
        return p
    def log_message(self, *a):
        pass
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()
http.server.ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
