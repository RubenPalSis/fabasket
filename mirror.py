#!/usr/bin/env python3
"""Public static snapshot of FAB. Run only with permission: no admin, credentials or private APIs."""
import argparse, concurrent.futures, hashlib, html, json, os, re, time
from pathlib import Path
from urllib.parse import urljoin,urlsplit,urlunsplit,unquote,quote
import subprocess, tempfile
from lxml import etree,html as lh

ORIGIN='https://fabasket.com/'
HOST='fabasket.com'
p=argparse.ArgumentParser()
p.add_argument('--out',default='snapshot')
p.add_argument('--all',action='store_true',help='Include all public posts listed in the sitemap')
p.add_argument('--max-assets',type=int,default=2000)
p.add_argument('--workers',type=int,default=8)
p.add_argument('--pdf',action='store_true',help='Download public PDF documents as well')
args=p.parse_args()
out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
fail={}
def clean(u,base=ORIGIN):
    s=urlsplit(urljoin(base,u.strip()))
    if s.scheme not in ('http','https') or s.hostname not in (HOST,'www.'+HOST):return None
    if '..' in unquote(s.path).split('/'):return None
    return urlunsplit(('https',HOST,s.path or '/',s.query,''))
def path(u,page=False):
    s=urlsplit(u); raw=unquote(s.path).strip('/')
    if page:return (raw.rstrip('/')+'/' if raw else '')+'index.html'
    return raw + (('?'+hashlib.sha1(s.query.encode()).hexdigest()[:8]) if False else '')
def fetch(u):
    try:
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'data'
            r=subprocess.run(['curl','-fsSL','--max-time','35','--max-filesize','26214400','--user-agent','FAB-authorized-static-mirror/1.0','-o',str(target),'-w','%{content_type}\n%{url_effective}',u],capture_output=True,timeout=40)
            if r.returncode:raise ValueError(r.stderr.decode('utf-8','replace').strip()[:250])
            typ,final=r.stdout.decode().split('\n',1)
            if urlsplit(final).hostname not in (HOST,'www.'+HOST):raise ValueError('external redirect')
            return target.read_bytes(),typ
    except Exception as e:
        fail[u]=str(e);return None
def sitemap(name):
    u=ORIGIN+name+'-sitemap.xml'
    f=fetch(u)
    if not f:return []
    root=etree.fromstring(f[0])
    return [clean(x) for x in root.xpath('//*[local-name()="url"]/*[local-name()="loc"]/text()') if clean(x)]
def excluded_page(u):
    s=urlsplit(u); return bool(s.query or any(x in s.path for x in ['/wp-admin','/wp-login','/wp-json','/feed/','/carrito/','/finalizar-comprar/','/mi-cuenta/']))
def eligible_asset(u):
    if not u:return False
    s=urlsplit(u); suffix=Path(s.path).suffix.lower()
    if suffix=='.pdf':return args.pdf and not re.search(r'datos[-_ ]?equipos|datos[-_ ]?supercopa',unquote(s.path),re.I)
    return suffix in {'.css','.js','.jpg','.jpeg','.png','.gif','.webp','.avif','.svg','.ico','.woff','.woff2','.ttf','.eot'}
def crawl(work, label):
    result={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        future={pool.submit(fetch,u):u for u in work}
        for i,f in enumerate(concurrent.futures.as_completed(future),1):
            u=future[f];r=f.result()
            if r:result[u]=r
            if i%20==0 or i==len(work):print(label,i,'/',len(work),'success',len(result),flush=True)
    return result
root=fetch(ORIGIN)
if not root:raise SystemExit('Homepage not available, aborting')
rootdoc=lh.fromstring(root[0],parser=lh.HTMLParser(encoding='utf-8'))
links=[]
for a in rootdoc.xpath('//a[@href]'):
    u=clean(a.get('href'))
    if u and not excluded_page(u) and not Path(urlsplit(u).path).suffix:
        if not u.endswith('/'):u+='/'
        links.append(u)
pages=list(dict.fromkeys([ORIGIN]+links+sitemap('page')+sitemap('category')+(sitemap('post') if args.all else [])))
pages=[u for u in pages if not excluded_page(u)]
print('Pages planned:',len(pages),flush=True)
rawpages=crawl([u for u in pages if u!=ORIGIN],'HTML');rawpages[ORIGIN]=root
rawpages={u:v for u,v in rawpages.items() if 'html' in v[1].lower()}
if len(rawpages)<5:raise SystemExit('Too few pages; abort')
def assetrefs(doc,base):
    refs=[]
    for node in doc.iter():
        for attr in ('src','href','data-src','data-lazy-src','data-original','data-img-url','data-img','poster','data-url'):
            val=node.get(attr)
            if val:
                u=clean(val,base)
                if eligible_asset(u):refs.append(u)
        for attr in ('srcset','data-srcset','data-lazy-srcset','data-img-srcset'):
            for bit in (node.get(attr) or '').split(','):
                if bit.strip():
                    u=clean(bit.strip().split()[0],base)
                    if eligible_asset(u):refs.append(u)
        for val in (node.get('style') or '', node.text or '' if node.tag=='style' else ''):
            for m in re.finditer(r'url\(\s*[\'"]?([^\'")]+)',val):
                u=clean(m.group(1),base)
                if eligible_asset(u):refs.append(u)
    return refs
docs={u:lh.fromstring(raw[0],base_url=u,parser=lh.HTMLParser(encoding='utf-8')) for u,raw in rawpages.items()}
assets=list(dict.fromkeys(a for u,d in docs.items() for a in assetrefs(d,u)))
# prioritize scripts, stylesheet and font-related assets; deduplicate cache-busted aliases by path.
assets=sorted(assets,key=lambda x: (0 if Path(urlsplit(x).path).suffix in ('.css','.js') else 1))
assets=list({path(x):x for x in reversed(assets)}.values())[::-1][:args.max_assets]
print('Assets planned:',len(assets),flush=True)
rawassets=crawl(assets,'Assets')
# Follow CSS resource dependencies (e.g. original theme icons and fonts)
for round in range(2):
    deps=[]
    for u,(b,typ) in rawassets.items():
        if not urlsplit(u).path.lower().endswith('.css'):continue
        txt=b.decode('utf-8','replace')
        for m in re.finditer(r'url\(\s*[\'"]?([^\'")]+)',txt):
            v=clean(m.group(1),u)
            if eligible_asset(v) and path(v) not in {path(x) for x in rawassets}:deps.append(v)
    deps=list(dict.fromkeys(deps))[:max(0,args.max_assets-len(rawassets))]
    if not deps:break
    rawassets.update(crawl(deps,'CSS dependencies'))
assetmap={path(u):path(u) for u in rawassets}
pagemap={urlsplit(u).path.rstrip('/') or '/':path(u,True) for u in docs}
def relative(target,here):
    return quote(os.path.relpath(target,os.path.dirname(here) or '.'),safe='/._-~')
def rewrite(v,base,here,nav=False):
    if not v or v.startswith(('#','data:','mailto:','tel:','javascript:')):return v
    u=clean(v,base)
    if not u:return v
    s=urlsplit(urljoin(base,v));frag='#'+s.fragment if s.fragment else ''
    target=assetmap.get(path(u))
    if target:return relative(target,here)+frag
    if nav and not s.query:
        target=pagemap.get(s.path.rstrip('/') or '/')
        if target:return relative(target,here)+frag
    # Leave all uncaptured source links on the original HTTPS website.
    return u+frag
def rewrite_css(txt,base,here):
    return re.sub(r'url\(\s*([\'"]?)([^\'")]+)\1\s*\)',lambda m:'url("'+rewrite(m.group(2).strip(),base,here)+'")',txt)
def write(dest,b):
    f=out/dest;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
for u,(b,typ) in rawassets.items():
    dest=path(u)
    if dest.lower().endswith('.css'):b=rewrite_css(b.decode('utf-8','replace'),u,dest).encode()
    write(dest,b)
for u,doc in docs.items():
    here=path(u,True)
    # Disable the original dynamic form submissions, telemetry and external media embeds.
    for node in list(doc.xpath('//script[@src]')):
        src=node.get('src','')
        if any(s in src for s in ('googletagmanager','google-analytics','connect.facebook.net')):node.drop_tree()
    for node in list(doc.xpath('//script[not(@src)]')):
        text=node.text or ''
        if ('gtag(' in text or 'google-analytics.com' in text or 'fbq(' in text):node.drop_tree()
    for node in list(doc.xpath('//iframe|//video|//audio')):
        src=node.get('src') or node.get('data-src') or ''
        if src:
            a=lh.Element('a',href=src,target='_blank',rel='noopener noreferrer');a.text='Abrir contenido multimedia en el sitio original';node.getparent().replace(node,a)
        else:node.drop_tree()
    for node in doc.iter():
        if not isinstance(node.tag,str):continue
        for attr in ('href','src','data-src','data-lazy-src','data-original','data-img-url','data-img','poster','data-url'):
            if node.get(attr):node.set(attr,rewrite(node.get(attr),u,here,nav=(node.tag=='a' and attr=='href')))
        for attr in ('srcset','data-srcset','data-lazy-srcset','data-img-srcset'):
            if node.get(attr):
                val=node.get(attr)
                if not val.startswith('data:'):
                    node.set(attr,', '.join(' '.join([rewrite(bits.split()[0],u,here),*bits.split()[1:]]) for bits in val.split(',') if bits.strip()))
        if node.get('style'):node.set('style',rewrite_css(node.get('style'),u,here))
        if node.tag=='style' and node.text:node.text=rewrite_css(node.text,u,here)
    body=doc.find('body')
    if body is not None:
        script=lh.Element('script');script.text="document.addEventListener('submit',function(e){e.preventDefault();e.stopImmediatePropagation();alert('Copia estática: utiliza fabasket.com para enviar formularios.');},true);"
        body.append(script)
    write(here,lh.tostring(doc,encoding='utf-8',method='html',doctype='<!doctype html>'))
write('.nojekyll',b'')
report={'source':ORIGIN,'pages_requested':len(pages),'pages_saved':len(docs),'assets_saved':len(rawassets),'files_failed':fail,'full_sitemap':args.all,'pdf_download':args.pdf}
write('mirror-report.json',json.dumps(report,indent=2,ensure_ascii=False).encode())
write('README.md',('# FABasket — copia estática autorizada\n\nFuente: https://fabasket.com/\n\nSe guardaron '+str(len(docs))+' páginas HTML y '+str(len(rawassets))+' recursos públicos. Las rutas capturadas son locales; las demás conservan el enlace a la fuente. No contiene WordPress, base de datos ni acceso privado: formularios, pagos, cuentas y funciones de servidor no funcionan en GitHub Pages. Los archivos que no se pudieron descargar se listan en mirror-report.json. No se descargan contenidos de audio o vídeo. No se publica el archivo de contactos de equipos protegido.\n').encode())
print(json.dumps({k:v for k,v in report.items() if k!='files_failed'}),flush=True)
print('Failures:',len(fail),flush=True)
