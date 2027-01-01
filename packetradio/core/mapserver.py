"""Mini server HTTP per la MAPPA (Leaflet/OSM) con filtri per sorgente."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import positions

HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>packetRadio MAP</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
html,body,#m{height:100%;margin:0;background:#050505}
#panel{position:absolute;z-index:1000;top:8px;left:8px;max-height:calc(100% - 24px);overflow:auto;
 background:#050505e6;color:#00ff9c;font:12px/1.4 monospace;padding:8px 10px;
 border:1px solid #00ff9c;border-radius:6px;min-width:240px;max-width:320px}
#panel b.t{color:#ff7a00}
.row{display:flex;gap:6px;align-items:center;margin:2px 0;cursor:pointer}
.dot{width:9px;height:9px;border-radius:50%;display:inline-block;flex:0 0 9px}
.st{padding:3px 2px;border-bottom:1px solid #123014;cursor:pointer}
.st:hover{background:#0b1a10}
.k{color:#7bd6a8}
#meta{color:#37503a}
.leaflet-popup-content-wrapper{background:#050505;color:#00ff9c;border:1px solid #00ff9c}
.leaflet-popup-tip{background:#050505}
</style></head>
<body><div id="m"></div><div id="panel"></div>
<script>
var COLORS={direwolf:'#00ff9c',RF:'#00ff9c',LoRa:'#22d3ee',iGate:'#ff7a00',APRS:'#38bdf8'};
function colorOf(s){return COLORS[s]||'#38bdf8'}
var map=L.map('m').setView([41.9,12.5],6);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19}).addTo(map);
var layers={},marks={},homeMark=null,home=null,first=true,F={};
function ago(ts){if(!ts)return '-';var d=Math.max(0,Date.now()/1000-ts);
 if(d<60)return Math.round(d)+'s';if(d<3600)return Math.round(d/60)+'m';return Math.round(d/3600)+'h';}
function fmtKm(p){if(p.km===null||p.km===undefined)return '';
 var km=p.km<10?p.km.toFixed(1):Math.round(p.km);
 return km+'km '+(p.card||'')+' '+(p.bearing!==undefined&&p.bearing!==null?Math.round(p.bearing)+'\\u00b0':'');}
function clearLayers(){for(var k in layers){map.removeLayer(layers[k]);}layers={};marks={};}
function render(data){
 clearLayers();var pts=[],shown=0;
 data.forEach(function(p){
  if(F[p.source]===false)return;
  var col=colorOf(p.source);
  var mk=L.circleMarker([p.lat,p.lon],{radius:7,color:col,weight:2,fillColor:col,fillOpacity:0.35});
  mk.bindPopup('<b>'+p.call+'</b><br>sorgente: '+p.source+
   (fmtKm(p)?'<br>'+fmtKm(p):'')+'<br>agg: '+(p.ts?ago(p.ts)+' fa':'-')+
   (p.comment?'<br><span style="color:#7bd6a8">'+p.comment+'</span>':''));
  if(!layers[p.source])layers[p.source]=L.layerGroup().addTo(map);
  layers[p.source].addLayer(mk);
  marks[p.call]=mk;shown++;pts.push([p.lat,p.lon]);
 });
 if(home){
  if(homeMark)map.removeLayer(homeMark);
  homeMark=L.circleMarker([home.lat,home.lon],{radius:5,color:'#ff7a00',weight:3,
   fillColor:'#ff7a00',fillOpacity:0.9}).addTo(map);
  homeMark.bindPopup('<b>'+home.call+'</b> (io)<br>'+home.locator);
  pts.push([home.lat,home.lon]);
 }
 if(first&&pts.length){map.fitBounds(pts,{padding:[40,40],maxZoom:11});first=false;}
}
function focusStation(call){var mk=marks[call];if(!mk)return;
 map.setView(mk.getLatLng(),Math.max(map.getZoom(),10));mk.openPopup();}
function panel(data,meta){
 var srcs={};data.forEach(function(p){srcs[p.source]=(srcs[p.source]||0)+1;});
 var el=document.getElementById('panel');
 var h='<div><b class="t">packetRadio MAP</b> <span id="meta"></span></div><div id="filters"></div>';
 el.innerHTML=h;
 var f=document.getElementById('filters');
 Object.keys(srcs).forEach(function(s){
  if(F[s]===undefined)F[s]=true;
  var lab=document.createElement('label');lab.className='row';
  lab.innerHTML='<input type="checkbox" class="src" value="'+s+'"'+(F[s]?' checked':'')+
   ' onchange="F[this.value]=this.checked;load()"><span class="dot" style="background:'+
   colorOf(s)+'"></span>'+s+' ('+srcs[s]+')';
  f.appendChild(lab);
 });
 var list=document.createElement('div');
 var arr=data.slice().sort(function(a,b){return (a.km===null?1e9:a.km)-(b.km===null?1e9:b.km);});
 if(!arr.length){list.innerHTML='<div class="k">(nessuna posizione)</div>';}
 arr.forEach(function(p){
  var d=document.createElement('div');d.className='st';d.onclick=function(){focusStation(p.call);};
  d.innerHTML='<b>'+p.call+'</b> <span class="k">'+fmtKm(p)+'</span><br><span class="dot" style="background:'+
   colorOf(p.source)+'"></span> '+p.source+' &middot; '+ago(p.ts)+' <span class="k">'+
   p.lat.toFixed(3)+','+p.lon.toFixed(3)+'</span>';
  list.appendChild(d);
 });
 el.appendChild(list);
 var m=meta.auto||{};
 document.getElementById('meta').textContent='\\u00b7 '+
  (m.running?('auto '+Math.round(m.interval||0)+'s'):'auto off')+' \\u00b7 n='+data.length+
  (home?(' \\u00b7 '+home.locator):'');
}
function load(){
 Promise.all([fetch('/positions.json').then(function(r){return r.json();}),
              fetch('/meta.json').then(function(r){return r.json();})])
  .then(function(res){var data=res[0]||[],meta=res[1]||{};
   home=meta.home||null;panel(data,meta);render(data);})
  .catch(function(){});
}
load();setInterval(load,4000);
</script></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    cfg: dict = {}

    def log_message(self, *a):  # silenzia i log HTTP
        pass

    def do_GET(self):
        if self.path.startswith("/positions.json"):
            body = json.dumps(positions_payload(self.cfg)).encode()
            ctype = "application/json"
        elif self.path.startswith("/meta.json"):
            body = json.dumps(meta_payload(self.cfg)).encode()
            ctype = "application/json"
        else:
            body = HTML.encode()
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def _raw_positions(cfg: dict) -> list[dict]:
    """Posizioni da tutte le sorgenti: `positions.snapshot()` + store `aprs_ingest.STATIONS`."""
    data: list[dict] = []
    try:
        for p in (positions.snapshot(cfg) or []):
            data.append(dict(p, source=p.get("source") or "APRS"))
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import aprs_ingest
        for s in aprs_ingest.STATIONS.values():
            data.append({"call": s.get("call"), "lat": s.get("lat"), "lon": s.get("lon"),
                         "comment": s.get("comment"), "source": s.get("source", "APRS"),
                         "ts": s.get("ts")})
    except Exception:  # noqa: BLE001
        pass
    return data


def positions_payload(cfg: dict) -> list[dict]:
    """Lista per la mappa: dedup per nominativo + distanza/azimut dal locator utente."""
    from . import locator
    home = locator.origin(cfg)
    best: dict[str, dict] = {}
    for p in _raw_positions(cfg):
        try:
            lat, lon = float(p.get("lat")), float(p.get("lon"))
        except (TypeError, ValueError):
            continue
        call = str(p.get("call") or "?")
        cur = best.get(call)
        if cur is not None and (cur.get("ts") or 0) > (p.get("ts") or 0):
            continue
        rel = locator.rel(home, lat, lon) if home else {}
        best[call] = {
            "call": call, "lat": lat, "lon": lon,
            "comment": (p.get("comment") or "")[:120],
            "source": p.get("source") or "APRS",
            "ts": p.get("ts") or 0,
            "km": round(rel["km"], 2) if rel else None,
            "bearing": round(rel["bearing"], 1) if rel else None,
            "card": rel.get("card", ""),
        }
    return sorted(best.values(), key=lambda x: (x["km"] is None, x["km"] or 0.0, x["call"]))


def meta_payload(cfg: dict) -> dict:
    """Info per la UI mappa: posizione dell'operatore (locator) + stato auto-collect."""
    from . import aprs_ingest, locator
    from .config import call_with_ssid
    ident = cfg.get("identity", {}) or {}
    home = locator.origin(cfg)
    h = None
    if home:
        h = {"lat": home[0], "lon": home[1], "locator": ident.get("locator", ""),
             "call": call_with_ssid(ident.get("callsign"), ident.get("ssid"))}
    try:
        auto = aprs_ingest.auto_status()
    except Exception:  # noqa: BLE001
        auto = {}
    return {"home": h, "auto": auto, "map_port": cfg.get("map_port", 8088)}


def serve(cfg: dict, port: int = 8088):
    _Handler.cfg = cfg
    return ThreadingHTTPServer(("127.0.0.1", int(port)), _Handler)


def open_map(cfg: dict, port: int | None = None, open_browser: bool = True,
             auto: bool = True) -> dict:
    """Avvia il mapserver (in background), l'auto-collect stazioni e apre il browser."""
    import threading
    import webbrowser
    port = int(port or cfg.get("map_port") or 8088)
    url = f"http://127.0.0.1:{port}/"
    extra = ""
    if auto:
        try:
            from . import aprs_ingest
            r = aprs_ingest.start_auto(cfg)
            extra = " · " + r["detail"]
        except Exception:  # noqa: BLE001
            pass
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
    return {"ok": True, "detail": f"mappa su {url}{extra}"}
