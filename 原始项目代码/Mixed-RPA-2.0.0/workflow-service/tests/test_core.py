import asyncio,pytest
from app.expression import interpolate,safe_eval
from app.clients import Clients
from app.events import EventBus
from app.models import Workflow
from app.runtime import Runtime
def test_expression():
    assert interpolate('Hi {{user.name}}',{'user':{'name':'A'}})=='Hi A';assert safe_eval('x>=2 and y=="a"',{'x':3,'y':'a'}) is True
@pytest.mark.asyncio
async def test_runtime():
    c=Clients();r=Runtime(EventBus(),c);r.load(Workflow.model_validate({'workflowName':'t','nodes':[{'id':'s','type':'start'},{'id':'v','type':'set_variable','config':{'name':'x','value':2}},{'id':'c','type':'condition','config':{'expression':'x==2'}},{'id':'l','type':'log','config':{'message':'ok'}}],'connections':[{'source':'s','target':'v'},{'source':'v','target':'c'},{'source':'c','target':'l','sourceHandle':'true'}]}));await r.start();await asyncio.wait_for(r.task,2);assert r.variables['x']==2;assert r.status.value=='completed';await c.close()
