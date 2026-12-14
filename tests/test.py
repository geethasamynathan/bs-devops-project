import pytest
import app as m
from catalog import initial_products
@pytest.fixture
def client():
    m.products=initial_products(); m.carts.clear(); m.app.config['TESTING']=True
    return m.app.test_client()
def test_checkout(client):
    assert client.put('/api/cart/car',json={'quantity':2}).json['total']==159800
    assert client.post('/api/checkout/').status_code==200
    assert m.products['car']['stock']==18
    assert client.get('/api/cart').json['items']==[]
@pytest.mark.parametrize('q',[-1,True,1.5,'2'])
def test_invalid(client,q): assert client.put('/api/cart/car',json={'quantity':q}).status_code==400
def test_stock(client): assert client.put('/api/cart/car2',json={'quantity':1}).status_code==409
def test_empty(client): assert client.post('/api/checkout').status_code==400
def test_unknown(client): assert client.put('/api/cart/no',json={'quantity':1}).status_code==404
def test_failure(client,monkeypatch):
    monkeypatch.setenv('DEMO_TOKEN','test');client.put('/api/cart/car',json={'quantity':1})
    assert client.post('/api/checkout',json={'mode':'failure'},headers={'X-Demo-Token':'test'}).status_code==503
    assert m.products['car']['stock']==20 and client.get('/api/cart').json['items']
def test_isolation(client):
    client.put('/api/cart/car',json={'quantity':1}); assert not m.app.test_client().get('/api/cart').json['items']
def test_health(client): assert client.get('/health').status_code==200
def test_home(client):
    assert client.get('/').status_code == 200
    assert client.get('/static/app.js').status_code == 200
    assert client.get('/static/style.css').status_code == 200
 