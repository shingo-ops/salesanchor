"""注文の状態と在庫を動かす道が order_flow だけであることの見張り（invoice-order-link 便2-API の (q)(r)(s)）。

backend/app の Python を読み、SQL の文字列と関数の中身を調べる。DB とネットワークは使わない。
組み立てた SET 句（`SET {set_clauses}`）の中身までは追えないので、その道は受け口の試験で見る。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
ORDER_FLOW = "services/order_flow.py"

_PREFIX = r"(?:\{\w+\}\.|\w+\.)?"
_ORDERS = rf"(?:\{{orders\w*\}}|{_PREFIX}orders\b)"
_SHIPPING = rf"(?:\{{(?:order_)?shipping\w*\}}|{_PREFIX}order_shipping_details\b)"
_ALLOCATIONS = rf"(?:\{{(?:order_item_)?allocations\w*\}}|{_PREFIX}order_item_allocations\b)"
_INVOICES = rf"(?:\{{invoices\w*\}}|{_PREFIX}invoices\b)"
# SET から WHERE の手前まで
_SET = r"(?:\s+(?:AS\s+)?(?!SET\b)\w+)?\s+SET\s+(?:(?!\bWHERE\b).)*?"

_ORDER_WRITES = tuple(
    re.compile(p, re.IGNORECASE | re.DOTALL)
    for p in (
        rf"\bUPDATE\s+{_ORDERS}{_SET}\b(?:status|paid_at|shipped_at)\s*=",
        rf"\bINSERT\s+INTO\s+{_ORDERS}\s*\([^)]*\b(?:status|paid_at|shipped_at)\b",
        rf"\bUPDATE\s+{_SHIPPING}{_SET}\bshipped_at\s*=",
        rf"\b(?:INSERT\s+INTO|UPDATE|DELETE\s+FROM)\s+{_ALLOCATIONS}",
    )
)
_INVOICE_SETTLES = tuple(
    re.compile(p, re.IGNORECASE | re.DOTALL)
    for p in (
        rf"\bUPDATE\s+{_INVOICES}{_SET}\bstatus\s*=\s*'(?:issued|paid)'",
        rf"\bINSERT\s+INTO\s+{_INVOICES}\s*\([^)]*\bstatus\b.*?'(?:issued|paid)'",
    )
)
_CALLS_FLOW = re.compile(r"\border_flow\.(?:create_order_from_invoice|mark_invoice_paid)\(")


def _strings(node: ast.AST):
    """node の中の文字列。f 文字列は `{名前}` を残して1本にする。"""
    if isinstance(node, ast.JoinedStr):
        parts = []
        for value in node.values:
            if isinstance(value, ast.Constant):
                parts.append(str(value.value))
            else:
                inner = value.value
                parts.append("{%s}" % (inner.id if isinstance(inner, ast.Name) else "x"))
        yield "".join(parts)
        return
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    for child in ast.iter_child_nodes(node):
        yield from _strings(child)


def writes_order_state(source: str) -> bool:
    return any(p.search(s) for s in _strings(ast.parse(source)) for p in _ORDER_WRITES)


def settles_without_flow(source: str) -> list[str]:
    """請求書を発行済みか入金済みにするのに、order_flow の部品を呼ばない関数の名前。"""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not any(p.search(s) for s in _strings(node) for p in _INVOICE_SETTLES):
            continue
        if not _CALLS_FLOW.search(ast.unparse(node)):
            found.append(node.name)
    return found


def _sources() -> dict[str, str]:
    return {p.relative_to(APP).as_posix(): p.read_text("utf-8") for p in sorted(APP.rglob("*.py"))}


def test_q_only_order_flow_writes_order_state():
    assert [name for name, source in _sources().items() if writes_order_state(source)] == [ORDER_FLOW]


def test_r_every_issue_and_payment_goes_through_order_flow():
    # order_flow 自身（入金の部品）は除く
    offenders = {
        name: found for name, source in _sources().items()
        if name != ORDER_FLOW and (found := settles_without_flow(source))
    }
    assert offenders == {}
    # 見張る対象が実際にある（空振りしていない）
    assert any(
        p.search(s) for s in _strings(ast.parse(_sources()["routers/invoices.py"])) for p in _INVOICE_SETTLES
    )


def test_s_the_guards_fail_on_bad_examples():
    for bad in (
        'q = "UPDATE orders SET status=\'sourcing\' WHERE id = :id"',
        'q = f"UPDATE {orders_t} SET notes = :n, paid_at = NOW() WHERE id = :id"',
        'q = ("UPDATE orders o " "SET shipped_at = NOW()")',
        'q = "INSERT INTO orders (tenant_id, status) VALUES (1, \'x\')"',
        'q = "UPDATE order_shipping_details SET shipped_at = NOW()"',
        'q = "UPDATE order_item_allocations SET reserved_qty = 0"',
    ):
        assert writes_order_state(bad), bad
    for fine in (
        'q = "UPDATE orders SET company_id = :m WHERE status = \'x\'"',
        'q = "SELECT status FROM orders"',
    ):
        assert not writes_order_state(fine), fine
    bad_function = 'async def pay(db):\n    q = "UPDATE invoices SET status = \'paid\' WHERE id = :id"\n'
    assert settles_without_flow(bad_function) == ["pay"]
    good_function = bad_function + "    await order_flow.mark_invoice_paid(db)\n"
    assert settles_without_flow(good_function) == []
