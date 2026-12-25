"""Vista estática y aislada; nunca ejecuta código al recorrer la galería."""
import html
import json
import re
from html.parser import HTMLParser

class Preview(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts=[]; self.skip=0; self.size=0; self.settings={}
    def handle_starttag(self, tag, attrs):
        if tag in ('script','iframe','object','audio','video','template'):
            self.skip+=1; return
        if self.skip or self.size>750000: return
        if tag=='meta':
            values=dict(attrs)
            if values.get('name') in ('nota-tema-inicial','nota-modo-inicial','nota-estilo-inicial'):
                self.settings[values['name']]=values.get('content','')
        if tag in ('base','meta','link'): return
        safe=[]
        for key,value in attrs:
            if key.startswith('on') or key in ('href','srcdoc','action','formaction','autofocus'): continue
            if key in ('src','poster','srcset') and (not (value or '').startswith('data:image/') or len(value)>100000): continue
            safe.append(key if value is None else key+'="'+html.escape(value,quote=True)+'"')
        self.add('<'+tag+(' '+' '.join(safe) if safe else '')+'>')
    def handle_endtag(self,tag):
        if tag in ('script','iframe','object','audio','video','template'):
            self.skip=max(0,self.skip-1);return
        if not self.skip:self.add('</'+tag+'>')
    def handle_data(self,data):
        if self.skip:return
        data=re.sub(r'@font-face\s*\{[^}]*\}', '', data, flags=re.I)
        self.add(data)
    def handle_entityref(self,name):
        if not self.skip:self.add('&'+name+';')
    def handle_charref(self,name):
        if not self.skip:self.add('&#'+name+';')
    def add(self,text):
        if self.size+len(text)>1000000:return
        self.parts.append(text);self.size+=len(text)

def preview_html(source,title):
    p=Preview();p.feed(source)
    result=''.join(p.parts)
    family=p.settings.get('nota-tema-inicial','')
    mode='dark' if p.settings.get('nota-modo-inicial')=='dark' else 'light'
    theme=family
    if family:
        match=re.search(r'\{[^{}]*"id"\s*:\s*"'+re.escape(family)+r'"[^{}]*\}',source)
        if match:
            try:theme=json.loads(match[0]).get(mode,family)
            except ValueError:pass
        attrs=' data-theme="'+html.escape(theme,quote=True)+'" data-estilo="'+html.escape(p.settings.get('nota-estilo-inicial','editorial'),quote=True)+'"'
        if re.search(r'<html\b',result,re.I):result=re.sub(r'<html\b[^>]*>','<html'+attrs+'>',result,count=1,flags=re.I)
        else:result='<html'+attrs+'>'+result+'</html>'
    override='<style>html{scroll-behavior:auto!important}body{pointer-events:none!important}*{animation:none!important;transition:none!important;caret-color:transparent!important}[data-reveal],.reveal,.animar{opacity:1!important;transform:none!important}dialog,iframe,audio,video,[role="dialog"],.nota-revision,.nota-regla,.nota-indice{display:none!important}</style>'
    # Las apps cuyo contenido depende de JS conservan una portada identificable.
    text=re.sub(r'<style\b[^>]*>.*?</style>','',result,flags=re.S|re.I)
    text=re.sub(r'<[^>]+>','',text).strip()
    if len(text)<40:result='<html><body style="padding:64px;background:#f8f5ef;color:#272520;font:32px Georgia"><small>DOCUMENTO INTERACTIVO</small><h1>'+html.escape(title)+'</h1><p>Abre el artefacto para explorar su contenido.</p></body></html>'
    return result+override


# Lo único que puede llevar una página que se muestra fuera del portal. Lo que no está aquí no sale: ni lo que
# ejecuta, ni lo que pide algo a la red, ni lo que cambia el documento que la rodea.
STILL_TAGS = set('''html head body main article section header footer nav aside div span p h1 h2 h3 h4 h5 h6 hr br wbr ul ol li dl dt dd
  a b i u s em strong small mark sub sup del ins abbr cite q blockquote code pre kbd samp var time address figure figcaption img picture
  table caption colgroup col thead tbody tfoot tr th td details summary button label fieldset legend output progress meter ruby rt rp bdi bdo
  svg g path rect circle ellipse line polyline polygon text tspan textpath defs lineargradient radialgradient stop clippath mask pattern
  marker symbol desc foreignobject'''.split())
STILL_ATTRS = set('''class id style lang dir title alt width height colspan rowspan span scope role start reversed value max min datetime hidden open
  d x y x1 x2 y1 y2 cx cy r rx ry dx dy fx fy points viewbox preserveaspectratio transform rotate offset pathlength fill fill-opacity fill-rule
  stroke stroke-width stroke-opacity stroke-linecap stroke-linejoin stroke-dasharray stroke-dashoffset stroke-miterlimit opacity
  clip-path clip-rule mask marker-start marker-mid marker-end stop-color stop-opacity color font-size font-family font-weight font-style
  letter-spacing text-anchor dominant-baseline alignment-baseline gradientunits gradienttransform patternunits patterncontentunits
  patterntransform clippathunits maskunits markerwidth markerheight markerunits orient refx refy vector-effect'''.split())
# Lo que se quita con todo su contenido; de las demás etiquetas ajenas a la lista queda el texto.
STILL_SKIP = {'script','style','iframe','object','audio','video','template','noscript','noembed','noframes','xmp','plaintext','textarea','select','title','frameset'}
DATA_IMAGE = re.compile(r'data:image/(?:png|jpe?g|gif|webp|avif|svg\+xml)[;,]', re.I)


def still_css(css):
    """CSS que no pide nada a la red: sin @import, y url() sólo con imágenes incluidas o partes del mismo documento."""
    while True:
        before=css
        css=re.sub(r'/\*.*?(?:\*/|$)','',css,flags=re.S)
        # Una letra escrita con escape (u\72l) es la misma letra para el navegador.
        css=re.sub(r'\\([0-9a-f]{1,6})\s?',lambda m:chr(int(m[1],16)) if int(m[1],16)<128 and chr(int(m[1],16)).isalpha() else m[0],css,flags=re.I)
        css=re.sub(r'\\([g-z])',r'\1',css,flags=re.I)
        css=re.sub(r'@import\b[^;]*;?|javascript\s*:|expression\s*\(|-moz-binding|(?<![\w-])behavior\s*:|\bon[a-z]+\s*=|<(?=[a-z/!?])','',css,flags=re.I)
        css=re.sub(r'url\((?!\s*["\']?(?:#|data:image/))[^)]*\)?','none',css,flags=re.I)
        css=re.sub(r'(?<![\w-])(?:-webkit-)?(?:image-set|image|src)\([^;}]*','none',css,flags=re.I)
        if css==before:return css


class Still(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.skip=[];self.css=None
    def text(self,value):
        # Escrito así se lee igual y no se confunde con un manejador ni con un enlace que ejecuta.
        return re.sub(r'(javascript\s*):',r'\1&#58;',html.escape(value,quote=True),flags=re.I).replace('=','&#61;')
    def handle_starttag(self,tag,attrs):
        if self.skip:
            if tag==self.skip[-1]:self.skip.append(tag)
            return
        if tag=='style':self.css=[];self.skip.append(tag);return
        if tag in STILL_SKIP:self.skip.append(tag);return
        if tag not in STILL_TAGS:return
        out=[]
        for key,value in attrs:
            value=value or ''
            if key=='src' and tag=='img' and DATA_IMAGE.match(value):out.append('src="'+html.escape(value,quote=True)+'"');continue
            if key not in STILL_ATTRS and not re.fullmatch(r'(?:data|aria)-[a-z0-9-]+',key):continue
            # También los atributos de SVG (fill, mask…) aceptan url().
            out.append(key+'="'+self.text(still_css(value) if key=='style' or '(' in value or '\\' in value else value)+'"')
        self.parts.append('<'+' '.join([tag,*out])+'>')
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if self.skip and self.skip[-1]==tag:self.handle_endtag(tag)
        elif tag in STILL_TAGS and not self.skip and tag not in ('br','hr','img','wbr','col'):self.parts.append('</'+tag+'>')
    def handle_endtag(self,tag):
        if self.skip:
            if tag!=self.skip[-1]:return
            self.skip.pop()
            if tag=='style' and not self.skip and self.css is not None:self.parts.append('<style>'+still_css(''.join(self.css))+'</style>');self.css=None
            return
        if tag in STILL_TAGS:self.parts.append('</'+tag+'>')
    def handle_data(self,data):
        if not self.skip:self.parts.append(self.text(data))
        elif self.css is not None:self.css.append(data)


def standalone(source,title):
    """La misma vista para mostrarla fuera del portal: autocontenida, sin nada que se ejecute ni que pida algo a la red.
    Es la única defensa que viaja dentro del documento: quien la muestra puede no conservar las cabeceras."""
    page=Still();page.feed(preview_html(source,title));page.close()
    return ''.join(page.parts)
