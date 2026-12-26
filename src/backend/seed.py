"""样例数据。订单在 samples/orders.csv，日期写成“几天前”，建库时换算，所以运输中、待付款的订单总是最近的。"""
import csv
from datetime import date, timedelta
from pathlib import Path

from src.backend.db import Order, Payment, Refund, get_engine, get_session_factory, init_db

SAMPLES = Path(__file__).resolve().parent / 'samples'


def read(name):
    with (SAMPLES / name).open(encoding='utf-8', newline='') as file:
        return list(csv.DictReader(file))


ORDERS = [{**row, 'order_id': int(row['order_id'])} for row in read('orders.csv')]
CUSTOMERS = read('customers.csv')


def seed(session, orders=None):
    """写入样例订单；测试与固定题集只用其中一部分。"""
    def day(ago):
        return date.today() - timedelta(days=int(ago)) if ago else None
    for row in ORDERS if orders is None else orders:
        number, amount = row['order_id'], float(row['amount'])
        session.merge(Order(order_id=number, customer_id=row['customer_id'], sku=row['sku'], item=row['item'], status=row['status'], amount=amount,
            order_date=day(row['ordered']), shipped_date=day(row['shipped']), delivered_date=day(row['delivered'])))
        session.merge(Payment(payment_id=number, order_id=number, status=row['payment'], method=row['method'], amount=amount))
        session.merge(Refund(refund_id=number, order_id=number, status=row['refund'], reason=row['reason'] or None))
    session.commit()


if __name__ == '__main__':
    engine = get_engine()
    init_db(engine)
    seed(get_session_factory(engine)())
    print(f'已写入 {len(ORDERS)} 笔样例订单。')
