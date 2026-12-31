import http.server,sys,functools
class H(http.server.SimpleHTTPRequestHandler):
    extensions_map={**http.server.SimpleHTTPRequestHandler.extensions_map,'.mjs':'text/javascript','.wasm':'application/wasm'}
    def log_message(self,*a):pass
http.server.ThreadingHTTPServer(('127.0.0.1',8123),functools.partial(H,directory='/tmp/w/full/site')).serve_forever()
