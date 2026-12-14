def bill(cart,products):
    items=[dict(id=p,name=products[p]['name'],quantity=q,line_total=q*products[p]['price']) for p,q in cart.items()]
    subtotal=sum(i['line_total'] for i in items)
    return dict(items=items,subtotal=subtotal,discount=0,total=subtotal)