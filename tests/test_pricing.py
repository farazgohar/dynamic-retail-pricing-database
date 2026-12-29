import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.pricing import apply_adjustment

def test_discount_is_applied():
    assert apply_adjustment(1000, -10, 800) == 900

def test_floor_is_never_broken():
    assert apply_adjustment(1000, -30, 800) == 800

def test_increase_is_applied():
    assert apply_adjustment(1000, 10, 800) == 1100

def test_zero_rule_keeps_price():
    assert apply_adjustment(1234.5, 0, 100) == 1234.5
