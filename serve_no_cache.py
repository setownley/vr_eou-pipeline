# save as serve_no_cache.py

from http.server import HTTPServer, SimpleHTTPRequestHandler

class NoCacheHTTPRequestHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        # Add no-cache headers
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        SimpleHTTPRequestHandler.end_headers(self)

if __name__ == '__main__':
    PORT = 8080
    server_address = ('', PORT)
    httpd = HTTPServer(server_address, NoCacheHTTPRequestHandler)
    print(f"Serving HTTP on port {PORT} (no cache)...")
    httpd.serve_forever()
