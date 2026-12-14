def initial_products():
    rows = [
        dict(id="jesko", name="Koenigsegg Jesko Model", price=249900, stock=15, image="18. Koenigsegg Jesko.jpg"),
        dict(id="car", name="Sports Car Model", price=79900, stock=20, image="car.jpg"),
        dict(id="car2", name="Collector Car Model", price=149900, stock=0, image="car2.jpeg"),
    ]
    return {p["id"]: p for p in rows}