#!/usr/bin/env python3
"""Invoice Generator — turn a CSV of line items into a clean invoice.

Pure Python 3.9+ standard library. No installs needed.

Input CSV columns: item, qty, price (required);
optional: tax_rate (percent, per line; default from --tax, default 0), note.

Usage:
  python3 invoice.py items.csv -o invoice.md \
      --from "Acme Studio" --to "Client Co" --number INV-001 \
      --currency USD --tax 0

Money math uses Decimal with round-half-up to 2 decimals:
  line total = qty * price; line tax = line total * tax_rate / 100.
"""
import argparse
import csv
import datetime
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENT = Decimal("0.01")
SYMBOLS = {"USD": "$", "EUR": "€", "CNY": "¥", "GBP": "£"}
REQUIRED = ("item", "qty", "price")


def money(amount, currency):
    """Format a Decimal amount with the currency symbol or code."""
    text = f"{amount:,.2f}"
    symbol = SYMBOLS.get(currency.upper(), currency if len(currency) == 1 else None)
    if symbol:
        return f"{symbol}{text}"
    return f"{currency.upper()} {text}"


def read_rows(path):
    """Read CSV rows with utf-8-sig/utf-8/gb18030 fallback."""
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            with open(path, newline="", encoding=enc) as f:
                return list(csv.reader(f))
        except (UnicodeDecodeError, LookupError):
            continue
    raise ValueError(f"could not decode {path} as utf-8 or gb18030")


def dec(value, what, row_no):
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, AttributeError):
        raise ValueError(f"row {row_no}: invalid {what} value {value!r}")


def load_items(path, default_tax):
    """Parse the CSV into line items with computed totals.

    Returns (items, subtotal, tax_total, grand_total).
    Raises ValueError with a clear message on bad input.
    """
    rows = [r for r in read_rows(path) if any(c.strip() for c in r)]
    if not rows:
        raise ValueError("CSV is empty (no header row)")
    header = [c.strip().lower() for c in rows[0]]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ValueError(
            f"missing required column(s): {', '.join(missing)} "
            f"(required: {', '.join(REQUIRED)}; found: {', '.join(header)})")
    idx = {name: header.index(name) for name in header if name}

    def cell(row, name, default=""):
        i = idx.get(name)
        return row[i].strip() if i is not None and i < len(row) else default

    items = []
    for n, row in enumerate(rows[1:], start=2):
        item = cell(row, "item")
        if not item:
            raise ValueError(f"row {n}: item is empty")
        qty = dec(cell(row, "qty"), "qty", n)
        price = dec(cell(row, "price"), "price", n)
        rate_text = cell(row, "tax_rate")
        rate = dec(rate_text, "tax_rate", n) if rate_text else default_tax
        line_total = (qty * price).quantize(CENT, rounding=ROUND_HALF_UP)
        line_tax = (line_total * rate / 100).quantize(CENT, rounding=ROUND_HALF_UP)
        items.append({
            "item": item, "qty": qty, "price": price, "tax_rate": rate,
            "note": cell(row, "note"), "total": line_total, "tax": line_tax,
        })
    if not items:
        raise ValueError("CSV has a header but no item rows")
    subtotal = sum(i["total"] for i in items)
    tax_total = sum(i["tax"] for i in items)
    return items, subtotal, tax_total, subtotal + tax_total


def fmt_qty(qty):
    return f"{qty.normalize():f}" if qty == qty.to_integral() else f"{qty:f}"


def render_md(items, subtotal, tax_total, grand, a):
    has_note = any(i["note"] for i in items)
    out = [f"# INVOICE {a.number}", "",
           f"**From:** {a.seller}", f"**To:** {a.client}",
           f"**Date:** {a.date}", ""]
    cols = ["Item", "Qty", "Price", "Tax %", "Amount"] + (["Note"] if has_note else [])
    out.append("| " + " | ".join(cols) + " |")
    out.append("|" + "---|" * len(cols))
    for i in items:
        row = [i["item"], fmt_qty(i["qty"]), money(i["price"], a.currency),
               f"{i['tax_rate']:g}", money(i["total"], a.currency)]
        if has_note:
            row.append(i["note"])
        out.append("| " + " | ".join(row) + " |")
    out += ["", f"**Subtotal:** {money(subtotal, a.currency)}",
            f"**Tax:** {money(tax_total, a.currency)}",
            f"**Total due:** {money(grand, a.currency)}", ""]
    return "\n".join(out)


def render_txt(items, subtotal, tax_total, grand, a):
    out = [f"INVOICE {a.number}", "",
           f"From: {a.seller}", f"To:   {a.client}", f"Date: {a.date}", ""]
    out.append(f"{'Item':<30} {'Qty':>6} {'Price':>12} {'Tax %':>7} {'Amount':>12}")
    out.append("-" * 71)
    for i in items:
        out.append(f"{i['item']:<30} {fmt_qty(i['qty']):>6} "
                   f"{money(i['price'], a.currency):>12} {i['tax_rate']:>7g} "
                   f"{money(i['total'], a.currency):>12}")
        if i["note"]:
            out.append(f"  note: {i['note']}")
    out.append("-" * 71)
    out.append(f"{'Subtotal:':>58} {money(subtotal, a.currency):>12}")
    out.append(f"{'Tax:':>58} {money(tax_total, a.currency):>12}")
    out.append(f"{'Total due:':>58} {money(grand, a.currency):>12}")
    out.append("")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="Generate an invoice from a CSV of line items.")
    p.add_argument("input", help="input CSV file")
    p.add_argument("-o", "--output", default="invoice.md", help="output file (default invoice.md)")
    p.add_argument("--from", dest="seller", default="Seller", help="seller name")
    p.add_argument("--to", dest="client", default="Client", help="client name")
    p.add_argument("--number", default="INV-001", help="invoice number")
    p.add_argument("--date", default=datetime.date.today().isoformat(),
                   help="invoice date YYYY-MM-DD (default today)")
    p.add_argument("--currency", default="USD",
                   help="currency code (USD/EUR/CNY/GBP/...) or symbol ($ € ¥ £)")
    p.add_argument("--tax", type=Decimal, default=Decimal("0"),
                   help="default tax rate in percent (default 0)")
    p.add_argument("--format", choices=("md", "txt"), default="md",
                   help="output format (default md)")
    args = p.parse_args(argv)
    try:
        items, subtotal, tax_total, grand = load_items(args.input, args.tax)
    except FileNotFoundError:
        print(f"error: input file not found: {args.input}", file=sys.stderr)
        return 2
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    render = render_md if args.format == "md" else render_txt
    text = render(items, subtotal, tax_total, grand, args)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"invoice: {args.output}  total {money(grand, args.currency)} "
          f"({len(items)} items, subtotal {money(subtotal, args.currency)}, "
          f"tax {money(tax_total, args.currency)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
