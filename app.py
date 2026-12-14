from flask import Flask, jsonify, request, session, render_template
from threading import RLock
import os, time, uuid, logging
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from catalog import initial_products
from pricing import bill
from recommendations import recommend
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY') or os.urandom(32)
products = initial_products(); carts = {}; lock = RLock()
requests = Counter('smartcart_requests_total','HTTP requests',['route','status'])
latency = Histogram('smartcart_request_seconds','HTTP duration',['route'],buckets=(.01,.05,.1,.25,.5,1,2,3,5,10))
@app.before_request
def start():
    request.started=time.perf_counter(); request.rid=uuid.uuid4().hex
@app.after_request
def finish(response):
    if request.path.startswith('/api/'):
        route=request.url_rule.rule if request.url_rule else 'unknown'
        elapsed=time.perf_counter()-request.started
        requests.labels(route,str(response.status_code)).inc(); latency.labels(route).observe(elapsed)
        app.logger.warning('request_id=%s route=%s status=%s duration_ms=%.2f',request.rid,route,response.status_code,elapsed*1000)
    response.headers['X-Request-ID']=request.rid
    return response
 
def cart():
    if 'sid' not in session: session['sid']=uuid.uuid4().hex
    return carts.setdefault(session['sid'],{})
def error(message,status): return jsonify(error=message),status
@app.get('/')
def home(): return render_template('index.html')
@app.get('/health')
def health(): return jsonify(status='ok')
@app.get('/version')
def version(): return jsonify(sha=os.getenv('COMMIT_SHA','local'))
@app.get('/metrics')
def metrics(): return generate_latest(),200,{'Content-Type':CONTENT_TYPE_LATEST}
@app.get('/api/products')
def catalog():
    with lock: return jsonify(list(products.values()))
@app.get('/api/cart')
def get_cart():
    with lock: return jsonify(bill(cart(),products))
@app.put('/api/cart/<pid>')
def update(pid):
    data=request.get_json(silent=True); q=data.get('quantity') if isinstance(data,dict) else None
    if type(q) is not int or q<0: return error('Quantity must be a nonnegative integer',400)
    with lock:
        if pid not in products: return error('Unknown product',404)
        if q>products[pid]['stock']: return error('Insufficient stock',409)
        c=cart()
        if q==0: c.pop(pid,None)
        else: c[pid]=q
        return jsonify(bill(c,products))
@app.get('/api/recommendations')
def recommendations(): return jsonify(recommend())
@app.post('/api/checkout')
def checkout():
    data=request.get_json(silent=True) if request.data else {}
    if not isinstance(data,dict): return error('Invalid JSON',400)
    mode=data.get('mode','normal')
    if mode not in ('normal','slow','failure'): return error('Unknown mode',400)
    if mode!='normal' and (not os.getenv('DEMO_TOKEN') or request.headers.get('X-Demo-Token')!=os.getenv('DEMO_TOKEN')): return error('Fault simulation forbidden',403)
    if mode=='slow': time.sleep(3)
    with lock:
        c=cart()
        if not c: return error('Cart is empty',400)
        if any(q>products[p]['stock'] for p,q in c.items()): return error('Insufficient stock',409)
        if mode=='failure': return error('Simulated payment failure',503)
        receipt=bill(c,products)
        for p,q in c.items(): products[p]['stock']-=q
        c.clear(); receipt['order_id']=uuid.uuid4().hex[:12]; app.logger.warning('event=checkout_success order_id=%s discount=%s',receipt['order_id'],receipt['discount']); return jsonify(receipt)
if __name__=='__main__': app.run(host='127.0.0.1',port=5000)