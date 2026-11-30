"""Synthetic persistent notes for reset/authentication trials. Never use real data."""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(__file__).with_name('notes.json')
TOKEN = 'synthetic-example-token'  # deliberately public demo value, not a credential
PAGE = '''<!doctype html><meta charset="utf-8"><title>Synthetic persistent notes</title>
<style>body{font:20px system-ui;max-width:560px;margin:40px auto;background:#fafafa;color:#222}input,button{font:inherit;padding:10px}li{padding:10px}</style>
<h1>Demo notes</h1><p id="ready">Loading demo data</p>
<label>New note <input id="name"></label><button id="save">Save note</button>
<p id="status">No changes</p><ul id="list"></ul>
<script>
const list=document.querySelector('#list');
const draw=rows=>{list.replaceChildren(...rows.map(text=>{const li=document.createElement('li');li.textContent=text;return li}))};
fetch('/api/notes').then(async r=>{if(!r.ok)throw Error();draw(await r.json());document.querySelector('#ready').textContent='Ready'}).catch(()=>document.querySelector('#ready').textContent='Demo login needed');
document.querySelector('#save').onclick=async()=>{const r=await fetch('/api/notes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:document.querySelector('#name').value})});if(r.ok){draw(await r.json());document.querySelector('#status').textContent='Saved'}};
</script>'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, kind='application/json'):
        data = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == '/':
            return self.send(200, PAGE, 'text/html; charset=utf-8')
        if self.path == '/api/notes':
            if self.headers.get('Authorization') != TOKEN:
                return self.send(401, '{}')
            return self.send(200, DATA.read_text())
        self.send(404, '{}')

    def do_POST(self):
        if self.path != '/api/notes' or self.headers.get('Authorization') != TOKEN:
            return self.send(401, '{}')
        try:
            value = json.loads(self.rfile.read(min(4096, int(self.headers.get('Content-Length', 0)))))['text']
            if not isinstance(value, str) or not 1 <= len(value.strip()) <= 200:
                raise ValueError()
            rows = json.loads(DATA.read_text()) + [value]
            DATA.write_text(json.dumps(rows))
            self.send(200, json.dumps(rows))
        except (ValueError, KeyError):
            self.send(400, '{}')


if __name__ == '__main__':
    if sys.argv[1:] == ['reset']:
        DATA.write_text('[]\n')
    else:
        if not DATA.exists():
            DATA.write_text('[]\n')
        ThreadingHTTPServer(('127.0.0.1', int(sys.argv[1])), Handler).serve_forever()
