#!/usr/bin/env python3
"""Compone una o varias páginas con los controles obligatorios. Sin instalaciones ni red."""
import argparse,json
from pathlib import Path
from contract_artifact import build,THEMES,STYLES,MODES,ESTILOS,DEFAULT_ESTILO,composition_warnings
import re
from brands import BRANDS
from project_profile import resolve, FORMATS, validate_profile
import look as looks

def split_estilo(value):
 """`estilo` names a starting style; older calls used it for a typography preset, which still works."""
 if value is None or value in ESTILOS:return value,None
 if value in STYLES:return None,value
 raise ValueError('Estilo desconocido: '+str(value)+'. Usa '+', '.join(ESTILOS)+'.')

def previous_estilo(path):
 """Regenerating over an existing Margen artifact keeps its look: no declared style means the editorial base."""
 try:head=path.read_text(errors='ignore')[:8192]
 except OSError:return False,None
 if 'name="nota-tikin-version"' not in head:return False,None
 found=re.search(r'<meta name="margen-estilo" content="([a-z]+)">',head)
 return True,(found[1] if found and found[1] in ESTILOS else None)

def combine(sources):
 """Project look, then document config, then --look; later values win per key and per font role."""
 spec,blobs={},{}
 for value,base in sources:
  if not value:continue
  current,current_blobs=looks.load(value,base or Path('.'))
  fonts={**spec.get('fonts',{}),**current.get('fonts',{})}
  for role in current.get('fonts',{}):blobs.pop(role,None)
  blobs.update(current_blobs);spec.update(current)
  if fonts:spec['fonts']=fonts
 return (spec,blobs) if len(spec)>1 else None

def main():
 p=argparse.ArgumentParser(description=__doc__);group=p.add_mutually_exclusive_group(required=True);group.add_argument('--content','--contenido',dest='contenido',type=Path);group.add_argument('--config',type=Path)
 p.add_argument('--theme','--tema',dest='tema',choices=THEMES);p.add_argument('--mode','--modo',dest='modo',choices=MODES);p.add_argument('--typography','--tipografia',dest='tipografia',choices=STYLES);p.add_argument('--style','--estilo',dest='estilo',choices=[*ESTILOS,*[x for x in STYLES if x not in ESTILOS]],help='Starting style: '+', '.join(ESTILOS)+' (default '+DEFAULT_ESTILO+'). Typography names are still accepted here for older calls.')
 p.add_argument('--brand','--marca',dest='marca',choices=[*BRANDS,'bottifact','margen'],help='Identidad y logo del documento; por defecto se infiere de un tema de marca.')
 p.add_argument('--project-root',type=Path,help='Discover .margen.json or an exact Git remote identity here. Defaults to the content/config directory.')
 p.add_argument('--project-profile',type=Path,help='Explicit project profile, with local logo paths relative to it.')
 p.add_argument('--no-project',action='store_true',help='Disable project discovery.')
 p.add_argument('--format',choices=FORMATS,help='Document, chapters or presentation; default follows page count.')
 p.add_argument('--look',type=Path,help='Brand/look file (palette, fonts, radius, density, logo size) that overrides the project look.')
 p.add_argument('--theme-policy',choices=['project','reader'],help='Project defaults or saved reader appearance.')
 p.add_argument('--date','--fecha',dest='fecha',help='Explicit publication date, YYYY-MM-DD. Never inferred.');p.add_argument('--document-id','--documento-id',dest='documento_id');p.add_argument('--title','--titulo',dest='titulo');p.add_argument('--description','--descripcion',dest='descripcion',default='');p.add_argument('--output','--salida',dest='salida',required=True,type=Path);args=p.parse_args()
 try:
  config={}
  if args.config:
   config=json.loads(args.config.read_text());title=config.get('title',config.get('titulo'));description=config.get('description',config.get('descripcion',''));page_configs=config.get('pages',config.get('paginas',[]));pages=[{**page,'titulo':page.get('title',page.get('titulo')),'html':(args.config.parent/page.get('content',page.get('contenido'))).read_text()} for page in page_configs]
  else:
   if not args.titulo:p.error('--titulo es obligatorio con --contenido')
   title=args.titulo;description=args.descripcion;pages=[{'id':'contenido','titulo':title,'html':args.contenido.read_text()}]
  sources=([args.config]+[args.config.parent/page.get('content',page.get('contenido')) for page in page_configs]) if args.config else [args.contenido]
  if args.salida.resolve() in [path.resolve() for path in sources]:raise ValueError('La salida no puede sobrescribir las fuentes de contenido.')
  if args.no_project and (args.project_profile or args.project_root):raise ValueError('--no-project cannot be combined with a project root/profile.')
  project={} if args.no_project else resolve(args.project_root or (args.config or args.contenido).resolve().parent,args.project_profile)
  if config.get('company') is not None:
   validate_profile({'version':1,'company':config['company']})
   project={**project,'company':config['company'],'_root':args.config.parent.resolve()}
  look=combine([(project.get('look'),project.get('_root')),(config.get('look'),args.config.parent if args.config else None),(str(args.look.resolve()) if args.look else None,Path('.'))])
  prefs=project.get('preferences',{})
  cli_estilo,cli_typography=split_estilo(args.estilo)
  config_estilo,config_typography=split_estilo(config.get('estilo'))
  estilo=cli_estilo or config_estilo or project.get('estilo')
  if estilo is None:
   existing,kept=previous_estilo(args.salida) if args.salida.exists() else (False,None)
   if existing:
    estilo=kept
    if kept is None:print('ESTILO: '+str(args.salida)+' ya existía sin estilo declarado; conserva la base editorial. Usa --estilo '+DEFAULT_ESTILO+' para cambiarlo.')
   else:estilo=DEFAULT_ESTILO
  typography=args.tipografia or cli_typography
  def option(cli,key,legacy=None):return cli if cli is not None else config.get(key,config.get(legacy)) if key in config or legacy in config else prefs.get(key)
  result=build(title,pages,description,mode=option(args.modo,'mode','modo'),theme=option(args.tema,'theme','tema'),style=typography if typography is not None else config['typography'] if 'typography' in config else config_typography if config_typography is not None else prefs.get('typography'),document_id=option(args.documento_id,'document_id','documento_id'),marca=option(args.marca,'brand','marca'),project=project,format=option(args.format,'format'),theme_policy=option(args.theme_policy,'themePolicy'),date=args.fecha if args.fecha is not None else config.get('date',config.get('fecha')),footer=config.get('footer',config.get('pie')),reactions=config.get('reactions',config.get('reacciones',False)),look=look,estilo=estilo)

  for warning in composition_warnings(result):print('COMPOSITION: '+warning)
  args.salida.parent.mkdir(parents=True,exist_ok=True);args.salida.write_text(result)
  print(str(args.salida)+': base estándar verificada; '+str(len(pages))+' página(s). Probar a 320/390 px y en navegador antes de compartir.')
 except (ValueError,KeyError,TypeError,OSError) as error:p.exit(1,str(error)+'\n')
if __name__=='__main__':main()
