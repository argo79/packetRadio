"""Mini server HTTP per la MAPPA (Leaflet/OSM) con filtri per sorgente."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import positions

HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>packetRadio MAP</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>html,body,#m{height:100%;margin:0}
#panel{position:absolute;z-index:1000;top:8px;left:8px;background:#050505cc;color:#00ff9c;
font-family:monospace;padding:8px;border:1px solid #00ff9c}</style></head>
<body><div id="m"></div><div id="panel"></div>
<script>
var map=L.map('m').setView([41.9,12.5],6);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19}).addTo(map);
var colors={direwolf:'#00ff9c',RF:'#00ff9c',LoRa:'#22d3ee',iGate:'#ff7a00'};
var layers={};
function colorOf(s){return colors[s]||'#38bdf8'}
function render(data){
  for(var k in layers){map.removeLayer(layers[k]);}
  layers={};
  var filt={};document.querySelectorAll('.src').forEach(function(c){filt[c.value]=c.checked});
  data.forEach(function(p){
    if(filt[p.source]===false)return;
    var mk=L.circleMarker([p.lat,p.lon],{radius:6,color:colorOf(p.source),weight:2});
    mk.bindPopup('<b>'+p.call+'</b><br>'+p.source+'<br>'+(p.comment||''));
    if(!layers[p.source])layers[p.source]=L.layerGroup().addTo(map);
    layers[p.source].addLayer(mk);
    map.setView([p.lat,p.lon],map.getZoom()<6?7:map.getZoom());
  });
}
function buildPanel(data){
  var srcs={};data.forEach(function(p){srcs[p.source]=1});
  var el=document.getElementById('panel');var html='<b>packetRadio MAP</b><br>';
  var keys=Object.keys(srcs);
  if(!keys.length)html+='(nessuna posizione)<br>';
  keys.forEach(function(s){
    html+='<label><input type="checkbox" class="src" value="'+s+'" checked onchange="load()"> '+s+'</label><br>';
  });
  el.innerHTML=html;
}
function load(){fetch('/positions.json').then(function(r){return r.json()})
  .then(function(d){buildPanel(d);render(d);});}
load();setInterval(load,4000);
</script></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    cfg: dict = {}

    def log_message(self, *a):  # silenzia i log HTTP
        pass

    def do_GET(self):
        if self.path.startswith("/positions.json"):
            data = list(positions.snapshot(self.cfg) or [])
            try:
                from . import aprs_ingest
                for s in aprs_ingest.STATIONS.values():
                    data.append({"call": s.get("call"), "lat": s.get("lat"), "lon": s.get("lon"),
                                 "comment": s.get("comment"),
                                 "source": s.get("source", "APRS")})
            except Exception:  # noqa: BLE001
                pass
            body = json.dumps(data).encode()
            ctype = "application/json"
        else:
            body = HTML.encode()
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(cfg: dict, port: int = 8088):
    _Handler.cfg = cfg
    return ThreadingHTTPServer(("127.0.0.1", int(port)), _Handler)


def open_map(cfg: dict, port: int | None = None, open_browser: bool = True) -> dict:
    """Avvia il mapserver (in background) e apre il browser sulla mappa."""
    import threading
    import webbrowser
    port = int(port or cfg.get("map_port") or 8088)
    url = f"http://127.0.0.1:{port}/"
    try:
        srv = serve(cfg, port)
    except OSError:
        srv = None
    if srv is not None:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True, "detail": f"mappa su {url}"}
