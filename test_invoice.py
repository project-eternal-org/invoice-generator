#!/usr/bin/env python3
"""Plain-assert tests for invoice.py. Run: python3 test_invoice.py"""
import os
import subprocess
import sys
import tempfile
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from invoice import load_items, money

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "invoice.py")


def write_csv(tmp, text):
    path = os.path.join(tmp, "items.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def run(args):
    return subprocess.run([sys.executable, TOOL] + args,
                          capture_output=True, text=True)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        # --- totals math incl. tax and rounding edge case (3 x 9.99) ---
        path = write_csv(tmp, "item,qty,price,tax_rate\n"
                              "Widget,3,9.99,10\n"
                              "Service,2,100,0\n")
        items, subtotal, tax_total, grand = load_items(path, Decimal("0"))
        assert items[0]["total"] == Decimal("29.97"), items[0]
        # 29.97 * 10% = 2.997 -> 3.00 (round half up)
        assert items[0]["tax"] == Decimal("3.00"), items[0]
        assert subtotal == Decimal("229.97"), subtotal
        assert tax_total == Decimal("3.00"), tax_total
        assert grand == Decimal("232.97"), grand

        # --- default tax application (no tax_rate column value) ---
        path = write_csv(tmp, "item,qty,price\nThing,1,50\n")
        items, subtotal, tax_total, grand = load_items(path, Decimal("20"))
        assert items[0]["tax_rate"] == Decimal("20")
        assert tax_total == Decimal("10.00"), tax_total
        assert grand == Decimal("60.00"), grand

        # --- per-line tax overrides the default ---
        path = write_csv(tmp, "item,qty,price,tax_rate\nA,1,100,5\nB,1,100,\n")
        items, _, tax_total, _ = load_items(path, Decimal("20"))
        assert items[0]["tax"] == Decimal("5.00"), items[0]
        assert items[1]["tax"] == Decimal("20.00"), items[1]
        assert tax_total == Decimal("25.00"), tax_total

        # --- bad CSV raises a clear error (missing column / bad number) ---
        bad = write_csv(tmp, "item,qty\nA,1\n")
        try:
            load_items(bad, Decimal("0"))
            raise AssertionError("missing-column CSV should have raised")
        except ValueError as e:
            assert "price" in str(e), e
        bad = write_csv(tmp, "item,qty,price\nA,many,10\n")
        try:
            load_items(bad, Decimal("0"))
            raise AssertionError("bad-number CSV should have raised")
        except ValueError as e:
            assert "qty" in str(e), e
        r = run([bad, "-o", os.path.join(tmp, "x.md")])
        assert r.returncode != 0 and "error" in r.stderr, r

        # --- md and txt formats contain expected totals/number ---
        src = write_csv(tmp, "item,qty,price,tax_rate\nWidget,3,9.99,10\n")
        md_out = os.path.join(tmp, "inv.md")
        r = run([src, "-o", md_out, "--from", "Acme Studio", "--to", "Client Co",
                 "--number", "INV-042", "--date", "2026-12-03",
                 "--currency", "USD", "--format", "md"])
        assert r.returncode == 0, r.stderr
        text = open(md_out, encoding="utf-8").read()
        assert "INV-042" in text and "Acme Studio" in text and "Client Co" in text, text
        assert "$29.97" in text and "$3.00" in text and "$32.97" in text, text

        txt_out = os.path.join(tmp, "inv.txt")
        r = run([src, "-o", txt_out, "--number", "INV-043",
                 "--currency", "€", "--format", "txt"])
        assert r.returncode == 0, r.stderr
        text = open(txt_out, encoding="utf-8").read()
        assert "INV-043" in text and "€32.97" in text, text

        # --- currency formatting: code, symbol, plain code ---
        assert money(Decimal("1234.5"), "USD") == "$1,234.50"
        assert money(Decimal("10"), "CNY") == "¥10.00"
        assert money(Decimal("10"), "£") == "£10.00"
        assert money(Decimal("10"), "CHF") == "CHF 10.00"

        # --- bundled sample runs end to end ---
        sample = os.path.join(HERE, "sample_items.csv")
        out = os.path.join(tmp, "sample.md")
        r = run([sample, "-o", out, "--from", "PROJECT ETERNAL",
                 "--to", "Demo Client", "--number", "INV-001"])
        assert r.returncode == 0, r.stderr
        text = open(out, encoding="utf-8").read()
        assert "网站设计" in text and "Total due" in text, text

    print("ALL TESTS PASSED")


if __name__ == "__main__":
    main()
