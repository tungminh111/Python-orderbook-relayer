from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Callable, Optional


@dataclass
class OrderNode:
    order_id: int
    qty: int
    prev: Optional[OrderNode] = None
    next: Optional[OrderNode] = None


class PriceLevelList:
    """Doubly-linked list of orders at a single price level."""

    def __init__(self, price: Decimal, on_remove_id: Callable[[int], None]):
        self.price = price
        self.total_qty = 0
        self._head: Optional[OrderNode] = None
        self._tail: Optional[OrderNode] = None
        self._on_remove_id = on_remove_id

    @property
    def order_count(self) -> int:
        count = 0
        node = self._head
        while node is not None:
            count += 1
            node = node.next
        return count

    @property
    def is_empty(self) -> bool:
        return self._head is None

    def append(self, order_id: int, qty: int) -> OrderNode:
        """Add order to back of queue. Returns the node."""
        node = OrderNode(order_id=order_id, qty=qty)
        if self._tail is None:
            self._head = self._tail = node
        else:
            node.prev = self._tail
            self._tail.next = node
            self._tail = node
        self.total_qty += qty
        return node

    def remove(self, node: OrderNode) -> None:
        """Remove a node from the list and notify the hashmap callback."""
        if node.prev:
            node.prev.next = node.next
        else:
            self._head = node.next

        if node.next:
            node.next.prev = node.prev
        else:
            self._tail = node.prev

        self.total_qty -= node.qty
        node.prev = None
        node.next = None
        self._on_remove_id(node.order_id)

    def reduce_qty(self, node: OrderNode, qty: int) -> None:
        """Reduce qty on a node. Removes the node if it reaches 0."""
        node.qty -= qty
        self.total_qty -= qty
        if node.qty <= 0:
            self.remove(node)

    def update_qty(self, node: OrderNode, new_qty: int) -> None:
        """Update qty in-place (for modify that keeps position)."""
        diff = new_qty - node.qty
        node.qty = new_qty
        self.total_qty += diff

    def order_ids(self) -> list[int]:
        """Return order IDs in queue priority order (front first)."""
        ids = []
        node = self._head
        while node is not None:
            ids.append(node.order_id)
            node = node.next
        return ids
