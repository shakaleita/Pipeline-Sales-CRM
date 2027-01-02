import os,sys,tempfile
from pathlib import Path
from fastapi.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['APP_DB']=str(Path(tempfile.mkdtemp(prefix='regression-'))/'test.db')
os.environ['OWNER_SETUP_TOKEN']='test-only-setup-token-1234567890123'
# Import a private copy of the app, then put back whatever other test modules loaded.
_previous=sys.modules.pop('main',None)
import main
if _previous is not None:
    sys.modules['main']=_previous
OWNER={'username':'qaowner','password':'DemoPassword123!'}
client=TestClient(main.app)
assert client.post('/api/auth/register',json={**OWNER,'setup_token':os.environ['OWNER_SETUP_TOKEN']}).status_code==201
assert client.post('/api/auth/login',json=OWNER).status_code==200

def test_unknown_stage_is_rejected_on_create():
    assert client.post('/api/items',json={'company':'Example Ltd','value':100,'stage':'Banana'}).status_code==422

def test_closed_deals_get_a_matching_probability_on_create():
    won=client.post('/api/items',json={'company':'Won Ltd','value':100,'stage':'Won'}).json()
    lost=client.post('/api/items',json={'company':'Lost Ltd','value':100,'stage':'Lost'}).json()
    assert (won['probability'],lost['probability'])==(100,0)
