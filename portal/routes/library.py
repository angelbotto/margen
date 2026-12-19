"""Biblioteca: listado, búsqueda, filtros y grafo de artefactos; enlaces externos."""
import time
import uuid
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request

from portal.context_graph import network as context_network
from portal.core import permissions, role, snapshot, threads
from portal.domain_access import IDENTITY_GRANTS_CTE, explicit_role, identity_bindings
from portal.knowledge import connections, enrich
from portal.search import match_query, normalized, window
from portal.workflows import metadata


def router(ctx):
    router = APIRouter()
    store, account, clean, payload, is_admin = ctx.store, ctx.account, ctx.clean, ctx.payload, ctx.is_admin
    @router.get('/api/artifacts')
    def artifacts(request: Request):
        u = account(request);view = request.query_params.get('view');public = view == 'public'
        params=request.query_params;query=clean(params.get('q',''),300,True)
        with store.db() as db:
            has_bookmarks=db.execute('SELECT 1 FROM bookmarks WHERE (owner=? OR ?) AND id NOT IN (SELECT bookmark FROM bookmark_migrations) LIMIT 1',(u['id'],is_admin(u))).fetchone()
            if not has_bookmarks:
                from portal.library_query import query as library_query
                try: result=library_query(db,u,params,is_admin)
                except (ValueError,TypeError,KeyError,UnicodeError):raise HTTPException(422,'Búsqueda o cursor inválido.') from None
                if params.get('graph')=='1':
                    nodes=result['artifacts'][:120]
                    return {'nodes':nodes,'edges':connections(nodes),'total':result['total'],'truncated':result['total']>len(nodes),'network':context_network(db,nodes,u)}
                return result
            rows = []
            bindings = {**identity_bindings(u), "uid": u['id'], "admin": int(is_admin(u))}
            for a in db.execute("WITH " + IDENTITY_GRANTS_CTE + """
                SELECT a.* FROM artifacts a LEFT JOIN identity_grants g ON g.artifact=a.id
                WHERE a.owner=:uid OR :admin OR a.visibility IN ('public','unlisted') OR g.role IS NOT NULL
                ORDER BY a.updated DESC""", bindings):
                r = role(db,a,u)
                explicit = explicit_role(db, a['id'], u)
                in_view = (view not in ('mine','archived') or a['owner']==u['id']) and (view!='shared' or (a['owner']!=u['id'] and explicit))
                if permissions(db,a,u)['read'] and ((public and a['visibility']=='public') or (not public and r and in_view)):
                    p = permissions(db,a,u)
                    notes = threads(snapshot(db,a,u)['events']) if p['review'] else []
                    meta=metadata(db,a['id'])
                    if not params.get('document_id') and bool(meta['archived']) != (view=='archived'):continue
                    drafts=db.execute("SELECT count(*) FROM versions v JOIN version_meta m ON m.version=v.id WHERE v.artifact=? AND m.state='draft'",(a['id'],)).fetchone()[0] if p['edit'] else 0
                    owner=db.execute('SELECT name,email FROM users WHERE id=?',(a['owner'],)).fetchone()
                    rows.append({**dict(a),**meta,**enrich(db,a,u),'owner_name':owner['name'],'owner_email':owner['email'] if is_admin(u) or a['owner']==u['id'] else None,'drafts':drafts,'permissions':p,'open_comments':sum(not n['resolved'] for n in notes)})
            if u and not public and view!='shared':
                for b in db.execute('SELECT * FROM bookmarks WHERE (owner=? OR ?) AND id NOT IN (SELECT bookmark FROM bookmark_migrations) ORDER BY created DESC',(u['id'],is_admin(u))):
                    if view in ('mine','archived') and b['owner']!=u['id']:continue
                    rows.append({**dict(b),'external':True,'category':'Enlaces','visibility':'external','updated':b['created'],'open_comments':0,'permissions':{'read':True,'review':False,'comment':False,'edit':False,'manage':False,'role':'owner'}})
            summary={'total':len(rows),'open_comments':sum(a['open_comments'] for a in rows),'shared':sum(a['visibility'] not in ('private','external') for a in rows)}
            spaces=sorted({a['space'] for a in rows})
            agents=sorted({a.get('source',{}).get('agent','') for a in rows}-{''})
            collections=sorted({v for a in rows for v in a.get('collections',[])})
            tags=sorted({v for a in rows for v in a.get('tags',[])+a.get('auto_tags',[])})
            rows=[a for a in rows if (not params.get('collection') or params['collection'] in a.get('collections',[])) and (not params.get('tag') or params['tag'] in a.get('tags',[])+a.get('auto_tags',[]))]
            categories=sorted({a.get('category','Sin clasificar') for a in rows})
            if params.get('category'):rows=[a for a in rows if a.get('category')==params['category']]
            if query:
                expression=match_query(query)
                hits={r['artifact']:{'excerpt':r['excerpt'],'rank':r['rank']} for r in db.execute("SELECT artifact,bm25(artifact_fts,0,0,8,3,1) AS rank,snippet(artifact_fts,4,'','',' … ',26) AS excerpt FROM artifact_fts WHERE artifact_fts MATCH ?",(expression,))} if expression else {}
                words=normalized(query).split()
                def metadata_match(a):
                    value=normalized(' '.join(a.get('tags',[])+a.get('auto_tags',[])+a.get('collections',[])+[a.get('category',''),a['title'],a['space']]+list(a.get('source',{}).values())))
                    return all(w in value for w in words)
                rows=[{**a,**hits.get(a['id'],{'excerpt':'','rank':0})} for a in rows if a['id'] in hits or metadata_match(a)]
            rows=[a for a in rows if (not params.get('space') or a['space']==params['space']) and (not params.get('access') or a['visibility']==params['access'] or (params['access']=='shared' and a['visibility'] not in ('private','external')))]
            if params.get('agent'):rows=[a for a in rows if a.get('source',{}).get('agent','').casefold()==params['agent'].casefold()]
            if params.get('review')=='pending':rows=[a for a in rows if a['open_comments']>0]
            if params.get('review')=='clear':rows=[a for a in rows if a['open_comments']==0]
            if params.get('review')=='drafts':rows=[a for a in rows if a.get('drafts',0)>0]
            if params.get('document_id'):rows=[a for a in rows if a.get('document_id')==params['document_id']]
            from portal.table_query import parse as parse_filters, filter_rows
            try:rows=filter_rows(rows,parse_filters(params.get('filters')))
            except (ValueError,TypeError,KeyError):raise HTTPException(422,'Filtros inválidos.') from None
            total=len(rows)
            if params.get('graph')=='1':
                rows=[a for a in rows if not a.get('external')]
                total=len(rows)
                nodes=sorted(rows,key=lambda a:(-a['updated'],a['id']))[:120]
                return {'nodes':nodes,'edges':connections(nodes),'total':total,'truncated':total>len(nodes),'network':context_network(db,nodes,u)}
            try:rows,cursor=window(rows,params)
            except (ValueError,TypeError,KeyError,UnicodeError):raise HTTPException(422,'Búsqueda o cursor inválido.') from None
            return {'artifacts':rows,'total':total,'next_cursor':cursor,'summary':summary,'spaces':spaces,'collections':collections,'tags':tags,'categories':categories,'agents':agents}

    @router.post('/api/bookmarks')
    async def bookmark(request: Request):
        u=account(request);body=await payload(request);url=clean(body.get('url'),2000);parsed=urlsplit(url)
        if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password: raise HTTPException(422,'Usa un enlace HTTPS sin credenciales.')
        title=clean(body.get('title'),200);space=clean(body.get('space','Sitio anterior'),60)
        with store.db() as db:
            found=db.execute('SELECT id FROM bookmarks WHERE owner=? AND url=?',(u['id'],url)).fetchone()
            if found:return {'id':found['id'],'url':url}
            if db.execute('SELECT count(*) FROM bookmarks WHERE owner=?',(u['id'],)).fetchone()[0]>=500:raise HTTPException(409,'Máximo 500 enlaces.')
            bid='link-'+uuid.uuid4().hex
            db.execute('INSERT INTO bookmarks VALUES(?,?,?,?,?,?)',(bid,u['id'],title,url,space,int(time.time())))
        return {'id':bid,'url':url}

    return router
