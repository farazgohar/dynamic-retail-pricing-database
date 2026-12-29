def apply_adjustment(price, adjust_pct, floor):
    """Apply a percentage rule to a price, never going below the floor."""
    new_price = round(float(price) * (1 + float(adjust_pct) / 100), 2)
    return max(new_price, round(float(floor), 2))
