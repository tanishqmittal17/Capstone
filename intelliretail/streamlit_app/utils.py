def format_price(p):
    try:
        return f"₹{float(p):,.2f}"
    except Exception:
        return "₹0.00"
