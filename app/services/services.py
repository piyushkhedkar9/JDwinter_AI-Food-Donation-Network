def categorize_food(food_name):

    food = food_name.lower()

    categories = {
        "Cooked Meals": ["rice", "dal", "roti", "biryani"],
        "Fruits": ["apple", "banana", "mango"],
        "Vegetables": ["tomato", "potato", "onion"],
        "Bakery": ["bread", "cake", "biscuit"],
        "Packaged Food": ["chips", "noodles", "juice"]
    }

    for category, keywords in categories.items():
        if any(word in food for word in keywords):
            return category

    return "Other Food"


def match_ngos(donation, ngos):

    matches = []

    for ngo in ngos:

        score = 50

        if donation.location.lower() in ngo.address.lower():
            score += 30

        if ngo.food_needs.lower() in [
            donation.category.lower(),
            donation.food_name.lower()
        ]:
            score += 20

        matches.append({
            "ngo": ngo.name,
            "score": min(score, 100)
        })

    return sorted(
        matches,
        key=lambda x: x["score"],
        reverse=True
    )