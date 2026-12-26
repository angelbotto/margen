"""Comentarios y notas: instantánea de la revisión y eventos de hilos."""
import json
import time

from fastapi import APIRouter, HTTPException, Request

from portal.channel_hooks import enqueue_comment
from portal.core import ID, digest
from portal.domain_access import on_record
from portal.keys import ACCESS
from portal.review_identity import identity_text
from portal.workflows import enqueue, version_state


def router(ctx):
    router = APIRouter()
    store, origin, who, payload, clean = ctx.store, ctx.origin, ctx.who, ctx.payload, ctx.clean
    artifact_for, permissions, snapshot = ctx.artifact_for, ctx.permissions, ctx.snapshot
    @router.get('/api/artifacts/{aid}/review')
    def review(aid: str, request: Request):
        u = who(request)
        with store.db(read=True) as db:
            a = artifact_for(db,aid,u);p = permissions(db,a,u)
            return {'snapshot':snapshot(db,a,u),'people':mentionable(db,a,u,p),
                    'permissions':p,'author':u['name'] if u else '', 'actor':u['id'] if u else '', 'verified':bool(u and u['verified']),'artifact':{'id':aid,'title':a['title'],'url':origin+'/a/'+aid,'version':a['current_version']}}

    def mentionable(db,a,u,p):
        # Verified collaborators who can read the review; @email notifies them.
        if not (u and u['verified'] and p['comment']) or u.get('access'):return []  # una llave limitada no ve correos
        rows=db.execute("""SELECT * FROM users WHERE verified=1 AND id!=? AND (id=? OR lower(email) IN (SELECT lower(email) FROM grants WHERE artifact=?)
                           OR id IN (SELECT DISTINCT actor FROM events WHERE artifact=?))""",(u['id'],a['owner'],a['id'],a['id'])).fetchall()
        people=[{'name':r['name'],'email':r['email']} for r in rows if r['email'] and permissions(db,a,on_record(dict(r)))['review']]
        return sorted(people,key=lambda x:x['name'].lower())[:50]

    @router.post('/api/artifacts/{aid}/review')
    async def add_review(aid: str, request: Request):
        u = who(request)
        if not u: raise HTTPException(401,'Indica tu nombre o inicia sesión para comentar.')
        body = await payload(request);kind = body.get('kind');event_id = clean(body.get('id'),80);version = clean(body.get('version'),120)
        if not ID.fullmatch(event_id) or kind not in ['create','reply','edit','resolve','assign','delete']: raise HTTPException(422,'Comentario inválido.')
        if 'key' in body: raise HTTPException(422,'La llave la anota el portal.')
        # El hilo se lee una sola vez y ese valor sirve para todo lo que sigue.
        thread = event_id if kind=='create' else clean(body.get('thread'),80)
        request_hash = digest(json.dumps(body,sort_keys=True,separators=(',',':')))
        with store.db() as db:
            a = artifact_for(db,aid,u);p = permissions(db,a,u)
            personal=body.get('entry_type')=='note'
            if kind!='create':
                original=db.execute('SELECT event,actor FROM events WHERE id=? AND artifact=?',(thread,aid)).fetchone()
                personal=bool(original and json.loads(original['event']).get('entry_type')=='note')
                if personal and original['actor']!=u['id']:raise HTTPException(404,'Nota no disponible.')
            if u.get('access') and (personal or kind not in ACCESS[u['access']]['kinds']):raise HTTPException(403,'Esta llave no tiene permiso para eso.')
            if not (personal and u['verified']) and not p['comment']:raise HTTPException(404,'No puedes comentar en este documento.')
            old = db.execute('SELECT * FROM events WHERE id=?',(event_id,)).fetchone()
            if old:
                if old['artifact']!=aid or old['actor']!=u['id'] or old['request_hash']!=request_hash: raise HTTPException(409,'Identificador en conflicto.')
                return review(aid,request)
            if not db.execute('SELECT 1 FROM versions WHERE id=? AND artifact=?',(version,aid)).fetchone(): raise HTTPException(409,'Versión desconocida.')
            if version_state(db,version)=='draft' and not p['edit']:raise HTTPException(404,'Versión no disponible.')
            entries = snapshot(db,a,u)['events']
            if db.execute('SELECT count(*) FROM events WHERE artifact=?',(aid,)).fetchone()[0]>=2000: raise HTTPException(409,'Esta revisión alcanzó 2000 cambios. Exporta el historial.')
            if kind!='create':
                original = db.execute('SELECT actor,event FROM events WHERE artifact=? AND id=?',(aid,thread)).fetchone()
                if not original or json.loads(original['event'])['kind']!='create': raise HTTPException(404,'Hilo no disponible.')
                if kind in ['resolve','assign','delete'] and not (p['edit'] or personal): raise HTTPException(403,'Sólo el autor del documento y sus editores pueden gestionar hilos.')
                # Editar reescribe la voz del autor: ni el dueño ni sus editores pueden hacerlo por otra persona.
                if kind=='edit' and original['actor']!=u['id']: raise HTTPException(403,'Sólo puedes editar tus comentarios.')
            e = {'id':event_id,'thread':thread,'kind':kind,'author':u['name'],'time':max(int(time.time()*1000),max([x['time'] for x in entries],default=0)+1),
                 'version':version,'actor':u['id'],'verified':bool(u['verified'])}
            # Con qué llave se escribió; null si entró con su sesión web. Quien escribe no puede elegirlo.
            e['key']=u['key']
            # Con una llave de comentar escribe la persona, desde otra aplicación; no un agente suyo.
            if u.get('access'): e['via']=identity_text(clean(u['agent_label'],80),'Otra aplicación')
            elif u.get('agent'): e['agent']=identity_text(clean(u.get('agent_label') or 'Agente',80), 'Agente')
            if kind in ['create','reply','edit']: e['text'] = clean(body.get('text'),4000)
            if kind=='resolve':
                if not isinstance(body.get('resolved'),bool): raise HTTPException(422,'Estado inválido.')
                e['resolved']=body['resolved']
            if kind=='assign': e['assignee']=clean(body.get('assignee',''),80,True)
            if kind=='create':
                entry_type=body.get('entry_type','comment')
                if entry_type not in ('comment','note'):raise HTTPException(422,'Tipo inválido.')
                e['entry_type']=entry_type
                e['session']=clean(body.get('session',''),200,True)
                an=body.get('anchor',{})
                if not isinstance(an,dict): raise HTTPException(422,'Punto inválido.')
                anchor={k:clean(an.get(k,''),n,True) for k,n in [('reference',200),('tag',20),('text',4000),('quote',1200),('page',300),('section',300),('prefix',300),('suffix',300)]}
                for k in ['x','y']:
                    val=an.get(k)
                    if not isinstance(val,(int,float)) or isinstance(val,bool) or not 0<=val<=1: raise HTTPException(422,'Punto inválido.')
                    anchor[k]=val
                e['anchor']=anchor
            db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',(event_id,aid,version,u['id'],request_hash,json.dumps(e,separators=(',',':')),e['time']))
            enqueue(db,a,e,permissions)
            if not personal:enqueue_comment(db,a,e)
        return review(aid,request)

    return router
