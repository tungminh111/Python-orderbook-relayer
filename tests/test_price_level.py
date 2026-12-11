from decimal import Decimal

from price_level import PriceLevelList


def make_level(price="100.00"):
    """Create a PriceLevelList with a tracking callback."""
    removed_ids = []
    level = PriceLevelList(Decimal(price), lambda oid: removed_ids.append(oid))
    return level, removed_ids


# 1.1
def test_append_single():
    level, _ = make_level()
    level.append(1, 100)
    assert level.order_ids() == [1]
    assert level.total_qty == 100
    assert level.order_count == 1
    assert not level.is_empty


# 1.2
def test_append_preserves_order():
    level, _ = make_level()
    level.append(1, 100)
    level.append(2, 200)
    level.append(3, 50)
    assert level.order_ids() == [1, 2, 3]
    assert level.total_qty == 350
    assert level.order_count == 3


# 1.3
def test_remove_head():
    level, removed = make_level()
    n1 = level.append(1, 100)
    level.append(2, 200)
    level.append(3, 50)
    level.remove(n1)
    assert level.order_ids() == [2, 3]
    assert level.total_qty == 250
    assert removed == [1]


# 1.4
def test_remove_tail():
    level, removed = make_level()
    level.append(1, 100)
    level.append(2, 200)
    n3 = level.append(3, 50)
    level.remove(n3)
    assert level.order_ids() == [1, 2]
    assert level.total_qty == 300
    assert removed == [3]


# 1.5
def test_remove_middle():
    level, removed = make_level()
    level.append(1, 100)
    n2 = level.append(2, 200)
    level.append(3, 50)
    level.remove(n2)
    assert level.order_ids() == [1, 3]
    assert level.total_qty == 150
    assert removed == [2]


# 1.6
def test_remove_only_node():
    level, removed = make_level()
    n1 = level.append(1, 100)
    level.remove(n1)
    assert level.is_empty
    assert level.total_qty == 0
    assert removed == [1]


# 1.7
def test_reduce_qty_partial():
    level, _ = make_level()
    n1 = level.append(1, 100)
    level.reduce_qty(n1, 40)
    assert n1.qty == 60
    assert level.total_qty == 60
    assert level.order_ids() == [1]


# 1.8
def test_reduce_qty_to_zero_removes():
    level, removed = make_level()
    n1 = level.append(1, 100)
    level.reduce_qty(n1, 100)
    assert level.is_empty
    assert removed == [1]


# 1.9
def test_update_qty_decrease():
    level, _ = make_level()
    n1 = level.append(1, 100)
    level.update_qty(n1, 60)
    assert n1.qty == 60
    assert level.total_qty == 60
    assert level.order_ids() == [1]


# 1.10
def test_update_qty_increase():
    level, _ = make_level()
    n1 = level.append(1, 100)
    level.append(2, 200)
    level.update_qty(n1, 150)
    assert level.total_qty == 350
    assert level.order_ids() == [1, 2]  # position unchanged
