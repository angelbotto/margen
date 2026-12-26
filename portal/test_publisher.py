import contextlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts import publish

class PublisherTests(unittest.TestCase):
 def test_cross_machine_document_identity_and_private_preferences(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);config=root/'portal.json';config.write_text(json.dumps({'server':'https://portal.test','token':'test-token','account':{'id':'owner','email':'owner@example.com'}}));config.chmod(0o600)
   source=root/'report.html';source.write_text('<meta name="nota-documento" content="stable-report"><p>Contenido</p>');aid='a'*32
   calls=[]
   def request(base,token,path,data=None,method=None):
    calls.append((path,data,method))
    if path=='/api/session':return {'user':{'id':'owner','verified':True}}
    if path.startswith('/api/artifacts?'):return {'artifacts':[{'id':aid,'owner':'owner','document_id':'stable-report'}]}
    return {'id':aid,'version':'version-2','url':base+'/a/'+aid,'visibility':'private'}
   argv=['publish.py','--config',str(config),'publicar','--archivo',str(source),'--titulo','Informe']
   with patch('sys.argv',argv),patch.object(publish,'request',side_effect=request),contextlib.redirect_stdout(io.StringIO()):publish.main()
   self.assertEqual(calls[-1][0],'/api/artifacts/'+aid+'/versions');self.assertNotIn('visibility',calls[-1][1]);self.assertNotIn('space',calls[-1][1]);self.assertEqual((root/'publications.json').stat().st_mode&0o077,0)
   with patch('sys.argv',['publish.py','--config',str(config),'preferencias','--publicar-al-crear','si']),patch.object(publish,'request',side_effect=request),contextlib.redirect_stdout(io.StringIO()):publish.main()
   self.assertTrue(json.loads(config.read_text())['publish_on_create']);self.assertEqual(json.loads(config.read_text())['token'],'test-token')
   output=io.StringIO()
   with patch('sys.argv',['publish.py','--config',str(config),'estado']),patch.object(publish,'request',side_effect=request),contextlib.redirect_stdout(output):publish.main()
   self.assertTrue(json.loads(output.getvalue())['publish_on_create']);self.assertNotIn('test-token',output.getvalue())
 def test_ambiguous_document_needs_explicit_id(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);config=root/'portal.json';config.write_text(json.dumps({'server':'https://portal.test','token':'test','account':{'id':'owner','email':'owner@example.com'}}));config.chmod(0o600)
   source=root/'report.html';source.write_text('<meta name="nota-documento" content="stable-report">')
   with patch('sys.argv',['publish.py','--config',str(config),'publicar','--archivo',str(source),'--titulo','Informe']),patch.object(publish,'request',side_effect=[{'user':{'id':'owner'}},{'artifacts':[{'id':'a'*32,'owner':'owner','document_id':'stable-report'},{'id':'b'*32,'owner':'owner','document_id':'stable-report'}]}]),self.assertRaisesRegex(SystemExit,'varios artefactos'):publish.main()

if __name__=='__main__':unittest.main()

class ProvenanceTests(unittest.TestCase):
 def test_real_session_inference_does_not_mix_agents(self):
  from scripts.publish import source_defaults
  with patch.dict('os.environ',{'CODEX_THREAD_ID':'codex-real'},clear=True):
   self.assertEqual(source_defaults('',''),('Codex','codex-real'))
   self.assertEqual(source_defaults('Hermes',''),('Hermes',''))
   self.assertEqual(source_defaults('Codex','explicit'),('Codex','explicit'))
  with patch.dict('os.environ',{'CODEX_THREAD_ID':'a','HERMES_SESSION_ID':'b'},clear=True):
   self.assertEqual(source_defaults('',''),('',''))
   self.assertEqual(source_defaults('Hermes',''),('Hermes','b'))
  # Claude Code publica su sesión como CLAUDE_CODE_SESSION_ID; el nombre anterior queda de respaldo.
  for env,wanted in [({'CLAUDE_CODE_SESSION_ID':'nueva'},'nueva'),({'CLAUDE_SESSION_ID':'vieja'},'vieja'),({'CLAUDE_CODE_SESSION_ID':'nueva','CLAUDE_SESSION_ID':'vieja'},'nueva')]:
   with patch.dict('os.environ',env,clear=True):self.assertEqual(source_defaults('',''),('Claude',wanted))

 def test_agent_names_find_their_own_session(self):
  from scripts.publish import source_defaults
  with patch.dict('os.environ',{'CLAUDE_CODE_SESSION_ID':'s1'},clear=True):
   for name in ('claude-code','Claude Opus','CLAUDE',' claude','art-portal'):self.assertEqual(source_defaults(name,''),(name,'s1'))
   for name in ('Codex','codex-cli','Hermes'):self.assertEqual(source_defaults(name,''),(name,''))
  with patch.dict('os.environ',{'CLAUDE_CODE_SESSION_ID':'s1','CODEX_THREAD_ID':'s2'},clear=True):
   self.assertEqual(source_defaults('art-portal',''),('art-portal',''))
   self.assertEqual(source_defaults('codex-cli',''),('codex-cli','s2'))

 def test_project_is_the_main_repository_name_without_its_path(self):
  import os,subprocess
  from scripts.publish import project_name
  before=os.getcwd()
  with tempfile.TemporaryDirectory() as tmp:
   repo=Path(tmp)/'mi-proyecto';repo.mkdir()
   git=lambda *a:subprocess.run(['git','-C',str(repo),'-c','user.name=x','-c','user.email=x@example.com',*a],check=True,capture_output=True)
   try:git('init')
   except FileNotFoundError:self.skipTest('sin git')
   git('commit','--allow-empty','-m','x');git('worktree','add',str(Path(tmp)/'otra-carpeta'));(repo/'dentro').mkdir()
   try:
    for place,wanted in [(repo,'mi-proyecto'),(repo/'dentro','mi-proyecto'),(Path(tmp)/'otra-carpeta','mi-proyecto'),(Path(tmp),'')]:
     os.chdir(place)
     with self.subTest(place=place.name):self.assertEqual(project_name(),wanted)
   finally:os.chdir(before)

 def test_publishing_records_origin_and_warns_without_session(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);config=root/'portal.json';config.write_text(json.dumps({'server':'https://portal.test','token':'t','account':{'id':'owner'}}));config.chmod(0o600)
   source=root/'r.html';source.write_text('<meta name="nota-documento" content="origen">')
   for env,warned in [({'HC_TERMINAL_ID':'t9','CLAUDE_CODE_SESSION_ID':'s1'},False),({},True)]:
    sent=[];error=io.StringIO()
    def request(base,token,path,data=None,method=None):
     if path=='/api/session':return {'user':{'id':'owner'}}
     if data is None:return {'artifacts':[]}
     sent.append(data);return {'id':'a'*32,'version':'v','url':'u'}
    with patch.dict('os.environ',{**env,'BOTTIFACT_PROJECT':'margen'}),patch('sys.argv',['publish.py','--config',str(config),'publish','--file',str(source),'--title','R','--new','--device','equipo']),patch.object(publish,'request',side_effect=request),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(error):
     if not env:
      for k in ('HC_TERMINAL_ID','CLAUDE_CODE_SESSION_ID','CLAUDE_SESSION_ID','CODEX_THREAD_ID','HERMES_SESSION_ID','BOTTIFACT_SESSION'):publish.os.environ.pop(k,None)
     publish.main()
    self.assertEqual({k:sent[0]['source'][k] for k in ('session','terminal','project','device')},{'session':env.get('CLAUDE_CODE_SESSION_ID',''),'terminal':env.get('HC_TERMINAL_ID',''),'project':'margen','device':'equipo'})
    self.assertEqual('no quedó anotada la sesión' in error.getvalue(),warned)

class FeedbackCommandTests(unittest.TestCase):
 def test_cli_exports_permission_scoped_context_without_sending(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary);config=root/'portal.json'
   config.write_text(json.dumps({'server':'https://portal.test','token':'fixture-token'}));config.chmod(0o600)
   response={'text':'Review context', 'items':[{'context':{'source':{'agent':'codex','session':'fixture-session'},'artifact':'a'*32,'version':'v1'},'text':'Review this quote'}]}
   output=io.StringIO()
   with patch('sys.argv',['publish.py','--config',str(config),'feedback','--artifact-id','a'*32,'--output',str(root/'handoff')]),patch.object(publish,'request',return_value=response) as request,contextlib.redirect_stdout(output):
    publish.main()
   self.assertEqual(request.call_args.args[2],'/api/review/export?artifact='+'a'*32+'&scope=open&kind=all')
   self.assertEqual(json.loads((root/'handoff/context.json').read_text())['items'],response['items'])
   self.assertFalse(json.loads(output.getvalue())['executed'])
   self.assertNotIn('fixture-token',output.getvalue())

class PersonalConnectionTests(unittest.TestCase):
 def invoke(self, config, args, user):
  with patch('sys.argv',['publish.py','--config',str(config),*args]),patch.object(publish,'request',return_value={'user':user}) as remote,contextlib.redirect_stdout(io.StringIO()):
   publish.main()
  return remote

 def test_wrong_person_token_never_replaces_existing_connection(self):
  with tempfile.TemporaryDirectory() as tmp:
   config=Path(tmp)/'portal.json';config.write_text('{"keep":"unchanged"}')
   token=Path(tmp)/'token';token.write_text('test-other-token')
   with self.assertRaisesRegex(SystemExit,'no a me@example.com'):
    self.invoke(config,['connect','--server','https://portal.test','--email','me@example.com','--token-file',str(token)],{'id':'other','email':'other@example.com','verified':True})
   self.assertEqual(config.read_text(),'{"keep":"unchanged"}')

 def test_new_account_cannot_inherit_publish_preference_and_alias_is_verified(self):
  with tempfile.TemporaryDirectory() as tmp:
   config=Path(tmp)/'portal.json';config.write_text(json.dumps({'server':'https://portal.test','token':'old','publish_on_create':True,'account':{'id':'other'}}))
   token=Path(tmp)/'token';token.write_text('fixture-personal-token')
   user={'id':'me','email':'me@example.com','verified':True,'emails':['me@example.com','alias@example.com']}
   self.invoke(config,['connect','--server','https://portal.test','--email','alias@example.com','--token-file',str(token)],user)
   saved=json.loads(config.read_text())
   self.assertEqual(saved['account'],{'id':'me','email':'me@example.com'})
   self.assertFalse(saved['publish_on_create'])
   self.assertEqual(config.stat().st_mode&0o077,0)
   self.assertEqual(saved['token'],'fixture-personal-token')

 def test_legacy_connection_requires_expected_email_before_writes(self):
  with tempfile.TemporaryDirectory() as tmp:
   config=Path(tmp)/'portal.json';config.write_text(json.dumps({'server':'https://portal.test','token':'fixture','publish_on_create':True}));config.chmod(0o600)
   user={'id':'me','email':'me@example.com','verified':True}
   with self.assertRaisesRegex(SystemExit,'Confirma primero'):
    self.invoke(config,['preferences','--publish-on-create','yes'],user)
   before=config.read_text()
   with self.assertRaisesRegex(SystemExit,'no a someone@example.com'):
    self.invoke(config,['confirm-account','--email','someone@example.com'],user)
   self.assertEqual(config.read_text(),before)
   self.invoke(config,['confirm-account','--email','me@example.com'],user)
   self.assertTrue(json.loads(config.read_text())['publish_on_create'])
   self.invoke(config,['preferences','--publish-on-create','yes'],user)
   with self.assertRaisesRegex(SystemExit,'cuenta confirmada'):
    self.invoke(config,['preferences','--publish-on-create','yes'],{'id':'other','email':'other@example.com','verified':True})

 def test_missing_email_does_not_read_a_token_or_call_server(self):
  with tempfile.TemporaryDirectory() as tmp:
   with patch('sys.stdin.isatty',return_value=False),self.assertRaisesRegex(SystemExit,'propio correo'):
    self.invoke(Path(tmp)/'portal.json',['connect','--server','https://portal.test'],None)
