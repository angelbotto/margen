"""Contrato reutilizable para crear y verificar artefactos Margen. Sin red."""
from pathlib import Path
from html.parser import HTMLParser
from html import escape
import datetime,hashlib,json,re
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
VERSION='4'
from themes import THEMES,FAMILIES,MODES,ESTILOS,DEFAULT_ESTILO,normalize
from brands import BRANDS,identity,logo
from identity import mark as margen_mark, favicon as margen_favicon
from project_profile import FORMATS, company_logo
import look as looks
STYLES=('editorial','sobrio','tecnico','libro','revista','bitacora')
NOSCRIPT='.nota-estandar > .pagina { display:grid!important; grid-template-columns:1fr min(var(--texto),calc(100% - 2 * var(--gutter))) 1fr; row-gap:28px; }.nota-estandar .indice,.nota-estandar ~ .regla,.navegacion-editorial,.nota-estandar .paginacion { display:none!important; }'
THREE='https://cdnjs.cloudflare.com/ajax/libs/three.js/0.160.1/three.min.js'
CORE=['packages/core/components/interface.js','packages/core/components/reader-controls.js','packages/core/components/audio.js','packages/core/components/controls.js','packages/core/components/editorial-pieces.js','packages/core/components/reader.js','packages/core/components/code.js','packages/core/components/review.js']
ORDER=['packages/core/components/interface.js','packages/core/components/reader-controls.js','packages/core/components/relationship-map.js','packages/core/components/catalog.js','packages/core/components/audio.js','packages/core/components/controls.js','packages/core/components/editorial-pieces.js','packages/core/components/embeds.js','packages/core/components/reader.js','packages/core/components/brand.js','packages/core/components/chapters.js','packages/core/components/presentation.js','packages/core/components/geography.js','packages/core/components/globe.js','packages/core/components/fleet.js','packages/core/components/chart-core.js','packages/core/components/charts.js','packages/core/components/analytics.js','packages/core/components/tables.js','packages/core/components/sound.js','packages/core/components/writing.js','packages/core/components/handwriting.js','packages/core/components/attention-map.js','packages/core/components/scene.js','packages/core/components/reports.js','packages/core/components/prototype.js','packages/core/components/tabs.js','packages/core/components/editorial.js','packages/core/components/invitation.js','packages/core/components/code.js','packages/core/components/table-model.js','packages/core/components/data-explorer.js','packages/core/components/evidence.js','packages/core/components/review.js']
ATTRS={'data-margen-marca':['packages/core/components/brand.js'],'data-presentation':['packages/core/components/presentation.js'],'data-relationship-map':['packages/core/components/relationship-map.js'],'data-buscador-recetas':['packages/core/components/catalog.js'],'data-evidencia':['packages/core/components/chart-core.js','packages/core/components/evidence.js'],'data-flota':['packages/core/components/geography.js','packages/core/components/globe.js','packages/core/components/fleet.js'],'data-actividad':['packages/core/components/editorial-pieces.js'],'data-aviso-animado':['packages/core/components/editorial-pieces.js'],'data-galeria':['packages/core/components/editorial-pieces.js'],'data-grafica':['packages/core/components/chart-core.js','packages/core/components/charts.js'],'data-analitica':['packages/core/components/chart-core.js','packages/core/components/geography.js','packages/core/components/analytics.js'],'data-tabla':['packages/core/components/tables.js'],'data-escena':['packages/core/components/geography.js','packages/core/components/scene.js'],'data-reporte':['packages/core/components/chart-core.js','packages/core/components/reports.js'],'data-escritura':['packages/core/components/sound.js','packages/core/components/writing.js'],'data-mano':['packages/core/components/handwriting.js'],'data-subrayar':['packages/core/components/handwriting.js'],'data-atencion':['packages/core/components/chart-core.js','packages/core/components/attention-map.js'],'data-visor':['packages/core/components/prototype.js'],'data-pestanas':['packages/core/components/tabs.js'],'data-archivo':['packages/core/components/editorial.js'],'data-config-editorial':['packages/core/components/editorial.js'],'data-invitacion':['packages/core/components/invitation.js'],'data-explorador':['packages/core/components/table-model.js','packages/core/components/data-explorer.js'],'data-canal-sonido':['packages/core/components/sound.js'],'data-embed':['packages/core/components/embeds.js']}
VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
class Node:
 def __init__(self,tag='',attrs=(),parent=None):self.tag=tag;self.attrs=dict(attrs);self.parent=parent;self.children=[];self.parts=[]
 @property
 def classes(self):return set((self.attrs.get('class') or '').split())
 def has_ancestor(self,tag):return bool(self.parent and (self.parent.tag==tag or self.parent.has_ancestor(tag)))
 def text(self):return ''.join(p.text() if isinstance(p,Node) else p for p in self.parts)
 def descendants(self):return [c for child in self.children for c in [child,*child.descendants()]]
class Document(HTMLParser):
 def __init__(self,html):
  super().__init__(convert_charrefs=True);self.root=Node();self.stack=[self.root];self.nodes=[];self.feed(html)
 def handle_starttag(self,tag,attrs):
  n=Node(tag,attrs,self.stack[-1]);n.parent.children.append(n);n.parent.parts.append(n);self.nodes.append(n)
  if tag not in VOID:self.stack.append(n)
 def handle_endtag(self,tag):
  for i in range(len(self.stack)-1,0,-1):
   if self.stack[i].tag==tag:del self.stack[i:];break
 def handle_data(self,data):self.stack[-1].parts.append(data)
 def handle_startendtag(self,tag,attrs):self.handle_starttag(tag,attrs);self.handle_endtag(tag)
 @property
 def live(self):return [n for n in self.nodes if not n.has_ancestor('template')]

def recipe(key):
 text=(ROOT/'docs/components.md').read_text()
 return re.search(r'<!-- nota:ejemplo '+re.escape(key)+r' -->\s*```html\n(.*?)\n```',text,re.S).group(1)
def appearance():
 return re.search(r'<details class="apariencia-menu orbita"[\s\S]*?</details>',recipe('apariencia')).group().replace('apariencia-orbita','apariencia-principal')
def revision():
 s=recipe('revision').replace('<section class="pieza" id="revision-ejemplo" data-revision>','<div id="revision-base" data-revision hidden>')
 return s.removesuffix('</section>')+'</div>'
def modules_for(nodes,multipage=False):
 result=set(CORE)
 if multipage:result.add('packages/core/components/chapters.js')
 for n in nodes:
  for attr,modules in ATTRS.items():
   if attr in n.attrs:result.update(modules)
  if n.attrs.get('data-reporte')=='recorrido':result.add('packages/core/components/globe.js')
 return [m for m in ORDER if m in result]
def toc(content):
 items=[]
 for n in Document(content).live:
  if n.tag!='h2':continue
  anchor=n
  while anchor and not anchor.attrs.get('id'):anchor=anchor.parent
  if not anchor:raise ValueError('Cada h2 necesita un id propio o en su sección.')
  items.append((anchor.attrs['id'],n.text().strip()))
 return items

MONTHS=('ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic')
REACTIONS=[('util','Útil','<path d="M7 11v9H4v-9h3Zm0 0 4-7a2 2 0 0 1 2 2v3h5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 16.8 19H7"/>'),
 ('volver','Para volver','<path d="M6 4h12v16l-6-4-6 4V4Z"/>'),
 ('pensar','Me hizo pensar','<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.4 1 1.1 1 1.8V16h5v-.3c0-.7.4-1.4 1-1.8A6 6 0 0 0 12 3Z"/>')]
def plain_text(value,field,limit):
 """Short author text: escaped on output, never markup."""
 if value is None:return None
 if not isinstance(value,str) or not value.strip() or len(value)>limit or re.search(r'[\x00-\x1f\x7f]',value):raise ValueError(field+': texto de 1 a '+str(limit)+' caracteres, sin controles.')
 return value.strip()
def safe_url(value,field):
 if not isinstance(value,str) or len(value)>2048 or re.search(r'[\s<>"\'`\\\x00-\x1f\x7f]',value):raise ValueError(field+': URL inválida.')
 parts=urlsplit(value)
 if parts.scheme=='mailto' and re.fullmatch(r'[^@/?#]+@[^@/?#]+\.[^@/?#]+',parts.path or ''):return value
 if parts.scheme=='https' and parts.hostname and '@' not in parts.netloc:return value
 raise ValueError(field+': solo https:// sin credenciales o mailto:.')
def document_dates(value,field='date'):
 """Explicit publication/update dates. Nothing is inferred from the build time."""
 if value is None:return None
 if isinstance(value,str):value={'published':value}
 if not isinstance(value,dict) or 'published' not in value or not set(value)<={'published','updated'}:raise ValueError(field+': AAAA-MM-DD o {"published","updated"}.')
 def day(v,name):
  if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError(name+': fecha ISO AAAA-MM-DD.')
  try:return datetime.date.fromisoformat(v)
  except ValueError:raise ValueError(name+': fecha inexistente.') from None
 published=day(value['published'],field+'.published');updated=day(value['updated'],field+'.updated') if value.get('updated') is not None else None
 if updated and updated<published:raise ValueError(field+': la actualización no puede ser anterior a la publicación.')
 return published,updated
def date_markup(dates):
 published,updated=dates
 when=lambda d:'<time datetime="'+d.isoformat()+'">'+str(d.day)+' '+MONTHS[d.month-1]+' '+str(d.year)+'</time>'
 return '<p class="cabecera-fecha">'+('Publicado '+when(published)+' · Actualizado '+when(updated) if updated and updated!=published else when(published))+'</p>'
def footer_options(value):
 """Validate an optional author-owned footer; the platform credit is opt-in (platform: true)."""
 if value is None:return None
 if not isinstance(value,dict) or not set(value)<={'author','note','links','platform'}:raise ValueError('footer: claves permitidas author, note, links y platform.')
 links=value.get('links',[])
 if not isinstance(links,list) or len(links)>8:raise ValueError('footer.links: lista de hasta 8 enlaces.')
 clean=[]
 for i,link in enumerate(links):
  if not isinstance(link,dict) or not {'label','href'}<=set(link)<={'label','href','detail'}:raise ValueError('footer.links['+str(i)+']: requiere label y href; detail es opcional.')
  clean.append((plain_text(link['label'],'footer.links['+str(i)+'].label',60),safe_url(link['href'],'footer.links['+str(i)+'].href'),plain_text(link.get('detail'),'footer.links['+str(i)+'].detail',80)))
 platform=value.get('platform',False)
 if not isinstance(platform,bool):raise ValueError('footer.platform: true o false.')
 result={'author':plain_text(value.get('author'),'footer.author',120),'note':plain_text(value.get('note'),'footer.note',280),'links':clean,'platform':platform}
 if not (result['author'] or result['note'] or clean or platform):raise ValueError('footer: no puede quedar vacío.')
 return result
def reactions_markup():
 buttons=''.join('<button type="button" data-reaccion="'+key+'" aria-pressed="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+icon+'</svg><span>'+label+'</span></button>' for key,label,icon in REACTIONS)
 return '<div class="reacciones" data-reacciones role="group" aria-labelledby="reacciones-titulo"><p class="ceja" id="reacciones-titulo">¿Cómo te dejó esta lectura?</p><div class="reacciones-botones">'+buttons+'</div><p class="reacciones-nota">Se guardan solo en este navegador. No hay conteos compartidos.</p></div>'
def footer_markup(options,reactions):
 extra=reactions_markup() if reactions else ''
 # Sin pie del autor no hay pie: ni marca ni título repetidos. Las reacciones locales quedan solas.
 if options is None:return extra
 author=''.join(['<p class="pie-autor">'+escape(options['author'])+'</p>' if options['author'] else '','<p class="pie-nota">'+escape(options['note'])+'</p>' if options['note'] else ''])
 if options['links']:author+='<nav class="pie-enlaces" aria-label="'+escape('Enlaces de '+options['author'] if options['author'] else 'Enlaces del documento',quote=True)+'">'+''.join('<span class="pie-enlace"><a href="'+escape(href,quote=True)+'" rel="noopener noreferrer">'+escape(label)+'</a>'+(' <span class="pie-detalle">'+escape(detail)+'</span>' if detail else '')+'</span>' for label,href,detail in options['links'])+'</nav>'
 return '<footer class="pie pie-documento">'+('<div class="pie-autoria">'+author+'</div>' if author else '')+extra+('<p class="pie-plataforma">Hecho con Margen</p>' if options['platform'] else '')+'</footer>'

def build(title,pages,description='',brand='Margen',theme=None,style=None,document_id=None,mode=None,marca=None,project=None,format=None,theme_policy=None,date=None,footer=None,reactions=False,look=None,estilo=None):
 look_spec,look_blobs=look or ({},{})
 if theme is None and look_spec.get('base'):theme=look_spec['base']
 # A starting style only fills what the author left open: explicit theme, typography, mode and look win.
 # Without one the document declares nothing and keeps the editorial base (docs/estilos.md).
 if estilo is not None:
  if estilo not in ESTILOS:raise ValueError('Estilo desconocido: '+str(estilo)+'. Usa '+', '.join(ESTILOS)+'.')
  preset=ESTILOS[estilo]
  if theme is None:theme=preset['tema']
  if style is None:style=preset['tipografia']
  if mode is None and preset['modo']:
   mode=preset['modo']
   if theme_policy is None:theme_policy='project'
 if document_id is not None and (not isinstance(document_id,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,120}',document_id)):raise ValueError('documento_id: 1–120 letras, números, guiones o subrayados.')
 if theme is not None or mode is not None:theme,mode=normalize(theme,mode)
 project=project or {};company=project.get('company',{});project_info=project.get('project',{})
 if marca is not None:company={'brand':marca} if marca not in ('bottifact','margen') else {}
 elif company:marca=company.get('brand','margen')
 brand_id=identity(marca,theme)
 if brand_id:brand=BRANDS[brand_id]['nombre']
 elif company.get('name'):brand=company['name']
 brand_markup=logo(brand_id,look_spec.get('logoSize')) if brand_id else company_logo(company,project['_root'],look_spec.get('logoSize')) if company.get('logo') else margen_mark() if brand=='Margen' else '<span>'+escape(brand)+'</span>'
 format=format or ('chapters' if len(pages)>1 else 'document')
 if format not in FORMATS or format=='document' and len(pages)>1:raise ValueError('Use chapters or presentation for multiple pages.')
 theme_policy=theme_policy or ('project' if project.get('company') or look_spec else 'reader')
 if theme_policy not in ('project','reader'):raise ValueError('Unknown theme policy.')
 if style is not None and style not in STYLES:raise ValueError('Estilo desconocido: '+str(style))
 if not isinstance(title,str) or not title.strip() or not isinstance(pages,list) or not pages:raise ValueError('Faltan título o páginas.')
 if not isinstance(description,str) or any(not isinstance(p,dict) or any(not isinstance(p.get(k),str) for k in ['id','titulo','html']) for p in pages):raise ValueError('Cada página requiere id, titulo y html de texto.')
 dates=document_dates(date);footer=footer_options(footer)
 if not isinstance(reactions,bool):raise ValueError('reactions: true o false.')
 if format=='presentation' and (footer or reactions):raise ValueError('Las presentaciones no llevan pie ni reacciones de artículo; usa la última diapositiva.')
 page_dates=[document_dates(p.get('date'),'pages['+str(i)+'].date') for i,p in enumerate(pages)]
 ids=[p['id'] for p in pages]
 if len(ids)!=len(set(ids)) or any(not re.fullmatch(r'[a-z][a-z0-9-]*',i) for i in ids):raise ValueError('IDs de página únicos: minúsculas, números y guiones.')
 for p in pages:
  for n in Document(p['html']).live:
   if n.tag in {'html','head','body','main','script','style','link','iframe'}:raise ValueError('El contenido sólo lleva bloques de la hoja; no '+n.tag+'.')
   if 'data-apariencia-menu' in n.attrs or 'data-revision' in n.attrs:raise ValueError('Apariencia y comentarios ya pertenecen a la base; no los dupliques.')
 multi=format in ('chapters','presentation');nodes=[n for p in pages for n in Document(p['html']).live];modules=modules_for(nodes,multi)
 if look_spec:modules=[m for m in ORDER if m in modules or m=='packages/core/components/brand.js']
 if format=='presentation':modules=[m for m in ORDER if m in modules or m=='packages/core/components/presentation.js']
 nav=''
 if multi:
  nav='<div class="navegacion-scroll" data-capitulos-scroll tabindex="0" role="region" aria-label="Capítulos, desplazables"><nav aria-label="Capítulos">'+('<span class="nav-separador" aria-hidden="true">/</span>'.join('<button type="button" data-ir="'+p['id']+'">'+escape(p['titulo'])+'</button>' for p in pages))+'</nav></div>'
 else:nav='<span class="procedencia">'+escape(project_info.get('name') or 'Documento para revisión')+'</span>'
 header='<a class="salto" href="#'+ids[0]+'">Saltar al contenido</a><header class="barra capitulos navegacion-editorial" id="nota-inicio"><a class="firma-editorial" aria-label="'+escape(brand,quote=True)+' · Inicio" title="'+escape(brand,quote=True)+'" href="#'+ids[0]+'">'+brand_markup+'</a>'+nav+appearance()+'</header>'
 pieces=[]
 for i,p in enumerate(pages):
  shown=page_dates[i] or (dates if i==0 else None)
  heading='<header class="cabecera"'+('' if multi else ' id="'+p['id']+'"')+'><h1>'+escape(p['titulo'] if multi else title)+'</h1>'+(date_markup(shown) if shown else '')+('<p class="bajada">'+escape(description)+'</p>' if i==0 and description else '')+'</header>'
  items=toc(p['html'])
  index='<nav class="indice" tabindex="0" aria-label="En esta página"><p class="ceja">En esta página</p><ol>'+''.join('<li><a href="#'+escape(id,quote=True)+'">'+escape(label)+'</a></li>' for id,label in items)+'</ol></nav>' if items else ''
  print_brand='<div class="presentation-print-brand" aria-hidden="true">'+brand_markup+'</div>' if format=='presentation' else ''
  block=print_brand+heading+index+p['html']
  if multi:block='<article class="pagina'+(' viva' if i==0 else '')+'" id="'+p['id']+'" data-pagina'+('' if i==0 else ' hidden')+'>'+block+'</article>'
  pieces.append(block)
 pag='<div class="paginacion" data-paginacion><button type="button" data-nav="prev"><span class="et">Anterior</span><span class="tit"></span></button><button type="button" data-nav="next"><span class="et">Siguiente</span><span class="tit"></span></button></div>' if multi else ''
 main='<main class="hoja lectura-guiada nota-estandar marcos-editoriales'+(' multipagina edicion' if multi else '')+'" data-lectura'+(' data-presentation' if format=='presentation' else '')+(' data-progreso-pagina data-historial data-enlaces-internos' if multi else '')+' lang="es">'+''.join(pieces)+pag+footer_markup(footer,reactions)+'</main>'
 ruler='<div class="regla regla-guiada" role="slider" tabindex="0" aria-orientation="horizontal" aria-label="Progreso de lectura" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><div class="ticks"></div><div class="cursor"></div><span class="val">0%</span></div>'
 files=['packages/core/styles/fonts.css','packages/core/styles/artifact.css',*modules]
 manifest={'version':VERSION,'paginas':ids,'modulos':modules,'fuentes':{f:hashlib.sha256((ROOT/f).read_text().encode('utf-8')).hexdigest() for f in files}}
 result='<title>'+escape(title)+'</title>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="nota-tikin-version" content="'+VERSION+'">\n'
 result+=margen_favicon()+'\n'
 result+='<meta name="nota-documento" content="'+(document_id or 'nota-'+hashlib.sha256(title.encode()).hexdigest()[:24])+'">\n'
 for name,value in [('margen-estilo',estilo),('nota-tema-inicial',theme),('nota-modo-inicial',mode),('nota-estilo-inicial',style),('margen-format',format),('margen-project-id',project_info.get('id')),('margen-project-name',project_info.get('name')),('margen-company',brand if brand!='Margen' else None),('margen-brand',brand_id),('margen-theme-policy',theme_policy)]:
  if value is not None:result+='<meta name="'+name+'" content="'+escape(str(value),quote=True)+'">\n'
 for file in files[:2]:result+='<style data-nota-fuente="'+file+'">\n'+(ROOT/file).read_text()+'\n</style>\n'
 look_style,look_data=looks.markup(look_spec,look_blobs,brand if brand!='Margen' else None) if look_spec else ('','')
 result+=look_style+look_data
 result+=header+main+ruler+revision()
 if multi:result+='<noscript><style data-nota-sin-js>'+NOSCRIPT+'</style><p>JavaScript está desactivado: se muestran todos los capítulos para lectura.</p></noscript>'
 for module in modules:result+='<script data-nota-modulo="'+module+'">\n'+(ROOT/module).read_text()+'\n</script>\n'
 result+='<script type="application/json" data-nota-manifiesto>'+json.dumps(manifest,ensure_ascii=False).replace('<','\\u003c')+'</script>'
 errors=validate(result)
 if errors:raise ValueError('\n'.join(errors))
 return result

def composition_warnings(html):
 """Flag authored prose and narrative tables that need a deliberate reading layout."""
 doc=Document(html);warnings=[]
 css=(ROOT/'packages/core/styles/artifact.css').read_text()
 known=set(re.findall(r'\.([A-Za-z_][A-Za-z0-9_-]*)',css))
 for table in (n for n in doc.live if n.tag=='table'):
  ancestors=[];parent=table.parent
  while parent:ancestors.append(parent);parent=parent.parent
  if not any('hoja' in n.classes for n in ancestors):continue
  if any('data-presentation' in n.attrs or n.attrs.get('data-ritmo')=='propio' or 'data-visor' in n.attrs or 'data-explorador' in n.attrs for n in [table,*ancestors]):continue
  confined=False
  cells=[n for n in table.descendants() if n.tag in {'td','th'}]
  caption=next((n.text().strip() for n in table.children if n.tag=='caption'),'table')
  label=table.attrs.get('id') or caption[:100]
  # Tables that belong to a component (chart alternatives, heatmaps, disclosures) own their layout.
  authored=not any(n.tag in {'details','template'} or n.classes & {'nota-grafica','grafica-caja','tabla-calor','datos'} or 'data-grafica' in n.attrs for n in [table,*ancestors])
  if authored:
   rows=[n for n in table.descendants() if n.tag=='tr']
   columns=max((sum(int(c.attrs.get('colspan') or 1) if str(c.attrs.get('colspan') or 1).isdigit() else 1 for c in row.children if c.tag in {'th','td'}) for row in rows),default=0)
   if not any('tabla-caja' in n.classes for n in ancestors):
    warnings.append(label+': table has no named local scroller; wrap it in .tabla-caja with tabindex="0", role="region" and an accessible label.')
   confined=columns>=3 and not any(n.classes & {'ancho','amplio'} and layout_boundary(n.parent) for n in ancestors)
   if confined:
    warnings.append(label+': '+str(columns)+' columns are confined to the prose measure; place a .ancho/.amplio figure beside the prose block, directly in .hoja/.pagina.')
  if not any(len(' '.join(n.text().split()))>=180 for n in cells):continue
  if any('densa' in n.classes for n in [table,*ancestors]):
   warnings.append(label+': narrative table cells use dense spacing; remove "densa" and give definitions room to wrap. Verify the longest cell at 390px and desktop.')
  if not confined and not any(n.classes & {'ancho','amplio'} for n in ancestors):
   warnings.append(label+': narrative table has no wide evidence wrapper; place it in .ancho or .amplio beside prose, or explicitly own its layout with data-ritmo="propio".')
 for node in doc.live:
  if node.tag not in {'section','article','div'} or not node.classes:continue
  ancestors=[];parent=node
  while parent:ancestors.append(parent);parent=parent.parent
  if not any('hoja' in n.classes for n in ancestors):continue
  if any('data-presentation' in n.attrs or 'data-visor' in n.attrs or 'data-explorador' in n.attrs or n.attrs.get('data-ritmo')=='propio' or n.tag in {'nav','form','dialog','table','pre'} for n in ancestors):continue
  if 'prosa' in node.classes or node.classes & (known-{'ancho','amplio'}):continue
  if node.classes <= {'ancho','amplio'}:continue
  if any(a.tag in {'h1','h2','h3','h4','h5','h6'} and b.tag in {'p','ul','ol','dl','blockquote'} for a,b in zip(node.children,node.children[1:])):
   warnings.append((node.attrs.get('id') or node.tag+'.'+'.'.join(sorted(node.classes)))+': custom prose wrapper has no canonical rhythm; add class="prosa" or data-ritmo="propio" for an intentionally custom layout. Check heading spacing in a browser.')
 return list(dict.fromkeys(warnings))

def layout_boundary(node):
 if node is None:return False
 if node.classes & {'hoja','pagina'}:return True
 if node.tag!='article' or 'class' in node.attrs or 'style' in node.attrs or not node.parent or not node.parent.classes & {'hoja','pagina'}:return False
 parent=node
 while parent:
  if 'data-presentation' in parent.attrs or parent.attrs.get('data-ritmo')=='propio':return False
  parent=parent.parent
 return True

def validate(html):
 doc=Document(html);nodes=doc.live;errors=[]
 def require(condition,message):
  if not condition:errors.append(message)
 def has(attr):return [n for n in nodes if attr in n.attrs]
 def classes(cls):return [n for n in nodes if cls in n.classes]
 require(html.startswith('<title>') and '<meta charset="utf-8">' in html[:1024],'Faltan título o charset temprano.')
 require(not any(n.tag in {'html','head','body','iframe'} for n in nodes),'El artefacto debe ser un fragmento sin iframe.')
 for name,allowed in [('margen-format',FORMATS),('margen-theme-policy',('project','reader')),('nota-tema-inicial',FAMILIES),('nota-modo-inicial',MODES),('nota-estilo-inicial',STYLES),('margen-estilo',tuple(ESTILOS))]:
  settings=[n for n in nodes if n.tag=='meta' and n.attrs.get('name')==name]
  require(len(settings)<=1 and all(n.attrs.get('content') in allowed for n in settings),'Preferencia inicial inválida: '+name)
 ids=[n.attrs['id'] for n in nodes if n.attrs.get('id')];require(len(ids)==len(set(ids)),'Hay IDs duplicados.')
 menus=has('data-apariencia-menu');require(len(menus)==1 and 'orbita' in menus[0].classes,'Debe existir una sola llave circular sol/luna de Apariencia.')
 if menus:
  children=menus[0].descendants()
  require(set(FAMILIES)=={n.attrs.get('value') for n in children if 'data-elegir-tema' in n.attrs},'Apariencia debe ofrecer todas las familias.')
  require(set(MODES)=={n.attrs.get('value') for n in children if 'data-elegir-modo' in n.attrs},'Apariencia debe ofrecer Claro, Oscuro y Sistema por separado.')
  require(all(any(c in n.classes for n in children) for c in ['icono-sol','icono-luna','paleta-mini']),'Faltan iconos sol/luna o muestras de color.')
 require(set(STYLES)<={n.attrs.get('value') for n in has('data-elegir-estilo')},'Apariencia debe ofrecer las seis combinaciones tipográficas.')
 require({n.attrs.get('data-preferencia-tab') for n in has('data-preferencia-tab')}=={'temas','letras','sonido'},'Apariencia necesita pestañas Temas, Letras y Sonido.')
 for attr in ['data-buscar-tema','data-familia-tema','data-temas-resultados']:
  require(bool(has(attr)),'Falta exploración de temas: '+attr)
 for attr in ['data-audio-global','data-audio-prueba','data-audio-volumen','data-audio-estado','data-comodidad','data-papel-tramado']:
  require(bool(has(attr)),'Falta el control estándar '+attr+'.')
 require(all(n.attrs.get('aria-pressed')=='false' for n in has('data-audio-global')),'El sonido empieza apagado; el lector lo activa si quiere.')
 require(len(has('data-revision'))==1,'Falta el montaje único de comentarios flotantes.')
 for attr in ['data-revision-editor','data-revision-panel','data-revision-texto','data-revision-contexto','data-revision-notas','data-revision-prompt','data-revision-estado','data-revision-modo','data-revision-lista','data-revision-guardar','data-revision-cancelar','data-revision-cerrar']:
  require(len(has(attr))==1,'Falta o se duplica '+attr+'.')
 mains=[n for n in nodes if n.tag=='main'];require(len(mains)==1 and {'hoja','lectura-guiada','nota-estandar','marcos-editoriales'}<=mains[0].classes,'Falta la hoja estándar con lectura guiada.')
 multi=bool(mains and 'multipagina' in mains[0].classes)
 formats=[n.attrs.get('content') for n in nodes if n.tag=='meta' and n.attrs.get('name')=='margen-format']
 if formats:require(bool(has('data-presentation'))==(formats[0]=='presentation'),'Presentation format and runtime marker must agree.')
 require(len(classes('regla-guiada'))==1,'Falta la regla de lectura.')
 for page in (classes('pagina') if multi else mains):
  headings=[n for n in page.descendants() if n.tag=='h2' and not n.has_ancestor('template')]
  indices=[n for n in page.children if 'indice' in n.classes]
  require(len(indices)==int(bool(headings)),'Índice ausente o duplicado en '+page.attrs.get('id','hoja')+'.')
  if headings and indices:
   anchors=[]
   for heading in headings:
    node=heading
    while node and not node.attrs.get('id'):node=node.parent
    if node:anchors.append('#'+node.attrs['id'])
   require([n.attrs.get('href') for n in indices[0].descendants() if n.tag=='a']==anchors,'El índice no corresponde a los h2 de '+page.attrs.get('id','hoja')+'.')
 for n in nodes:
  if n.attrs.get('href','').startswith('#'):require(n.attrs['href'][1:] in ids,'Enlace sin destino: '+n.attrs['href'])
  for attr in ['aria-controls','aria-labelledby','aria-describedby','data-copiar','data-ir','data-actividad-tabla']:
   if n.attrs.get(attr):require(all(x in ids for x in n.attrs[attr].split()),'Referencia sin destino: '+n.attrs[attr])
  if n.classes & {'ancho','amplio'}:require(layout_boundary(n.parent),'Figura ancha fuera de la rejilla: '+n.attrs.get('id',n.tag))
  if n.classes & {'tabla-caja','grafica-caja','diagrama-caja','escena-caja','escritura-caja','visor-caja','apariencia-panel','navegacion-scroll','galeria-pista'} or n.tag=='pre':require(n.attrs.get('tabindex')=='0' and bool(n.attrs.get('aria-label') or n.attrs.get('aria-labelledby')),'Desplazamiento sin foco o nombre: '+n.tag)
  require(not any(a.lower().startswith('on') for a in n.attrs),'Manejador inline fuera de los módulos: '+n.tag)
  if n.tag=='img':require(n.attrs.get('src','').startswith('data:') and 'alt' in n.attrs,'Imagen externa o sin alternativa.')
  for attr in ['href','src','style']:
   value=n.attrs.get(attr) or '';require(not re.search(r'javascript:|@import|url\(\s*[\'"]?https?:',value,re.I),'Recurso o código fuera del contrato: '+attr)
  if n.tag=='link':require(n.attrs.get('rel')=='icon' and n.attrs.get('type')=='image/svg+xml' and n.attrs.get('href','').startswith('data:image/svg+xml;base64,'),'El estilo y las fuentes deben estar incrustados; el favicon debe ser un SVG incrustado.')
 scripts=[n for n in nodes if n.tag=='script' and n.attrs.get('type')!='application/json'];module_nodes=[n for n in scripts if 'data-nota-modulo' in n.attrs]
 names=[n.attrs['data-nota-modulo'] for n in module_nodes];required=modules_for(nodes,multi)
 require(len(names)==len(set(names)),'Hay módulos duplicados.')
 require(set(required)<=set(names),'Faltan módulos: '+', '.join(sorted(set(required)-set(names))))
 require(names==[m for m in ORDER if m in names],'Orden de módulos incorrecto.')
 for n in module_nodes:
  name=n.attrs['data-nota-modulo'];require(name in ORDER,'Módulo desconocido: '+name)
  if name in ORDER:require(n.text().strip()==(ROOT/name).read_text().strip(),'Módulo modificado o desactualizado: '+name)
 for n in scripts:
  require('data-nota-modulo' in n.attrs or n.attrs.get('src')==THREE,'Script sin módulo estándar.')
 # globe/scene/fleet request pinned Three themselves when shown; older documents may still carry the tag once.
 external=[n.attrs['src'] for n in scripts if n.attrs.get('src')];require(external==[] or external==[THREE] and any(m in names for m in ['packages/core/components/globe.js','packages/core/components/scene.js']),'Three debe estar fijado e incluido una sola vez si hace falta.')
 fallbacks=[n for n in nodes if 'data-nota-sin-js' in n.attrs]
 require(len(fallbacks)==int(multi) and all(n.has_ancestor('noscript') and n.text()==NOSCRIPT for n in fallbacks),'Falta la lectura multipágina sin JavaScript.')
 looks_data=[n for n in nodes if n.tag=='script' and n.attrs.get('type')=='application/json' and 'data-margen-marca' in n.attrs]
 look_styles=[n for n in nodes if n.tag=='style' and 'data-margen-marca' in n.attrs]
 require(len(looks_data)<=1 and len(look_styles)==len(looks_data),'La personalización lleva un solo <style data-margen-marca> y su especificación.')
 if len(looks_data)==1 and len(look_styles)==1:errors.extend(looks.verify(looks_data[0].text(),look_styles[0].text()))
 styles=[n for n in nodes if n.tag=='style' and 'data-nota-sin-js' not in n.attrs and 'data-margen-marca' not in n.attrs];require(len(styles)==2,'Debe haber dos fuentes CSS canónicas: packages/core/styles/fonts.css y packages/core/styles/artifact.css.')
 for name in ['packages/core/styles/fonts.css','packages/core/styles/artifact.css']:
  found=[n for n in styles if n.attrs.get('data-nota-fuente')==name];require(len(found)==1 and found[0].text().strip()==(ROOT/name).read_text().strip(),'CSS ausente, modificado o desactualizado: '+name)
 manifests=has('data-nota-manifiesto');require(len(manifests)==1,'Falta manifiesto de versión y fuentes.')
 if len(manifests)==1:
  try:
   m=json.loads(manifests[0].text());require(m.get('version')==VERSION and m.get('modulos')==names,'Manifiesto incompatible con los módulos.')
   for name in ['packages/core/styles/fonts.css','packages/core/styles/artifact.css',*names]:
    if name in ['packages/core/styles/fonts.css','packages/core/styles/artifact.css',*ORDER]:require(m.get('fuentes',{}).get(name)==hashlib.sha256((ROOT/name).read_text().encode('utf-8')).hexdigest(),'Hash desactualizado: '+name)
  except (ValueError,TypeError,AttributeError):errors.append('Manifiesto inválido.')
 return list(dict.fromkeys(errors))
