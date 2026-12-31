"""Local build targets. No model-selected filenames or host execution of project code."""
from html import escape
from html.parser import HTMLParser
import ast, base64, hashlib, json, os, re, shutil, subprocess
from pathlib import Path

TARGETS=["Website","Web app","Python CLI","Python function"]
PAGES=("index.html","explore.html","about.html")
WEBFILES=(*PAGES,"styles.css","app.js")
FIXED={"main.py","test_main.py","cli.py","test_bundle.py","server.py","bridge.py","index.html","styles.css","app.js"}

def fingerprint(files):
    return hashlib.sha256(json.dumps(files,sort_keys=True,ensure_ascii=True).encode()).hexdigest()

BRIDGE='''"""Public operations for the local demo."""
import inspect
import json
import main

NAMES = __NAMES__
def describe():
    return {name:[{"name":p.name, "required":p.default is inspect.Parameter.empty,
                   "type":getattr(p.annotation,"__name__","") if p.annotation is not inspect.Parameter.empty else ""}
                  for p in inspect.signature(getattr(main,name)).parameters.values()]
            for name in NAMES}

def invoke(name,params):
    if name not in NAMES or not isinstance(params,dict):
        raise ValueError("Choose a listed operation and provide a JSON object.")
    fn=getattr(main,name)
    inspect.signature(fn).bind(**params)
    value=fn(**params)
    return json.loads(json.dumps(value,allow_nan=False))
'''
CLI='''import argparse,json
from bridge import describe,invoke

def run():
    parser=argparse.ArgumentParser(description="Local Python tools")
    parser.add_argument("operation",nargs="?")
    parser.add_argument("params",nargs="?",help="Named arguments as a JSON object")
    args=parser.parse_args()
    if not args.operation:
        print(json.dumps(describe(),indent=2))
        return
    try:
        raw=args.params if args.params is not None else input("Arguments (JSON object): ")
        print(json.dumps(invoke(args.operation,json.loads(raw)),indent=2))
    except Exception as e:
        parser.error(str(e))

if __name__=="__main__": run()
'''
SERVER='''"""Local demo only. Serves three fixed assets and a JSON interface."""
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from bridge import describe,invoke
ROOT=Path(__file__).resolve().parent
ASSETS={"/":("index.html","text/html"),"/styles.css":("styles.css","text/css"),"/app.js":("app.js","text/javascript")}

class Local(BaseHTTPRequestHandler):
    def reply(self,status,body,mime="application/json"):
        data=body if isinstance(body,bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Content-Security-Policy","default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        host="127.0.0.1:"+str(self.server.server_port)
        return self.headers.get("Host")==host and self.headers.get("Origin","http://"+host)=="http://"+host

    def do_GET(self):
        if not self.local(): return self.reply(403,{})
        if self.path=="/api": return self.reply(200,describe())
        if self.path not in ASSETS: return self.reply(404,{})
        name,mime=ASSETS[self.path]
        self.reply(200,(ROOT/name).read_bytes(),mime)

    def do_POST(self):
        if not self.local(): return self.reply(403,{})
        if self.path!="/api": return self.reply(404,{})
        if self.headers.get_content_type()!="application/json": return self.reply(415,{})
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0<size<=32768: return self.reply(413,{})
            data=json.loads(self.rfile.read(size))
            self.reply(200,{"result":invoke(data["operation"],data["args"])})
        except Exception as exc:
            self.reply(400,{"error":str(exc)[:240]})

if __name__=="__main__":
    with HTTPServer(("127.0.0.1",8765),Local) as app:
        print("Open http://127.0.0.1:8765")
        app.serve_forever()
'''
SMOKE='''import unittest,json
import bridge,cli
class BundleTests(unittest.TestCase):
    def test_public_interface(self):
        self.assertTrue(bridge.NAMES)
        self.assertEqual(list(bridge.describe()),list(bridge.NAMES))
        self.assertTrue(callable(cli.run))
        for name in bridge.NAMES:
            self.assertTrue(callable(getattr(bridge.main,name)))
        with self.assertRaises(ValueError): bridge.invoke("__not_exposed__",{})
'''
HTTP_TEST='''    def test_local_routes(self):
        import server,threading,http.client
        with server.HTTPServer(("127.0.0.1",0),server.Local) as httpd:
            worker=threading.Thread(target=httpd.serve_forever,daemon=True)
            worker.start()
            try:
                for route,status in [("/",200),("/styles.css",200),("/app.js",200),("/api",200),("/main.py",404)]:
                    c=http.client.HTTPConnection("127.0.0.1",httpd.server_port,timeout=3)
                    c.request("GET",route)
                    response=c.getresponse()
                    body=response.read()
                    self.assertEqual(response.status,status)
                    if route=="/api": self.assertEqual(json.loads(body),bridge.describe())
                    c.close()
                c=http.client.HTTPConnection("127.0.0.1",httpd.server_port,timeout=3)
                c.request("POST","/api",json.dumps({"operation":"__not_exposed__","args":{}}),{"Content-Type":"application/json"})
                self.assertEqual(c.getresponse().status,400)
                c.close()
            finally:
                httpd.shutdown()
                worker.join(2)
'''
APP_HTML="""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title><link rel="stylesheet" href="styles.css"><script defer src="app.js"></script></head>
<body><main><header><span class="mark">✳</span> LOCAL TOOLS</header><h1>__TITLE__</h1>
<p>__TASK__</p><section class="split"><form id="form"><label>Operation<select id="operation">__OPTIONS__</select></label>
<div id="fields">__FIELDS__</div><small>Use JSON for lists or objects. Put text in quotes to keep digits as text.</small>
<button type="submit">Run operation →</button></form><aside><strong>Result</strong>
<pre id="out" aria-live="polite">Enter values and run the operation.</pre></aside></section></main></body></html>"""
APP_JS="""'use strict';
const select=document.getElementById('operation'), fields=document.getElementById('fields'), out=document.getElementById('out');
let schema={};
function render(){
  fields.replaceChildren();
  for (const p of schema[select.value]||[]){
    const label=document.createElement('label'),input=document.createElement('input');
    label.textContent=p.name.replaceAll('_',' ')+(p.required?'':' (optional)');
    input.name=p.name; input.required=p.required; input.placeholder=p.type||'Value'; input.autocomplete='off';
    label.append(input);fields.append(label);
  }
}
select.onchange=render;
document.getElementById('form').onsubmit=async e=>{
  e.preventDefault();const args=Object.create(null);
  for(const input of fields.querySelectorAll('input')){
    if(!input.value&&!input.required) continue;
    const v=input.value;
    const type=schema[select.value].find(p=>p.name===input.name).type;
    try {args[input.name]=type==='str'&&!v.startsWith('"')?v:JSON.parse(v)} catch {args[input.name]=v}
  }
  try {
    const r=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation:select.value,args})});
    const data=await r.json();out.textContent=r.ok?JSON.stringify(data.result,null,2):data.error||'Invalid request';
  } catch {out.textContent='Start the Python server and try again.'}
};
fetch('/api').then(r=>r.json()).then(data=>{schema=data;render()}).catch(()=>{out.textContent='Open the address printed by server.py.'});
"""
APP_CSS="""*{box-sizing:border-box}body{background:radial-gradient(circle at right top,#28355a,transparent 54%),#101426;color:#edf5ff;min-height:100vh;margin:0;font:16px/1.55 system-ui}main{max-width:980px;margin:auto;padding:6vw 5%}header,strong{color:#82f8d4;font:bold 13px monospace;letter-spacing:.14em}.mark{font-size:22px}h1{font-size:clamp(32px,5vw,56px);line-height:1.05;letter-spacing:-.05em;margin:28px 0 12px;overflow-wrap:anywhere}p,small{color:#bbc8e0;max-width:65ch}form,aside{padding:26px;border:1px solid #34415e;border-radius:22px;background:#1b223b}aside{background:#12182c}.split{display:grid;grid-template-columns:1.15fr 1fr;gap:18px;margin-top:30px}label{display:block;text-transform:capitalize;font-weight:600}select,input,button{width:100%;padding:14px;border:1px solid #3d5171;border-radius:12px;background:#10172c;color:white;margin:6px 0 16px;font:inherit}button{background:#82f8d4;color:#10252a;font-weight:bold;cursor:pointer;margin:20px 0 0}button:hover{background:#bbffea}pre{white-space:pre-wrap;overflow-wrap:anywhere;color:#e4ebff;font-size:16px}form,aside{min-width:0}@media(max-width:650px){.split{grid-template-columns:1fr}}"""
def functions(code):
    tree=ast.parse(code)
    funcs={x.name:x for x in tree.body if isinstance(x,ast.FunctionDef) and not x.name.startswith('_')
           and x.name!="main" and not (x.args.posonlyargs or x.args.vararg or x.args.kwarg or x.decorator_list)}
    if not funcs: raise ValueError("Provide a public function with named parameters.")
    return funcs

def python_files(kind,task,app,tests):
    files={"main.py":app,"test_main.py":tests}
    if kind=="Python function": return files
    funcs=functions(app)
    web=kind=="Web app"
    files.update({"bridge.py":BRIDGE.replace("__NAMES__",repr(list(funcs))),"cli.py":CLI,
                  "test_bundle.py":SMOKE+(HTTP_TEST if web else "")})
    if web:
        first=next(iter(funcs))
        options="".join(f'<option value="{k}">{k.replace("_"," ").title()}</option>' for k in funcs)
        fields="".join(f'<label>{x.arg.replace("_"," ")}<input placeholder="Value"></label>' for x in funcs[first].args.args)
        page=APP_HTML.replace("__OPTIONS__",options).replace("__FIELDS__",fields).replace("__TITLE__",first.replace("_"," ").title()).replace("__TASK__",escape(task[:350]))
        files.update({"server.py":SERVER,"index.html":page,"styles.css":APP_CSS,"app.js":APP_JS})
    return files

# The fast website target uses structured copy plus a reviewed, offline UI.
SITE_CSS="""*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
:root{--bg:#f7f7f1;--ink:#172723;--accent:#d8f55c;--deep:#144e43;--muted:#50645f;--card:white}
body[data-skin=night]{--bg:#0d1121;--ink:#f0f5ff;--accent:#80f8da;--deep:#282b65;--muted:#a6b2d4;--card:#171d36}
body[data-skin=sunset]{--bg:#fff5e8;--ink:#441c31;--accent:#ffbd66;--deep:#7e3046;--muted:#785963;--card:#fffdfa}
a{color:inherit;text-decoration:none}
header,main,footer{width:min(1120px,92%);margin:auto}
header,nav,.brand,footer,.row{display:flex;align-items:center;gap:20px}
header,footer,.row{justify-content:space-between}
header{padding:24px 0;flex-wrap:wrap}.brand{font-size:22px;font-weight:850;letter-spacing:-.055em;gap:9px;overflow-wrap:anywhere}
.brand:before{content:"";width:23px;height:23px;background:var(--deep);border:6px solid var(--accent);border-radius:50% 50% 5% 50%;transform:rotate(20deg)}
nav{font-size:14px;font-weight:650}nav a{padding:6px 0}nav a[aria-current],nav a:hover{border-bottom:2px solid currentColor}
.hero{display:grid;grid-template-columns:1.25fr 1fr;align-items:center;position:relative;isolation:isolate;overflow:hidden;background:var(--deep);color:#fff;border-radius:28px;padding:clamp(26px,5vw,70px);min-height:400px}
h1,h2,h3{line-height:1.06;letter-spacing:-.05em;margin:.3em 0;overflow-wrap:anywhere}
h1{font-size:clamp(40px,6vw,78px);max-width:16ch}h2{font-size:clamp(30px,4vw,48px)}h3{font-size:25px}
.hero p{max-width:49ch;color:#eef5ff}.tag{font:700 12px monospace;letter-spacing:.11em;text-transform:uppercase}
.hero .tag{color:var(--accent)}.cta,button{font:inherit;font-weight:680;padding:13px 20px;border:0;border-radius:100px;display:inline-block;cursor:pointer;color:#161e25;background:var(--accent)}
.cta{margin-top:12px}.cta:hover,button:hover{transform:translateY(-2px)}
.art{position:relative;aspect-ratio:1;display:grid;place-items:center;transform:rotate(-24deg);pointer-events:none}
.art i{position:absolute;width:99%;height:53%;border:1.5px solid var(--accent);border-radius:100%;transform:rotate(var(--r));opacity:.78}
.art:after{content:"";width:37%;height:37%;border-radius:50%;background:radial-gradient(circle at 28% 24%,white,var(--accent) 32%,var(--deep) 92%);box-shadow:0 0 64px #ffffff25}
.row{flex-wrap:wrap;margin:40px 0 16px}input{padding:13px 16px;border:1px solid #80889080;background:var(--card);border-radius:15px;color:inherit;font:inherit;max-width:100%}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(265px,100%),1fr));gap:16px}
article{padding:25px;border:1px solid #939aa535;border-radius:21px;background:var(--card);display:flex;flex-direction:column;align-items:start}
article[hidden],p[hidden]{display:none}
article .tag{color:var(--muted);margin-bottom:22px}article p,section.copy p,footer{color:var(--muted)}
article button{margin-top:auto;font-size:14px}
.copy{max-width:780px;margin:8vh auto;padding:5%;background:var(--card);border-radius:24px}.copy p{font-size:19px}
footer{margin:55px auto 0;padding:26px 0;border-top:1px solid #82869242;font-size:14px}
@media(max-width:720px){header{gap:10px}.brand{width:100%}.hero{grid-template-columns:1fr;min-height:0}.art{position:absolute;right:-70px;top:-40px;width:300px;opacity:.15;z-index:-1}.row{gap:8px}nav{gap:19px}.grid{grid-template-columns:1fr}}
"""
SITE_JS="""'use strict';
const search=document.getElementById('search');
if(search) search.addEventListener('input',()=>{
  const query=search.value.toLowerCase().trim();
  let shown=0;
  for(const item of document.querySelectorAll('article')){
    item.hidden=!item.textContent.toLowerCase().includes(query);
    if(!item.hidden) shown++;
  }
  document.getElementById('empty').hidden=shown!==0;
});
for(const btn of document.querySelectorAll('button[data-detail]')){
  btn.addEventListener('click',()=>{
    const detail=document.getElementById(btn.dataset.detail);
    detail.hidden=!detail.hidden;
    btn.setAttribute('aria-expanded',String(!detail.hidden));
    btn.textContent=detail.hidden?'Read more +':'Show less −';
  });
}
"""
def schema():
    def obj(**props): return dict(type="object",properties=props,required=list(props),additionalProperties=False)
    s={"type":"string"}
    return obj(brand=s,tagline=s,headline=s,intro=s,collection=s,about=s,
        skin={"type":"string","enum":["night","garden","sunset"]},
        cards=dict(type="array",minItems=3,maxItems=6,items=obj(title=s,summary=s,detail=s)))

def document(title,body,skin="night"):
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>'+escape(title)+'</title><link rel="stylesheet" href="styles.css">'
            '<script defer src="app.js"></script></head>\n<body data-skin="'+escape(skin)+'">\n'+body+'\n</body></html>')

def render(data):
    def value(d,k):
        if not isinstance(d,dict) or not isinstance(d.get(k),str) or not d[k].strip():
            raise ValueError("Missing website field "+k)
        return escape(d[k].strip()[:650])
    brand,tag,headline,intro,collection,about,skin=[value(data,k) for k in ("brand","tagline","headline","intro","collection","about","skin")]
    if not 3<=len(data["cards"])<=6: raise ValueError("Need at least three content cards.")
    articles=[]
    for i,card in enumerate(data["cards"],1):
        title,desc,detail=[value(card,k) for k in ("title","summary","detail")]
        articles.append(f'<article><span class="tag">{i:02d} / {collection}</span><h3>{title}</h3><p>{desc}</p>'
                        f'<p id="info{i}" hidden>{detail}</p><button data-detail="info{i}" aria-controls="info{i}" aria-expanded="false">Read more +</button></article>')
    art='<div class="art" aria-hidden="true">'+''.join(f'<i style="--r:{i*9}deg"></i>' for i in range(20))+'</div>'
    hero=f'<section class="hero"><div><span class="tag">{tag}</span><h1>{headline}</h1><p>{intro}</p><a class="cta" href="explore.html">Explore →</a></div>{art}</section>'
    files={"app.js":SITE_JS,"styles.css":SITE_CSS}
    for p,label in zip(PAGES,["Home","Explore","About"]):
        nav="".join('<a href="'+target+'"'+(' aria-current="page"' if p==target else '')+'>'+name+'</a>' for target,name in zip(PAGES,["Home","Explore","About"]))
        top=f'<header><a class="brand" href="index.html">{brand}</a><nav>{nav}</nav></header>'
        heading="h2" if p==PAGES[0] else "h1"
        body=(hero if p==PAGES[0] else "")+f'<div class="row"><{heading}>{collection}</{heading}><input id="search" type="search" aria-label="Search" placeholder="Search…"></div><div class="grid">'+''.join(articles[:3] if p==PAGES[0] else articles)+'</div><p id="empty" role="status" hidden>No matches. Try a different word.</p>'
        if p==PAGES[2]: body=f'<section class="copy"><span class="tag">About</span><h1>{brand}</h1><p>{about}</p><a class="cta" href="explore.html">Explore →</a></section>'
        files[p]=document(data["brand"]+" · "+label,top+"<main>"+body+"</main>"+f'<footer><span>{brand}</span><a href="about.html">About →</a></footer>',skin)
    return files

def unfence(txt):
    match=re.search(r"\x60{3}[^\n]*\n(.*?)\x60{3}",txt,re.S)
    return (match.group(1) if match else txt).strip()

class Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()
        self.links=[]
        self.errors=[]
        self.tags=set()
        self.assets=set()
    def handle_starttag(self,tag,pairs):
        attrs=dict(pairs)
        self.tags.add(tag)
        if "id" in attrs:
            ident=attrs["id"]
            if not ident or ident in self.ids: self.errors.append("Missing or duplicate ID "+str(ident))
            self.ids.add(ident)
        if tag in ("base","object","embed","iframe") or tag=="meta" and "http-equiv" in attrs:
            self.errors.append("Unsupported tag "+tag)
        if tag=="script" and attrs.get("src")!="app.js": self.errors.append("Use only app.js for scripts.")
        if any(a.startswith("on") for a in attrs): self.errors.append("Use addEventListener in app.js.")
        if tag=="a" and "href" in attrs: self.links.append(attrs.get("href") or "")
        if "action" in attrs and attrs["action"]: self.errors.append("Use local form handling.")
        for k in ["src","poster","srcset"]+(["href"] if tag!="a" else []):
            if k in attrs:
                value=attrs[k]
                if (tag=="link" and k=="href" and value=="styles.css"
                        and "stylesheet" in (attrs.get("rel") or "").lower().split()):
                    self.assets.add(value)
                elif tag=="script" and k=="src" and value=="app.js":
                    self.assets.add(value)
                else:
                    self.errors.append("Unexpected asset reference "+str(value)[:90])

def web_checks(files):
    errors=[]
    if not set(files)<=set(WEBFILES) or not {"index.html","styles.css","app.js"}<=set(files):
        return ["Unexpected or missing website files."]
    pages={}
    for name,html in files.items():
        if not name.endswith(".html"): continue
        p=Scan()
        try: p.feed(html);p.close()
        except Exception: errors.append("Malformed HTML "+name)
        pages[name]=p
        for tag in ("title","body","h1"):
            if tag not in p.tags: p.errors.append("Missing "+tag)
        if "styles.css" not in p.assets: p.errors.append('Missing stylesheet link to styles.css.')
        if "app.js" not in p.assets: p.errors.append('Missing script tag for app.js.')
        errors.extend(name+": "+msg for msg in p.errors)
    for name,p in pages.items():
        for href in p.links:
            leaf,sep,frag=href.partition("#")
            dst=pages.get(leaf.removeprefix("./") or name)
            if not href or not dst or sep and frag not in dst.ids:
                errors.append("Broken local link in "+name+": "+href[:100])
    css,js=files["styles.css"],files["app.js"]
    if not css.strip() or css.count("{")!=css.count("}") or re.search(r'@import|url\s*\(',css,re.I):
        errors.append("Use balanced CSS without external assets or imports.")
    if not js.strip(): errors.append("Empty app.js")
    ids=set().union(*(p.ids for p in pages.values()))
    for key in re.findall(r"""(?:getElementById\(\s*['"]|querySelector\(\s*['"]#)([\w:-]+)['"]""",js):
        if key not in ids: errors.append("JavaScript references missing #"+key)
    if re.search(r'\b(fetch|eval|import|open|WebSocket|XMLHttpRequest|sendBeacon)\s*\(|(?:window\.)?location\s*[.=]|https?://',js):
        errors.append("Keep scripts local. Remove navigation, requests or dynamic code loading.")
    node=shutil.which("node")
    if node:
        try:
            env={k:v for k,v in os.environ.items() if k.upper() in {"SYSTEMROOT","WINDIR","PATH","TEMP","TMP"}}
            result=subprocess.run([node,"--check","-"],input=js.encode(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=8,env=env)
            if result.returncode: errors.append("JS syntax: "+result.stdout.decode(errors="replace")[:350])
        except (OSError,subprocess.TimeoutExpired): errors.append("Node syntax check unavailable.")
    else: errors.append("Node.js not found for JS syntax checking.")
    return list(dict.fromkeys(errors))[:12]

# Always reconstruct just a small visual subset, even when the underlying HTML
# was edited. Render it inside a second, opaque-origin, scriptless frame.
class Visual(HTMLParser):
    allowed=set("header footer nav main section article aside div span h1 h2 h3 h4 h5 h6 p hr br button input label select option textarea form strong em b i small a table thead tbody td th tr ul ol li pre code details summary figure figcaption time progress blockquote".split())
    def __init__(self):
        super().__init__()
        self.out=[]
    def handle_starttag(self,tag,attrs):
        if tag not in self.allowed: return
        opts=[]
        for k,v in attrs:
            if k in ("class","id","placeholder","data-skin","aria-current","hidden","value","role","type","aria-label"):
                if k=="type" and v not in ("search","button","number","checkbox","text","range"): continue
                opts.append(k+'="'+escape(v or "")+'"')
            if k=="style" and re.fullmatch(r"--r:\d+deg",v or ""): opts.append('style="'+v+'"')
        if tag in ("button","input","select","textarea"): opts.append("disabled")
        self.out.append("<"+tag+" "+" ".join(opts)+">")
    def handle_endtag(self,tag):
        if tag in self.allowed: self.out.append("</"+tag+">")
    def handle_data(self,data):
        self.out.append(escape(data))

def preview(files,page):
    if page not in PAGES or page not in files: raise ValueError("Unknown page")
    body=re.search(r"<body([^>]*)>(.*?)</body\s*>",files[page],re.S|re.I)
    if not body: return "<p>Check the body element.</p>"
    skin=re.search(r'data-skin="(night|garden|sunset)"',body[1])
    parser=Visual()
    parser.feed(body[2])
    css=files["styles.css"].replace("<",r"\3c ")
    content=('<!doctype html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
             'content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
             '<style>'+css+'</style><body data-skin="'+(skin[1] if skin else "")+'">'+"".join(parser.out)+'</body>')
    payload=base64.b64encode(content.encode()).decode()
    return ('<!doctype html><style>body{margin:0}iframe{border:0;width:100%;height:650px}</style>'
            '<iframe title="Static layout" sandbox="" referrerpolicy="no-referrer" src="data:text/html;base64,'+payload+'"></iframe>')
