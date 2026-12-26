"""Artefactos: publicar y versionar, renombrar, leer, formatos y permisos de acceso."""
import hashlib
import json
import os
import re
import time
import uuid
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Request

from portal.channel_hooks import enqueue as enqueue_channel
from portal import audience as audience_rules, companies
from portal.context_graph import cited_version_readable
from portal.domain_access import PERSON, access_revision, access_state, state_revision, parse_grants as parse_domain_grants
from portal.knowledge import enrich
from portal.search import index_document
from portal.workflows import metadata, provenance


async def publish(ctx, request, aid=None, body=None):
    store, origin, account, payload, clean, artifact_for = ctx.store, ctx.origin, ctx.account, ctx.payload, ctx.clean, ctx.artifact_for
    u = account(request);body = await payload(request) if body is None else body
    content = body.get('html')
    if not isinstance(content,str) or not content.strip() or len(content.encode()) > 20*1024*1024:
        raise HTTPException(422,'El HTML debe ocupar menos de 20 MB.')
    match = re.search(r'<meta\s+name=[\"\']nota-documento[\"\']\s+content=[\"\']([a-zA-Z0-9_-]{1,120})[\"\']',content)
    if not match: raise HTTPException(422,'Genera el archivo con Margen y un documento-id estable.')
    docid = match[1];title = clean(body.get('title'),200);space = clean(body.get('space','Personal'),60)
    from portal.formats import attachments as validate_attachments
    original_files=validate_attachments(body.get('attachments',[]))
    if aid and 'attachments' not in body:
        with store.db() as db:
            prior_artifact=artifact_for(db,aid,u,'edit')
            folder=store.files/'attachments'/prior_artifact['current_version']
            if folder.is_dir():original_files={f.name:f.read_bytes() for f in folder.iterdir() if f.is_file() and not f.is_symlink()}
    if original_files:
        digest=hashlib.sha256(b''.join(name.encode()+hashlib.sha256(blob).digest() for name,blob in sorted(original_files.items()))).hexdigest()
        content=re.sub(r'<!-- margen-originals:[a-f0-9]{64} -->','',content)+'<!-- margen-originals:'+digest+' -->'
    data = content.encode();sha = hashlib.sha256(data).hexdigest();version = uuid.uuid4().hex
    mode=body.get('mode','published')
    if mode not in ('draft','published'):raise HTTPException(422,'Estado de versión inválido.')
    source=provenance(body,clean)
    source.update(actor=u['id'],author=u['name'],kind='agent' if u.get('agent') else 'human-upload')
    visibility=body.get('visibility','private')
    if visibility not in ('private','unlisted','public'): raise HTTPException(422,'Visibilidad inválida.')
    if aid and 'visibility' in body: raise HTTPException(422,'Una revisión conserva los permisos. Cámbialos desde Compartir.')
    with store.db() as db:
        if aid:
            a = artifact_for(db,aid,u,'edit')
            if 'space' not in body:space=a['space']  # sin decirlo, una revisión no cambia de estante: en Personal dejaría de depender de la empresa
            managed=db.execute('SELECT 1 FROM editor_sources e JOIN versions v ON v.id=e.version WHERE v.artifact=? LIMIT 1',(aid,)).fetchone() or db.execute('SELECT 1 FROM editor_drafts WHERE artifact=?',(aid,)).fetchone()
            if (managed or 'expected_current' in body) and body.get('expected_current')!=a['current_version']:
                raise HTTPException(409,'Este documento tiene cambios del editor. Lee su fuente actual y envía expected_current con la versión base de tu propuesta.')
            if managed:source['base_version']=a['current_version']
            source['actor']=u['id'];source['author']=u['name'];source['kind']='agent' if u.get('agent') else 'human-upload'
            if db.execute('SELECT count(*) FROM versions WHERE artifact=?',(aid,)).fetchone()[0]>=200: raise HTTPException(409,'Máximo 200 versiones por documento.')
            visibility=a['visibility']
            if a['document_id'] != docid: raise HTTPException(409,'Esta revisión pertenece a otro documento-id.')
            if mode=='published' and a['owner']!=u['id']:
                if 'mode' in body:raise HTTPException(403,'Sólo el creador publica una versión compartida.')
                mode='draft'
            previous=db.execute("SELECT v.id,v.sha,m.title AS saved_title,m.space AS saved_space FROM versions v LEFT JOIN version_meta m ON m.version=v.id WHERE v.artifact=? AND COALESCE(m.state,'published')=? ORDER BY v.rowid DESC LIMIT 1",(aid,mode)).fetchone()
            if previous and previous['sha']==sha and (previous['saved_title'] or a['title'])==title and (previous['saved_space'] or a['space'])==space:
                return {'id':aid,'version':previous['id'],'url':origin+'/a/'+aid,'visibility':visibility,'state':mode,'preview_url':origin+'/a/'+aid+('?version='+previous['id'] if mode=='draft' else '')}
        else:
            if db.execute('SELECT count(*) FROM artifacts WHERE owner=?',(u['id'],)).fetchone()[0] >= int(os.environ.get('MARGEN_MAX_ARTIFACTS','10000')):
                raise HTTPException(409,'El espacio alcanzó el límite de documentos configurado.')
            aid = uuid.uuid4().hex
            db.execute('INSERT INTO artifacts(id,owner,title,space,document_id,updated,visibility) VALUES(?,?,?,?,?,?,?)',
                       (aid,u['id'],title,space,docid,int(time.time()),visibility))
            companies.published(db,request,aid)
        file = store.files/(sha+'.html')
        if not file.exists():
            temporary = store.files/(uuid.uuid4().hex+'.tmp');temporary.write_bytes(data);temporary.replace(file)
        for name,blob in original_files.items():
            folder=store.files/'attachments'/version;folder.mkdir(parents=True,exist_ok=True,mode=0o700);(folder/name).write_bytes(blob)
        db.execute('INSERT INTO versions VALUES(?,?,?,?)',(version,aid,sha,int(time.time())))
        db.execute('INSERT INTO version_meta VALUES(?,?,?,?,?)',(version,mode,title,space,json.dumps(source)))
        from portal.formats import describe
        db.execute('INSERT INTO version_formats VALUES(?,?)',(version,json.dumps(describe(content))))
        if mode=='published' or not db.execute('SELECT current_version FROM artifacts WHERE id=?',(aid,)).fetchone()[0]:
            db.execute('UPDATE artifacts SET title=?,space=?,current_version=?,updated=? WHERE id=?',(title,space,version,int(time.time()),aid))
            index_document(db,{'id':aid,'title':title,'space':space,'current_version':version},content)
        db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,?,?)',(u['id'],'publish',aid,int(time.time())))
        if mode=='published':enqueue_channel(db,aid,'version',version)
    return {'id':aid,'version':version,'url':origin+'/a/'+aid,'visibility':visibility,'state':mode,'preview_url':origin+'/a/'+aid+('?version='+version if mode=='draft' else '')}


def router(ctx):
    router = APIRouter()
    store, origin, who, account, payload, clean = ctx.store, ctx.origin, ctx.who, ctx.account, ctx.payload, ctx.clean
    artifact_for, permissions, EMAIL = ctx.artifact_for, ctx.permissions, ctx.email

    @router.post('/api/artifacts')
    async def create_artifact(request: Request): return await publish(ctx, request)

    @router.post('/api/artifacts/{aid}/versions')
    async def add_version(aid: str, request: Request): return await publish(ctx, request,aid)

    @router.patch('/api/artifacts/{aid}')
    async def rename_artifact(aid: str, request: Request):
        u=account(request);body=await payload(request)
        title=clean(body.get('title'),200);space=clean(body.get('space'),60)
        with store.db() as db:
            a=artifact_for(db,aid,u,'manage')
            if a['owner']!=u['id']:raise HTTPException(403,'Sólo el creador puede cambiar el nombre.')
            db.execute('UPDATE artifacts SET title=?,space=?,updated=? WHERE id=?',(title,space,int(time.time()),aid))
            db.execute('UPDATE artifact_fts SET title=?,space=? WHERE artifact=?',(title,space,aid))
            db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,?,?)',(u['id'],'rename',aid,int(time.time())))
        return {'id':aid,'title':title,'space':space,'url':origin+'/a/'+aid}

    @router.get('/api/formats')
    def formats():
        from portal.formats import CAPABILITIES
        return {'version':1,'formats':CAPABILITIES}

    @lru_cache(maxsize=4096)
    def appearance_of(sha):
        # Versions are content-addressed, so a sha's declared appearance never changes.
        from portal.reader_style import initial_appearance
        try:
            with open(store.files/(sha+'.html'),encoding='utf-8',errors='replace') as f:return initial_appearance(f.read(65536))
        except (OSError,TypeError):return None

    @router.get('/api/artifacts/{aid}')
    def artifact(aid: str, request: Request):
        u = who(request)
        with store.db(read=True) as db:
            a = artifact_for(db,aid,u);p = permissions(db,a,u)
            owner=bool(u and u['id']==a['owner']);audience=p['manage'] and u.get('access') in (None,'manage')  # las llaves de leer o comentar no ven con quién se comparte
            fmt=db.execute('SELECT capabilities FROM version_formats WHERE version=?',(a['current_version'],)).fetchone()
            # Each version declares its own first-paint mode; the reader backs whichever one it opens.
            versions=[{'id':v['id'],'created':v['created'],'state':v['state'],'source':v['source'] if owner else '{}','appearance':appearance_of(v['sha'])} for v in db.execute("SELECT v.id,v.sha,v.created,COALESCE(m.state,'published') AS state,m.source FROM versions v LEFT JOIN version_meta m ON m.version=v.id WHERE v.artifact=? ORDER BY v.rowid DESC",(aid,)) if cited_version_readable(db,a,v['id'],u,permissions)]
            sha=db.execute('SELECT sha FROM versions WHERE id=?',(a['current_version'],)).fetchone()
            return {**a,**metadata(db,aid),**enrich(db,a,u),'format':json.loads(fmt['capabilities']) if fmt else None,'appearance':appearance_of(sha['sha']) if sha else None,'permissions':p,'versions':versions,
                    'grants':[dict(g) for g in db.execute('SELECT email,role FROM grants WHERE artifact=?',(aid,))] if audience else [],
                    'access_revision':access_revision(db,a) if p['manage'] else None,
                    'domain_grants':[dict(g) for g in db.execute('SELECT domain,role FROM domain_grants WHERE artifact=? ORDER BY domain',(aid,))] if audience else []}

    @router.put('/api/artifacts/{aid}/access')
    async def access(aid: str, request: Request):
        # Personal tokens may manage their account's artifacts; the manage check
        # below still excludes readers, editors and assignment connectors.
        u = account(request);body = await payload(request)
        if u.get('access'): audience_rules.check_request(body)
        visibility = body.get('visibility');scope = body.get('comments','reviewers');guests = body.get('guests',False)
        if visibility not in ['private','invited','unlisted','public'] or scope not in ['reviewers','readers'] or not isinstance(guests,bool):
            raise HTTPException(422,'Configuración de acceso inválida.')
        grants = body.get('grants',[])
        if not isinstance(grants,list) or len(grants)>100: raise HTTPException(422,'Máximo 100 invitados.')
        try:
            domains = parse_domain_grants(body['domain_grants']) if 'domain_grants' in body else None
        except ValueError as error:
            raise HTTPException(422,str(error)) from None
        unique = {}
        for g in grants:
            if not isinstance(g,dict): raise HTTPException(422,'Invitado inválido.')
            email = clean(g.get('email'),254);r = g.get('role')
            # `persona:<sub>` nombra a alguien por su cuenta de Colmena; distingue mayúsculas, un correo no.
            if not PERSON.fullmatch(email):email = email.lower()
            if not (EMAIL.fullmatch(email) or PERSON.fullmatch(email)) or r not in ['viewer','commenter','editor']: raise HTTPException(422,'Invitado o permiso inválido.')
            unique[email] = r
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            a = artifact_for(db,aid,u,'manage')
            before = access_state(db,a)
            if 'expected_access' in body and body['expected_access'] != state_revision(before):
                raise HTTPException(409,'Los permisos cambiaron. Cierra y vuelve a abrir Compartir antes de guardar.')
            if u.get('access'):
                audience_rules.check_change(db,aid,u['key'],before,visibility,unique,domains)
                scope,guests = before['comments'],bool(before['guests'])
            # Privado significa sólo propietario, aunque antes tuviera invitados.
            db.execute('DELETE FROM grants WHERE artifact=?',(aid,))
            if visibility != 'private':
                db.executemany('INSERT INTO grants VALUES(?,?,?)',[(aid,e,r) for e,r in unique.items()])
            # Older clients omit domain_grants; preserve that audience unless explicitly private.
            if domains is not None or visibility == 'private':
                db.execute('DELETE FROM domain_grants WHERE artifact=?',(aid,))
                if visibility != 'private':
                    db.executemany('INSERT INTO domain_grants VALUES(?,?,?)',[(aid,d,r) for d,r in domains.items()])
            db.execute('UPDATE artifacts SET visibility=?,comments=?,guests=? WHERE id=?',(visibility,scope,int(guests),aid))
            audience_rules.record(db,u,aid,before,access_state(db,{'id':aid,'visibility':visibility,'comments':scope,'guests':int(guests)}))
            db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,?,?)',(u['id'],'access:'+visibility,aid,int(time.time())))
        return {'ok':True}

    return router
