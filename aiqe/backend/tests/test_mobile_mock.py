from io import BytesIO
from PIL import Image
from .test_studio import api
from app.modules.studio import mobile


def test_mock_http(api,client):
    endpoint='/api/mock/'+api.pid+'/orders/123'
    assert client.get(endpoint).status_code==403
    token=api("POST","/mocks/key")
    headers={"X-Mock-Key":token,"X-Version":"v1"}
    rule=api("PUT","/mocks",dict(name="order",method="POST",path="/orders/:id",status=201,
        headers={"X-Version":"v1"},query={"scope":"all"},body={"order":{"ok":True}},delay=5,
        responseHeaders={"X-Mock-Result-Type":"test"},response={"id":"{{path.id}}","value":"{{body.name}}"}))
    assert client.post(endpoint,headers=headers,json={}).status_code==404
    data={"order":{"ok":True,"extra":2},"name":"sample"}
    r=client.post(endpoint+"?scope=all",headers=headers,json=data)
    assert r.status_code==201 and r.json()=={"id":"123","value":"sample"}
    assert r.headers["X-Mock-Result-Type"]=="test"
    view=api("GET","/mocks")
    assert len(view["logs"])==2 and token not in str(view) and "sample" not in str(view["logs"])
    result=api("POST","/mocks/preview",dict(method="POST",path="/orders/123",headers=headers,query={"scope":"all"},body=data))
    assert result["response"]==r.json()
    api("PUT","/mocks",dict(rule,responseHeaders={"Set-Cookie":"no"}),fail=True)
    saved=api("PUT","/mocks",dict(rule,enabled=False))
    assert client.post(endpoint+"?scope=all",headers=headers,json=data).status_code==404
    api("DELETE","/mocks/rules/"+rule["id"]+"?revision="+str(saved["revision"]))
    api("POST","/mocks/key")
    assert client.get(endpoint,headers=headers).status_code==403
    api("DELETE","/mocks/key")
    assert not api("GET","/mocks")["active"]


def test_mobile_snap(api,client,auth_header,monkeypatch):
    image=BytesIO()
    Image.new("RGB",(100,100),"white").save(image,"PNG")
    xml=b'<hierarchy><node bounds="[0,0][80,40]" password="true" text="SECRET" resource-id="a:id/pwd"/><node text="OK" content-desc="Confirm" bounds="[0,50][80,90]"/></hierarchy>'
    def fake(*args):
        if args[0]=="devices":
            return b"List of devices attached\nemulator-5554 device model:Example\n"
        assert args[:3]==("-s","emulator-5554","exec-out")
        return {"cat":xml,"screencap":image.getvalue()}.get(args[3],b"")
    monkeypatch.setattr(mobile,"adb",fake)
    dev=api("PUT","/mobile/devices",dict(name="Phone",serial="emulator-5554"))
    page=api("POST","/mobile/capture/"+dev["id"]+"?name=Login/Page")
    path="/mobile/pages/"+page["id"]
    nodes=api("GET",path)
    assert "SECRET" not in str(nodes) and nodes[1]["selector"]=="~Confirm"
    prefix="/api/studio/"+api.pid
    r=client.get(prefix+path+"/image",headers=auth_header)
    assert Image.open(BytesIO(r.content)).getpixel((30,20))[0]<100
    uploaded=client.post(prefix+"/mobile/import",headers=auth_header,data={"name":"abc"},
        files={"image":("a.png",image.getvalue()),"xml":("a.xml",xml)})
    assert uploaded.json()["ok"] and len(api("GET","/mobile/pages"))==2
    api("DELETE",path+"?revision="+str(page["revision"]))
    api("PUT","/mobile/devices",dict(dev,enabled=False))
    api("POST","/mobile/capture/"+dev["id"]+"?name=test",fail=True)
    node=api("PUT","/assets/node",dict(name="worker"))
    remote=api("PUT","/mobile/devices",dict(name="Remote",serial="UDID",node=node["id"]))
    api("DELETE","/assets/node/"+node["id"]+"?revision="+str(node["revision"]),fail=True)
    case=api("PUT","/assets/scenario",dict(name="Confirm",steps=[dict(action="appText",target="~Confirm",value="OK")]))
    api("POST","/runs",dict(scenario=case["id"],environment="default",runner=node["id"]))
    job=api("POST","/workers/"+node["id"]+"/pull")
    assert job["plan"]["androidDevice"]["id"]==remote["id"]
