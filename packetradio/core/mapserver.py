"""Mini server HTTP per la MAPPA (Leaflet) con filtri sorgente e **tile offline**.

Base layers: tile offline dalla cartella mappe (``maps/``: cartelle XYZ o ``*.mbtiles``),
piu' **OSM online** (fallback) e **OpenTopoMap online**. Leaflet e' servito in locale
(``packetradio/static``) cosi' la mappa funziona anche senza internet.
"""
from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote

from . import positions, tiles

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
_TILE_RE = re.compile(r"^/tiles/([^/]+)/(\d+)/(\d+)/(\d+)\.(png|jpg|jpeg|webp|pbf|mvt)$")
_STATIC_OK = {"leaflet.js": "application/javascript; charset=utf-8",
              "leaflet.css": "text/css; charset=utf-8",
              "leaflet.vectorgrid.js": "application/javascript; charset=utf-8"}
_STATIC_CACHE: dict = {}

HTML = """<!doctype html>
<html><head><meta charset="utf-8"><title>packetRadio MAP</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/leaflet.css"/>
<script src="/leaflet.js"></script>
<script src="/leaflet.vectorgrid.js"></script>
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
var VSTYLE={
 water:{fill:true,fillColor:'#22d3ee',fillOpacity:0.35,color:'#22d3ee',weight:0.5},
 ocean:{fill:true,fillColor:'#062a3a',fillOpacity:0.5,color:'#062a3a',weight:0},
 waterway:{color:'#22d3ee',weight:1.2},
 waterway_detail:{color:'#22d3ee',weight:1},
 landcover:{fill:true,fillColor:'#123014',fillOpacity:0.5,color:'#123014',weight:0},
 landuse:{fill:true,fillColor:'#0b1a10',fillOpacity:0.4,color:'#0b1a10',weight:0},
 urban_areas:{fill:true,fillColor:'#123014',fillOpacity:0.25,color:'#123014',weight:0},
 park:{fill:true,fillColor:'#1f5f3a',fillOpacity:0.4,color:'#1f5f3a',weight:0},
 building:{fill:true,fillColor:'#ff7a00',fillOpacity:0.25,color:'#ff7a00',weight:0.5},
 transportation:{color:'#00ff9c',weight:1.2},
 transportation_name:{color:'#7bd6a8',weight:0},
 transportation_name_mid:{color:'#7bd6a8',weight:0},
 transportation_name_detail:{color:'#7bd6a8',weight:0},
 boundary:{color:'#37503a',weight:0.8},
 place:{color:'#00ff9c',weight:0},
 aeroway:{color:'#ff7a00',weight:1},
 aerodrome_label:{color:'#ff7a00',weight:0},
 mountain_peak:{color:'#ff7a00',weight:0},
 poi:{color:'#ff7a00',weight:0},
 poi_detail:{color:'#ff7a00',weight:0},
 housenumber:{color:'#37503a',weight:0},
 water_name:{color:'#22d3ee',weight:0},
 water_name_detail:{color:'#22d3ee',weight:0},
 glacier:{fill:true,fillColor:'#bfe9ff',fillOpacity:0.4,color:'#bfe9ff',weight:0},
 ice_shelf:{fill:true,fillColor:'#bfe9ff',fillOpacity:0.4,color:'#bfe9ff',weight:0}
};
function vstyleGeneric(props,zoom){
 var w=Math.max(0.4,Math.min(2.5,(zoom||10)-8));
 return {color:'#00ff9c',weight:w,opacity:0.7,fillColor:'#123014',fillOpacity:0.15};
}
function vectorStyles(){
 var o={};
 for(var k in VSTYLE)o[k]=VSTYLE[k];
 try{
  return new Proxy(o,{get:function(t,k){
   if(typeof k==='string'){return (k in t)?t[k]:vstyleGeneric;}
   return t[k];}});
 }catch(e){return o;}
}
var baseCtl=null,baseSig='',baseLayers={};
function setBaseLayers(info){
 var off=(info.layers||[]).filter(function(l){return l.available;});
 var sig=JSON.stringify([info.default_layer,info.online_fallback,info.topomap,
   off.map(function(l){return [l.url,l.vector?1:0,l.maxzoom||19,l.minzoom||0];})]);
 if(sig===baseSig)return;
 baseSig=sig;
 baseLayers={};var pick=null;
 off.forEach(function(l){
  var ly;
  var nz={maxZoom:19,maxNativeZoom:l.maxzoom||19,minNativeZoom:l.minzoom||0,
          attribution:l.description||l.name};
  if(l.vector&&L.vectorGrid){
   ly=L.vectorGrid.protobuf(l.url,{vectorTileLayerStyles:vectorStyles(),
    interactive:false,maxZoom:nz.maxZoom,maxNativeZoom:nz.maxNativeZoom,
    minNativeZoom:nz.minNativeZoom,attribution:nz.attribution});
  }else{
   ly=L.tileLayer(l.url,nz);
  }
  baseLayers['OFF \\u00b7 '+l.name]=ly;
  if(!pick||(info.default_layer&&l.name===info.default_layer))pick=ly;
 });
 if(info.online_fallback){
  baseLayers['OSM (online)']=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
   {maxZoom:19,attribution:'\\u00a9 OpenStreetMap contributors'});
 }
 if(info.topomap){
  baseLayers['OpenTopoMap (online)']=L.tileLayer('https://tile.opentopomap.org/{z}/{x}/{y}.png',
   {maxZoom:17,attribution:'\\u00a9 OpenStreetMap contributors, SRTM | \\u00a9 OpenTopoMap (CC-BY-SA)'});
 }
 if(!pick){var kk=Object.keys(baseLayers);pick=kk.length?baseLayers[kk[0]]:null;}
 if(baseCtl){map.removeControl(baseCtl);}
 baseCtl=L.control.layers(baseLayers,{}, {position:'topright',collapsed:true}).addTo(map);
 if(pick){pick.addTo(map);}
}
var layers={},marks={},homeMark=null,home=null,first=true,F={};
var ONLY=(function(){try{return new URLSearchParams(location.search).get('only')||'';}
 catch(e){return '';}})();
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
  if(F[s]===undefined)F[s]=(ONLY ? (s===ONLY) : true);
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
  (meta.base==='offline'?'offline':'online')+' \\u00b7 '+
  (m.running?('auto '+Math.round(m.interval||0)+'s'):'auto off')+' \\u00b7 n='+data.length+
  (home?(' \\u00b7 '+home.locator):'');
}
function load(){
 Promise.all([fetch('/positions.json').then(function(r){return r.json();}),
              fetch('/meta.json').then(function(r){return r.json();})])
  .then(function(res){var data=res[0]||[],meta=res[1]||{};
   setBaseLayers(meta);home=meta.home||null;panel(data,meta);render(data);})
  .catch(function(){});
}
load();setInterval(load,4000);
</script></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    cfg: dict = {}

    def log_message(self, *a):  # silenzia i log HTTP
        pass

    def _send(self, body: bytes, ctype: str, status: int = 200, cache: str = "no-store",
              headers: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _static(self, name: str) -> None:
        """Serve Leaflet in locale (`packetradio/static`): niente CDN, funziona offline."""
        if name not in _STATIC_OK:
            return self._send(b"not found", "text/plain", 404)
        data = _STATIC_CACHE.get(name)
        if data is None:
            try:
                data = (STATIC_DIR / name).read_bytes()
            except OSError:
                return self._send(f"/* manca {name} */".encode(), _STATIC_OK[name], 404)
            _STATIC_CACHE[name] = data
        return self._send(data, _STATIC_OK[name], 200, cache="max-age=86400")

    def _tile(self, path: str) -> None:
        """Serve un tile offline da `/tiles/<layer>/<z>/<x>/<y>.png`."""
        m = _TILE_RE.match(path)
        if not m:
            return self._send(b"bad tile request", "text/plain", 400)
        layer = unquote(m.group(1))
        z, x, y = int(m.group(2)), int(m.group(3)), int(m.group(4))
        try:
            got = tiles.get_tile(self.cfg, layer, z, x, y)
        except Exception:  # noqa: BLE001
            got = None
        if not got:
            return self._send(b"", "image/png", 404, cache="max-age=60")
        body, ctype = got
        headers = {}
        if body[:2] == b"\x1f\x8b":      # tile vettoriale gzip (tilemaker): il browser lo decomprime
            headers["Content-Encoding"] = "gzip"
        return self._send(body, ctype, 200, cache="max-age=86400", headers=headers)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/positions.json"):
            return self._send(json.dumps(positions_payload(self.cfg)).encode(),
                              "application/json")
        if path.startswith("/meta.json"):
            return self._send(json.dumps(meta_payload(self.cfg)).encode(),
                              "application/json")
        if path.lstrip("/") in _STATIC_OK:
            return self._static(path.lstrip("/"))
        if path.startswith("/tiles/"):
            return self._tile(path)
        return self._send(HTML.encode(), "text/html; charset=utf-8")


_ADSB_JSON_SOURCES = (("ADS-B", "/run/readsb/aircraft.json"),)


_ADSB_LAST: dict[str, dict] = {}


def _load_aircraft_json(path: str) -> dict | None:
    """Legge aircraft.json con piccoli retry; in caso di errore transitorio usa l'ultimo valido."""
    import time as _t
    for attempt in range(3):
        try:
            j = json.loads(Path(path).read_text(encoding="utf-8"))
            if isinstance(j, dict) and isinstance(j.get("aircraft"), list):
                _ADSB_LAST[path] = j
                return j
        except Exception:  # noqa: BLE001
            pass
        if attempt < 2:
            _t.sleep(0.05)
    return _ADSB_LAST.get(path)


def _adsb_positions(sources=None) -> list[dict]:
    """Aerei ADS-B dal JSON del readsb locale (`/run/readsb/aircraft.json`).

    Il readsb locale, con `--net-connector`, riceve anche il feed remoto: tutti gli aerei
    (dongle locale + feed online) stanno in un unico `aircraft.json`.
    """
    import time as _t
    out: list[dict] = []
    now = _t.time()
    for src, path in (sources or _ADSB_JSON_SOURCES):
        j = _load_aircraft_json(path)
        if not j:
            continue
        for a in (j.get("aircraft") or []):
            lat, lon = a.get("lat"), a.get("lon")
            if lat is None or lon is None:
                continue
            hexid = str(a.get("hex") or "").strip()
            flight = str(a.get("flight") or "").strip()
            call = flight or hexid or "?"
            alt = a.get("alt_baro")
            if alt is None:
                alt = a.get("alt_geom")
            parts = []
            if alt == "ground":
                parts.append("a terra")
            elif alt is not None:
                parts.append(f"{alt}ft")
            gs, trk = a.get("gs"), a.get("track")
            if gs is not None:
                parts.append(f"{round(float(gs))}kt")
            if trk is not None:
                parts.append(f"{round(float(trk))}°")
            if hexid:
                parts.append(hexid)
            try:
                ts = now - float(a.get("seen") or 0)
            except (TypeError, ValueError):
                ts = now
            out.append({"call": call, "lat": lat, "lon": lon,
                        "comment": " ".join(parts)[:120], "source": src, "ts": ts})
    return out


_SNAP_CACHE = {"t": 0.0, "v": []}     # ultimo snapshot non vuoto (evita flicker su letture vuote)


def _raw_positions(cfg: dict) -> list[dict]:
    """Posizioni da tutte le sorgenti: APRS (`positions` + `aprs_ingest`) + aerei ADS-B."""
    import time as _t
    data: list[dict] = []
    snap = None
    try:
        snap = positions.snapshot(cfg) or []
    except Exception:  # noqa: BLE001
        snap = []
    if snap:
        _SNAP_CACHE["t"] = _t.time()
        _SNAP_CACHE["v"] = list(snap)
    elif (not snap) and _SNAP_CACHE["v"] and (_t.time() - _SNAP_CACHE["t"] < 20.0):
        snap = _SNAP_CACHE["v"]      # lettura vuota transitoria: mantieni l'ultimo valido
    for p in (snap or []):
        data.append(dict(p, source=p.get("source") or "APRS"))
    try:
        from . import aprs_ingest
        for s in aprs_ingest.STATIONS.values():
            data.append({"call": s.get("call"), "lat": s.get("lat"), "lon": s.get("lon"),
                         "comment": s.get("comment"), "source": s.get("source", "APRS"),
                         "ts": s.get("ts")})
    except Exception:  # noqa: BLE001
        pass
    data.extend(_adsb_positions())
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
    """Info per la UI mappa: locator/auto-collect + **layer offline** e opzioni base."""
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
    try:
        linfo = tiles.layers_info(cfg)
    except Exception:  # noqa: BLE001
        linfo = []
    offline = any(l.get("available") for l in linfo)
    return {"home": h, "auto": auto, "map_port": cfg.get("map_port", 8088),
            "layers": linfo, "default_layer": cfg.get("map_default_layer") or "",
            "online_fallback": bool(cfg.get("map_online_fallback", True)),
            "topomap": bool(cfg.get("map_topomap")),
            "base": "offline" if offline else "online",
            "maps_dir": str(tiles.maps_dir(cfg))}


def serve(cfg: dict, port: int = 8088):
    _Handler.cfg = cfg
    return ThreadingHTTPServer(("127.0.0.1", int(port)), _Handler)


def open_map(cfg: dict, port: int | None = None, open_browser: bool = True,
             auto: bool = True, only: str | None = None) -> dict:
    """Avvia il mapserver (in background), l'auto-collect stazioni e apre il browser.

    ``only`` = nome di una sorgente (es. ``ADS-B online``): la mappa apre con il filtro
    attivo solo su quella sorgente (le altre spunte sono disattivate).
    """
    import threading
    import webbrowser
    port = int(port or cfg.get("map_port") or 8088)
    url = f"http://127.0.0.1:{port}/" + (f"?only={quote(only)}" if only else "")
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
