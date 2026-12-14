import os, logging, time, random, uuid, hmac
from collections import Counter
if os.getenv('APPLICATIONINSIGHTS_CONNECTION_STRING'):
    from azure.monitor.opentelemetry import configure_azure_monitor
    configure_azure_monitor(logger_name='smartcart', sampling_ratio=1.0)
from flask import Flask, request, jsonify, render_template
from opentelemetry import trace, metrics
from opentelemetry.trace import Status, StatusCode
app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
log = logging.getLogger('smartcart')
tracer = trace.get_tracer('smartcart')
meter = metrics.get_meter('smartcart')
orders = meter.create_counter('smartcart.checkout.requests')
durations = meter.create_histogram('smartcart.checkout.duration', unit='ms')
PRODUCTS = {'1': {'name':'Wireless Mouse','price':799,'stock':20}, '2':{'name':'Mechanical Keyboard','price':2499,'stock':12}, '3':{'name':'USB-C Hub','price':1499,'stock':0}, '4':{'name':'Headphones','price':1999,'stock':8}}
@app.get('/')
def home(): return render_template('index.html', products=PRODUCTS)
@app.get('/health')
def health(): return jsonify(status='healthy')
@app.post('/api/cart')
def cart():
    data = request.get_json(silent=True) or {}
    p = PRODUCTS.get(str(data.get('product_id')))
    qty = data.get('quantity',1)
    if not p or type(qty) is not int or not 1 <= qty <= 20: return jsonify(message='Invalid product or quantity'),400
    if qty > p['stock']:
        log.warning('inventory_out_of_stock', extra={'product_id':str(data.get('product_id'))})
        return jsonify(message='Product not available in stock'),409
    return jsonify(message='Added to cart', product=p['name'], total=p['price']*qty)
@app.post('/api/checkout')
def checkout():
    start=time.perf_counter(); order_id=str(uuid.uuid4()); outcome='invalid_cart'; code=400
    data=request.get_json(silent=True) or {}
    mode=data.get('mode','normal'); items=data.get('items',[])
    token=os.getenv('DEMO_TOKEN','')
    if mode not in ('normal','slow','payment_failure','mixed'): return jsonify(message='Invalid mode'),400
    if mode != 'normal' and (not token or not hmac.compare_digest(request.headers.get('X-Demo-Token',''),token)): return jsonify(message='Demo token required'),403
    if mode=='mixed': mode=random.choices(['normal','slow','payment_failure'],[7,2,1])[0]
    try:
        with tracer.start_as_current_span('checkout.inventory') as span:
            span.set_attribute('order.id',order_id)
            quantities=Counter()
            if not isinstance(items,list) or not 1<=len(items)<=20: return jsonify(message='Cart is empty or invalid'),400
            for item in items:
                if not isinstance(item,dict): return jsonify(message='Invalid cart'),400
                pid=str(item.get('product_id')); qty=item.get('quantity')
                if pid not in PRODUCTS or type(qty) is not int or not 1<=qty<=20: return jsonify(message='Invalid product or quantity'),400
                quantities[pid]+=qty
            if any(q>PRODUCTS[p]['stock'] for p,q in quantities.items()):
                outcome='out_of_stock'; code=409; span.set_attribute('inventory.available',False)
                return jsonify(message='Product not available in stock',order_id=order_id),409
        with tracer.start_as_current_span('checkout.payment') as span:
            span.set_attribute('order.id',order_id)
            if mode=='slow':
                log.warning('payment_slow',extra={'order_id':order_id}); time.sleep(3)
            if mode=='payment_failure':
                outcome='payment_failure'; code=503; span.set_status(Status(StatusCode.ERROR,'Simulated payment provider unavailable'))
                return jsonify(message='Payment service unavailable',order_id=order_id),503
            time.sleep(.08)
        with tracer.start_as_current_span('checkout.order_create'):
            total=sum(PRODUCTS[p]['price']*q for p,q in quantities.items())
            outcome='success'; code=200
            return jsonify(message='Order confirmed',order_id=order_id,total=total),200
    except Exception:
        outcome='unexpected_error'; code=500; log.exception('checkout_exception'); return jsonify(message='Unexpected error',order_id=order_id),500
    finally:
        elapsed=(time.perf_counter()-start)*1000
        attrs={'outcome':outcome,'http.status_code':code,'scenario':mode}
        orders.add(1,attrs); durations.record(elapsed,attrs)
        span=trace.get_current_span()
        for k,v in attrs.items(): span.set_attribute('smartcart.'+k,v)
        log.log(logging.ERROR if code>=500 else logging.WARNING if code>=400 or elapsed>2000 else logging.INFO,'checkout_'+outcome,extra={'order_id':order_id,'scenario':mode,'status_code':code,'duration_ms':round(elapsed,2)})
if __name__=='__main__': app.run(port=8000)
