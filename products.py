# EDIT THIS FILE.
# One entry per class in labels.txt. The key must match the label name (lowercase).
#   price     = price in rupees for ONE item
#   weight_g  = real weight of ONE item in grams (weigh it on a kitchen scale!)
#   aisle / shelf / section = used by the voice navigation
PRODUCTS = {
    "maggi":     {"price": 14,  "weight_g": 70,  "aisle": 3, "shelf": "B", "section": "Instant food"},
    "milk":      {"price": 30,  "weight_g": 520, "aisle": 1, "shelf": "A", "section": "Dairy"},
    "biscuit":   {"price": 10,  "weight_g": 100, "aisle": 4, "shelf": "C", "section": "Snacks"},
    "bru":       {"price": 140, "weight_g": 100, "aisle": 2, "shelf": "A", "section": "Beverages"},
    "olive oil": {"price": 450, "weight_g": 950, "aisle": 5, "shelf": "B", "section": "Cooking oil"},
}

# Other words people might say -> the product key above
ALIASES = {
    "maggie": "maggi", "magi": "maggi", "maggy": "maggi", "noodles": "maggi",
    "biscuits": "biscuit", "cookies": "biscuit",
    "olive": "olive oil", "oil": "olive oil",
    "coffee": "bru",
}
