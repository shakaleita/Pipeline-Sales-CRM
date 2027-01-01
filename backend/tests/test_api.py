import importlib,os,sys,tempfile
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
temp = tempfile.mkdtemp(prefix='portfolio-test-')
os.environ['APP_DB']=str(Path(temp)/'test.db')
os.environ['OWNER_SETUP_TOKEN']='test-only-setup-token-1234567890123'
if 'main' in sys.modules: del sys.modules['main']
from main import app
client=TestClient(app)
assert client.post('/api/auth/register',json={'username':'qaowner','password':'DemoPassword123!','setup_token':'test-only-setup-token-1234567890123'}).status_code==201
assert client.post('/api/auth/login',json={'username':'qaowner','password':'DemoPassword123!'}).status_code==200

def test_health():
    r=client.get('/api/health')
    assert r.status_code==200 and r.json()['ok']

def test_initial_list():
    r=client.get('/api/items')
    assert r.status_code==200 and isinstance(r.json(),list)

def test_summary():
    r=client.get('/api/summary')
    assert r.status_code==200 and isinstance(r.json(),list)


# v0.3 regression tests
def test_deal_stage_history_and_pipeline():
    d=client.post('/api/items',json={'company':'Example Ltd','value':1000,'probability':40}).json()
    assert client.patch(f"/api/items/{d['id']}",params={'stage':'Proposal'}).status_code==200
    assert client.patch(f"/api/items/{d['id']}",params={'stage':'Won'}).status_code==200
    events=client.get(f"/api/deals/{d['id']}/history").json()
    assert len(events)==2 and events[0]['new_stage']=='Won'
    pipeline=client.get('/api/pipeline').json()
    assert any(x['stage']=='Won' and x['deals']>=1 for x in pipeline)
    assert client.patch(f"/api/items/{d['id']}",params={'stage':'Invalid'}).status_code==422



def test_v05_deal_notes():
    deal=client.post('/api/items',json={'company':'Example Studio','value':20000}).json()
    assert client.post(f"/api/deals/{deal['id']}/notes",json={'note':'Reviewed forecast'}).status_code==201
    assert client.get(f"/api/deals/{deal['id']}/notes").json()[0]['note']=='Reviewed forecast'
    assert client.post('/api/deals/99999/notes',json={'note':'No record'}).status_code==404

def test_v05_authentication():
    with TestClient(app) as anonymous:
        assert anonymous.get('/api/items').status_code==401
        assert anonymous.post('/api/auth/register',json={'username':'intruder','password':'DemoPassword123!','setup_token':'bad'}).status_code==403

# v0.6 request-origin and owner audit regression
def test_v06_audit_record_and_cross_site_guard():
    attempted=client.post('/api/__audit_probe_404')
    assert attempted.status_code==404
    audit=client.get('/api/auth/audit')
    assert audit.status_code==200
    assert any(row['method']=='POST' and row['path']=='/api/__audit_probe_404'
               and row['status_code']==404 for row in audit.json())
    assert client.get('/api/auth/audit',params={'limit':201}).status_code==422
    blocked=client.post('/api/__audit_probe_404',headers={'sec-fetch-site':'cross-site'})
    assert blocked.status_code==403

def test_terminal_deal_probability_follows_stage():
    won=client.post('/api/items',json={'company':'Won Ltd','value':120,'probability':30}).json()
    assert client.patch(f"/api/items/{won['id']}",params={'stage':'Won'}).status_code==200
    deals={d['id']:d for d in client.get('/api/items').json()}
    assert deals[won['id']]['probability']==100
    lost=client.post('/api/items',json={'company':'Lost Ltd','value':300,'probability':55}).json()
    assert client.patch(f"/api/items/{lost['id']}",params={'stage':'Lost'}).status_code==200
    deals={d['id']:d for d in client.get('/api/items').json()}
    assert deals[lost['id']]['probability']==0
    assert client.post('/api/items',json={'company':'NaN Ltd','value':'NaN'}).status_code==422


def test_batch_stage_conflict_rolls_back_all_deals():
    a=client.post('/api/items',json={'company':'Batch A','value':100}).json()['id']
    b=client.post('/api/items',json={'company':'Batch B','value':200}).json()['id']
    changes=[{'id':a,'expected_stage':'Lead','stage':'Won'},{'id':b,'expected_stage':'Lost','stage':'Qualified'}]
    assert client.post('/api/deals/batch-stage',json={'changes':changes}).status_code==409
    assert client.get(f'/api/deals/{a}/history').json()==[]
    assert {x['id']:x for x in client.get('/api/items').json()}[a]['stage']=='Lead'
    changes[1]['expected_stage']='Lead'
    r=client.post('/api/deals/batch-stage',json={'changes':changes})
    assert r.status_code==200 and r.json()['changed']==2
    assert {x['id']:x for x in client.get('/api/items').json()}[a]['probability']==100
    assert len(client.get(f'/api/deals/{a}/history').json())==1
    assert client.post('/api/deals/batch-stage',json={'changes':changes}).status_code==409
    assert client.post('/api/deals/batch-stage',json={'changes':[changes[0],changes[0]]}).status_code==422
