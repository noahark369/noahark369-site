#!/usr/bin/env python3
"""Build noahark369.com for Cloudflare Pages.

Reads the captured Webador pages in raw/ (main content only), converts the Webador
element tree into clean semantic HTML, wraps it in the new site template and writes
dist/. Python standard library only (Cloudflare Pages build: "python3 build.py",
output directory "dist").
"""
import html, json, os, re, shutil
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "raw")
DIST = os.path.join(ROOT, "dist")
CFG = json.load(open(os.path.join(ROOT, "site.json"), encoding="utf-8"))
MANIFEST = json.load(open(os.path.join(RAW, "manifest.json"), encoding="utf-8"))
API_OLD = "https://elitequalification.com/wp-json"
API_NEW = CFG["api_base"]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

# ---------------------------------------------------------------- tiny DOM
class Node:
    __slots__ = ("tag", "attrs", "children", "parent")
    def __init__(self, tag, attrs=None, parent=None):
        self.tag, self.attrs, self.children, self.parent = tag, dict(attrs or {}), [], parent
    def cls(self):
        return self.attrs.get("class", "").split()
    def has(self, c):
        return c in self.cls()
    def find_all(self, pred):
        out = []
        for ch in self.children:
            if isinstance(ch, Node):
                if pred(ch): out.append(ch)
                out.extend(ch.find_all(pred))
        return out
    def find(self, pred):
        r = self.find_all(pred)
        return r[0] if r else None

class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.root = Node("#root"); self.cur = self.root
    def handle_starttag(self, tag, attrs):
        n = Node(tag, [(k, v if v is not None else "") for k, v in attrs], self.cur)
        self.cur.children.append(n)
        if tag not in VOID: self.cur = n
    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, [(k, v if v is not None else "") for k, v in attrs], self.cur))
    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag: n = n.parent
        if n is not self.root: self.cur = n.parent
    def handle_data(self, d): self.cur.children.append(d)
    def handle_entityref(self, name): self.cur.children.append("&%s;" % name)
    def handle_charref(self, name): self.cur.children.append("&#%s;" % name)
    def handle_comment(self, d): pass

def parse(s):
    b = TreeBuilder(); b.feed(s); b.close(); return b.root

def raw_html(n):
    """Serialize a subtree as-is (used for custom HTML blocks)."""
    if isinstance(n, str): return n
    if n.tag == "#root": return "".join(raw_html(c) for c in n.children)
    a = "".join(' %s="%s"' % (k, html.escape(html.unescape(v), quote=True)) if v != "" else " " + k for k, v in n.attrs.items())
    if n.tag in VOID: return "<%s%s>" % (n.tag, a)
    return "<%s%s>%s</%s>" % (n.tag, a, "".join(raw_html(c) for c in n.children), n.tag)

def text_of(n):
    if isinstance(n, str): return html.unescape(n)
    return "".join(text_of(c) for c in n.children)

# ---------------------------------------------------------------- assets
IMG_MAP = {}       # webador url -> /assets/img/<name>
USED_IMGS = {}     # local raw path -> dist name
def norm_url(u):
    return html.unescape(u or "").strip()
for url, local in list(MANIFEST.get("images", {}).items()) + list(CFG.get("extra_images", {}).items()):
    IMG_MAP[norm_url(url)] = local
def img_src(u):
    u = norm_url(u)
    local = IMG_MAP.get(u)
    if not local:
        base = u.split("?")[0]
        local = next((v for k, v in IMG_MAP.items() if k.split("?")[0] == base), None)
    if not local: return u
    name = re.sub(r"^\d+_", "", os.path.basename(local))
    name = re.sub(r"-(high|standard)(-\w{6})?\.", ".", name)
    if name in USED_IMGS.values() and USED_IMGS.get(local) != name:
        name = os.path.basename(local)
    USED_IMGS[local] = name
    return "/assets/img/" + name

def fix_href(u):
    u = norm_url(u)
    u = re.sub(r"^https?://(www\.)?noahark369\.com", "", u) or "/"
    for old, new in CFG["redirects"].items():
        if u.rstrip("/") == old: return new
    return u

# ---------------------------------------------------------------- rich text cleaning
KEEP = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "li", "strong", "b", "em", "i", "u", "a", "br",
        "blockquote", "table", "thead", "tbody", "tr", "th", "td", "sup", "sub", "img", "hr", "code"}
def clean(n, depth=0):
    if isinstance(n, str): return n
    inner = "".join(clean(c, depth + 1) for c in n.children)
    t = n.tag
    if t not in KEEP: return inner
    attrs = ""
    st = n.attrs.get("style", "")
    if "text-align: center" in st: attrs += ' class="tc"'
    elif "text-align: right" in st: attrs += ' class="tr"'
    if t == "a":
        href = fix_href(n.attrs.get("href", ""))
        ext = href.startswith("http") and "noahark369.com" not in href
        attrs += ' href="%s"' % html.escape(href, quote=True)
        if ext: attrs += ' target="_blank" rel="noopener"'
    if t == "img":
        return '<img src="%s" alt="%s" loading="lazy">' % (img_src(n.attrs.get("src", "")), html.escape(n.attrs.get("alt", ""), quote=True))
    if t in ("b",): t = "strong"
    if t in ("h1", "h2", "h3", "h4", "h5", "h6") and len(re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", inner))).strip()) > 140:
        return '<p class="lead%s">%s</p>' % (" tc" if "tc" in attrs else "", inner)
    if t in ("br", "hr"): return "<%s>" % t
    if t in ("p", "li", "h1", "h2", "h3", "h4", "h5", "h6") and not re.sub(r"(&nbsp;|\s|<br>)+", "", inner):
        return ""
    return "<%s%s>%s</%s>" % (t, attrs, inner, t)

# ---------------------------------------------------------------- element conversion
def jw_type(n):
    c = n.cls()
    if "jw-element" not in c: return None
    for x in c:
        if x.startswith("jw-") and x not in ("jw-tree-node", "jw-element", "jw-tree-container", "jw-responsive") and not x.startswith("jw-node-") and "--" not in x:
            return x[3:]
    return None

def children_elements(n):
    """Direct jw-element descendants (skipping wrapper divs)."""
    out = []
    for ch in n.children:
        if not isinstance(ch, Node): continue
        if jw_type(ch): out.append(ch)
        else: out.extend(children_elements(ch))
    return out

def contact_form(ctx):
    ctx["needs_contact"] = True
    return ('<form class="contact-form" data-contact-form novalidate>'
            '<div class="field"><label>Name *</label><input name="name" required autocomplete="name"></div>'
            '<div class="field"><label>Email address *</label><input name="email" type="email" required autocomplete="email"></div>'
            '<div class="field"><label>Message *</label><textarea name="message" rows="5" required></textarea></div>'
            '<input class="hp" name="website" tabindex="-1" autocomplete="off" aria-hidden="true">'
            '<button class="btn btn--primary" type="submit">Send message</button><p class="form-status" role="status"></p></form>')

DECOR = re.compile(r'^(<hr class="divider">|<div style="height:\d+px"></div>)$')
def join_trim(parts):
    """Join converted parts, dropping spacers/dividers at the start and end (they only add uneven gaps)."""
    parts = [p for p in parts if p and p.strip()]
    while parts and DECOR.match(parts[0]): parts.pop(0)
    while parts and DECOR.match(parts[-1]): parts.pop()
    return "".join(parts)

def convert(n, ctx):
    t = jw_type(n)
    if t == "strip-root":
        return "".join(convert(c, ctx) for c in children_elements(n))
    if t == "strip":
        accent = n.has("jw-strip--color-accent")
        ctx["strip_i"] += 1
        inner = join_trim([convert(c, ctx) for c in children_elements(n)])
        if not inner.strip(): return ""
        kind = "hero" if (accent and ctx["strip_i"] == 1) else ("band" if accent else "plain")
        return '<section class="sec sec--%s"><div class="wrap">%s</div></section>\n' % (kind, inner)
    if t == "columns":
        cols = children_elements(n)
        widths = []
        for c in cols:
            m = re.search(r"width:\s*([\d.]+)%", c.attrs.get("style", ""))
            widths.append(round(float(m.group(1)) / 10, 2) if m else 1)
        bodies = [join_trim([convert(e, ctx) for e in children_elements(c)]) for c in cols]
        if not any(b.strip() for b in bodies): return ""
        def col_html(b):
            cls = "col"
            if ("Contact" in b and "Details" in b or 'class="map-card"' in b) and "<form" not in b: cls += " col--info"
            elif len(cols) >= 3 and re.search(r'<a class="btn btn--primary"[^>]*>[^<]*</a></p>$', b) and '<div class="card">' not in b:
                cls += " col--panel"
            return '<div class="%s">%s</div>' % (cls, b)
        inner = "".join(col_html(b) for b in bodies)
        all_cards = all(re.match(r'^<div class="card">', b) for b in bodies if b.strip())
        mod = (" cols--many" if len(cols) >= 5 else "") + (" cols--cards" if all_cards else "")
        gtc = " ".join("%sfr" % w for w in widths)
        return '<div class="cols%s" style="--gtc:%s">%s</div>' % (mod, gtc, inner)
    if t == "column":
        return "".join(convert(e, ctx) for e in children_elements(n))
    if t == "box":
        return '<div class="card">%s</div>' % join_trim([convert(e, ctx) for e in children_elements(n)])
    if t == "image-text":
        body = n.find(lambda x: x.has("jw-element-imagetext-text"))
        img = n.find(lambda x: x.tag == "img")
        out = ""
        if img is not None and (body is None or img not in body.find_all(lambda x: x.tag == "img")):
            out += '<img class="it-img" src="%s" alt="" loading="lazy">' % img_src(img.attrs.get("src", ""))
        out += '<div class="prose">%s</div>' % (clean(body) if body is not None else "")
        return out
    if t == "image":
        img = n.find(lambda x: x.tag == "img")
        if img is None: return ""
        a = n.find(lambda x: x.tag == "a")
        tag = '<img class="pic" src="%s" alt="%s" loading="lazy">' % (img_src(img.attrs.get("src", "")), html.escape(img.attrs.get("alt", ""), quote=True))
        if a is not None and a.attrs.get("href"): tag = '<a href="%s">%s</a>' % (html.escape(fix_href(a.attrs["href"]), quote=True), tag)
        return '<figure class="figure">%s</figure>' % tag
    if t == "button":
        a = n.find(lambda x: x.tag == "a")
        if a is None: return ""
        cap = re.sub(r"\s+", " ", text_of(a)).strip()
        href = fix_href(a.attrs.get("href", "#"))
        ext = href.startswith("http")
        if href in CFG.get("drop_buttons_to", []): return ""
        center = "jw-btn-is-center" in raw_html(n)
        return '<p class="%s"><a class="btn btn--primary" href="%s"%s>%s</a></p>' % (
            "tc" if center else "", html.escape(href, quote=True), ' target="_blank" rel="noopener"' if ext else "", html.escape(cap))
    if t == "html":
        inner = "".join(raw_html(c) for c in n.children)
        inner = inner.replace(API_OLD, API_NEW)
        inner = re.sub(r"https?://(www\.)?noahark369\.com(?=/)", "", inner)
        return '<div class="custom-block">%s</div>' % inner
    if t == "contact-form":
        return contact_form(ctx)
    if t == "map":
        d = n.find(lambda x: x.has("jw-map-div"))
        loc = html.unescape(d.attrs.get("data-location", CFG["contact"]["address"])) if d is not None else CFG["contact"]["address"]
        return ('<div class="map-card"><strong>Location</strong><p>%s</p><a class="btn btn--ghost" target="_blank" rel="noopener" '
                'href="https://maps.google.com/?q=%s">Open in Google Maps</a></div>') % (html.escape(loc), html.escape(loc.replace(" ", "+")))
    if t == "video":
        f = n.find(lambda x: x.tag == "iframe")
        if f is None: return ""
        src = norm_url(f.attrs.get("src", "")).replace("www.youtube.com/embed", "www.youtube-nocookie.com/embed")
        return '<div class="video"><iframe src="%s" title="Video" loading="lazy" allow="accelerometer; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe></div>' % html.escape(src, quote=True)
    if t == "accordion":
        items = n.find_all(lambda x: x.has("jw-element-accordion__item"))
        out = []
        for it in items:
            hd = it.find(lambda x: x.has("jw-element-accordion__heading"))
            ct = it.find(lambda x: x.has("jw-element-accordion__content"))
            out.append('<details class="acc"><summary>%s</summary><div class="prose">%s</div></details>' % (
                html.escape(re.sub(r"\s+", " ", text_of(hd)).strip()) if hd is not None else "", clean(ct) if ct is not None else ""))
        return '<div class="accordion">%s</div>' % "".join(out)
    if t == "separator":
        return '<hr class="divider">'
    if t == "spacer":
        m = re.search(r"height:\s*(\d+)px", raw_html(n))
        h = min(int(m.group(1)), 48) if m else 16
        return '<div style="height:%dpx"></div>' % h if h > 8 else ""
    if t == "social-follow":
        ctx["social"] = True
        return social_row()
    if t == "album-gallery":
        links = n.find_all(lambda x: x.tag == "a" and x.attrs.get("data-full"))
        imgs = "".join('<a href="%s" target="_blank" rel="noopener"><img src="%s" alt="%s" loading="lazy"></a>' % (
            img_src(a.attrs["data-full"]), img_src(a.attrs["data-full"]), html.escape(a.attrs.get("title", ""), quote=True)) for a in links)
        return '<div class="gallery">%s</div>' % imgs
    return "".join(convert(c, ctx) for c in children_elements(n))

def social_row():
    c = CFG["contact"]
    return ('<div class="social"><a class="soc soc--wa" href="%s" target="_blank" rel="noopener">WhatsApp</a>'
            '<a class="soc soc--tg" href="%s" target="_blank" rel="noopener">Telegram</a>'
            '<a class="soc soc--yt" href="%s" target="_blank" rel="noopener">YouTube</a></div>') % (c["whatsapp"], c["telegram"], c["youtube"])

# ---------------------------------------------------------------- template
def nav_html(current):
    items = []
    for it in CFG["nav"]:
        if "children" in it:
            sub = "".join('<a href="%s">%s</a>' % (c["href"], html.escape(c["label"])) for c in it["children"])
            items.append('<div class="nav-dd"><a href="%s" class="%s">%s</a><div class="dd">%s</div></div>' % (
                it["href"], "on" if current.startswith(it["href"]) and it["href"] != "/" else "", html.escape(it["label"]), sub))
        else:
            on = "on" if current == it["href"] else ""
            items.append('<a href="%s" class="%s">%s</a>' % (it["href"], on, html.escape(it["label"])))
    return "".join(items)

def page(path, meta, body, ctx):
    base = open(os.path.join(ROOT, "templates", "base.html"), encoding="utf-8").read()
    ov = CFG["pages"].get(path, {})
    title = ov.get("title") or meta.get("title") or "NoahArk369"
    desc = ov.get("description") or meta.get("description") or meta.get("desc") or CFG["default_description"]
    robots = "noindex, nofollow" if (ov.get("noindex") or path in CFG["noindex"]) else "index, follow"
    lang = ov.get("lang", "en")
    rep = {
        "{{lang}}": lang, "{{dir}}": "rtl" if lang == "ar" else "ltr",
        "{{title}}": html.escape(title), "{{description}}": html.escape(desc, quote=True),
        "{{robots}}": robots, "{{canonical}}": CFG["site_url"] + (path if path != "/" else "/"),
        "{{nav}}": nav_html(path), "{{body}}": body, "{{year}}": "2026",
        "{{social}}": social_row(),
        "{{email_sales}}": CFG["contact"]["email_sales"], "{{email_support}}": CFG["contact"]["email_support"],
        "{{address}}": html.escape(CFG["contact"]["address"]), "{{api_base}}": API_NEW,
        "{{whatsapp}}": CFG["contact"]["whatsapp"], "{{telegram}}": CFG["contact"]["telegram"],
        "{{page_class}}": "page-" + (path.strip("/").replace("/", "-") or "home"),
    }
    for k, v in rep.items(): base = base.replace(k, v)
    # cache-busting: assets are cached for 7 days, so every build links them with a content hash
    for asset in ("/assets/css/site.css", "/assets/js/site.js"):
        base = base.replace('"%s"' % asset, '"%s?v=%s"' % (asset, ASSET_VER.get(asset, "")))
    return base

import hashlib
ASSET_VER = {a: hashlib.sha256(open(os.path.join(ROOT, a.lstrip("/")), "rb").read()).hexdigest()[:10]
             for a in ("/assets/css/site.css", "/assets/js/site.js")}

def out_path(path):
    if path == "/": return os.path.join(DIST, "index.html")
    return os.path.join(DIST, path.strip("/") + ".html")  # Pages serves /x from x.html (no trailing slash)

def build():
    if os.path.isdir(DIST): shutil.rmtree(DIST)
    os.makedirs(DIST)
    shutil.copytree(os.path.join(ROOT, "assets"), os.path.join(DIST, "assets"))
    os.makedirs(os.path.join(DIST, "assets", "brand"), exist_ok=True)
    for name, src in CFG["brand_images"].items():
        shutil.copy(os.path.join(RAW, src), os.path.join(DIST, "assets", "brand", name))
    sitemap = []
    for path, src in CFG["sources"].items():
        meta = MANIFEST["pages"].get(src, {})
        raw = open(os.path.join(RAW, meta["file"]), encoding="utf-8").read()
        tree = parse(raw)
        main = tree.find(lambda x: x.has("main-content")) or tree
        ctx = {"strip_i": 0}
        rootn = main.find(lambda x: jw_type(x) == "strip-root")
        body = convert(rootn, ctx) if rootn is not None else clean(main)
        extra = CFG["pages"].get(path, {}).get("prepend", "")
        for a, b in CFG.get("text_fixes", {}).items(): body = body.replace(a, b)
        html_out = page(path, meta, extra + body, ctx)
        p = out_path(path); os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(html_out)
        if path not in CFG["noindex"] and not CFG["pages"].get(path, {}).get("noindex"):
            sitemap.append(CFG["site_url"] + (path if path != "/" else "/"))
    # static pages that are not from raw (admin, 404)
    for path, f in CFG.get("static", {}).items():
        body = open(os.path.join(ROOT, f), encoding="utf-8").read()
        html_out = page(path, {"title": CFG["pages"].get(path, {}).get("title", "NoahArk369")}, body, {})
        target = os.path.join(DIST, "404.html") if path == "/404" else out_path(path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        open(target, "w", encoding="utf-8").write(html_out)
    # images actually used
    os.makedirs(os.path.join(DIST, "assets", "img"), exist_ok=True)
    for local, name in USED_IMGS.items():
        shutil.copy(os.path.join(RAW, local), os.path.join(DIST, "assets", "img", name))
    # redirects, headers, sitemap, robots
    lines = ["%s %s 301" % (a, b) for a, b in CFG["redirects"].items()]
    lines += ["%s %s 302" % (a, b) for a, b in CFG.get("temp_redirects", {}).items()]
    open(os.path.join(DIST, "_redirects"), "w").write("\n".join(lines) + "\n")
    shutil.copy(os.path.join(ROOT, "templates", "_headers"), os.path.join(DIST, "_headers"))
    open(os.path.join(DIST, "sitemap.xml"), "w").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join("  <url><loc>%s</loc></url>\n" % u for u in sitemap) + "</urlset>\n")
    open(os.path.join(DIST, "robots.txt"), "w").write(
        "User-agent: *\nDisallow: /admin\nAllow: /\nSitemap: %s/sitemap.xml\n" % CFG["site_url"])
    print("built %d pages, %d images" % (len(CFG["sources"]) + len(CFG.get("static", {})), len(USED_IMGS)))

if __name__ == "__main__":
    build()
