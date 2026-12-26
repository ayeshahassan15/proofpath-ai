"""Curated Python tasks for skills that can be proven by code graded with hidden tests (standard library only).

Reference solutions and typical wrong solutions live in tests/test_seed_challenges.py, which checks that the hidden
tests accept the former and reject the latter.
"""

from __future__ import annotations

BE, ML = "python-backend-developer", "junior-ml-engineer"


def task(slug: str, track: str, skill: str, title: str, description: str, objective: str, instructions: str,
         starter: str, example: str, tests: dict[str, str], *, concepts: list[str], hints: list[str],
         minutes: int = 25, difficulty: int = 2, banned: tuple[str, ...] = ()) -> dict:
    hidden: dict = {"tests": [{"name": name, "code": code} for name, code in tests.items()]}
    if banned:
        hidden["banned_imports"] = ["os", "subprocess", "socket", "shutil", "ctypes", "requests", "urllib", "http",
                                    *banned]
    return {
        "slug": slug, "track": track,
        "spec": {
            "title": title, "description": description, "learning_objective": objective, "challenge_type": "code",
            "skill_slug": skill, "difficulty": difficulty, "language": "python", "instructions": instructions,
            "starter_code": starter, "visible_tests": [{"name": "example", "code": example}],
            "time_estimate_minutes": minutes, "hints": hints, "reference_concepts": concepts,
            "rubric": [{"criterion": "Hidden tests", "description": "Correct on normal and edge cases.",
                        "weight": 0.85, "method": "tests"},
                       {"criterion": "Code quality", "description": "Readable, no unsafe constructs.",
                        "weight": 0.15, "method": "static"}],
            "hidden": hidden,
        },
    }


def raises(expression: str, error: str) -> str:
    return (f"try:\n    {expression}\nexcept {error}:\n    pass\nelse:\n"
            f"    raise AssertionError('expected {error}')")


# One correct slugify and several broken ones, used to test the learner's tests.
SLUGIFY = """
import re
def good(text):
    text = re.sub(r'[^a-z0-9\\s-]', '', text.lower())
    return re.sub(r'[\\s-]+', '-', text).strip('-')
def rejects(broken):
    try:
        check_slugify(broken)
    except AssertionError:
        return True
    return False
"""

TASKS: list[dict] = [
    # ======================================================== BACKEND
    task("be-code-oop-cart", BE, "oop", "Build a shopping cart class",
         "An online shop needs a cart object that protects its own data, and a variant with a discount.",
         "Design classes with validation, a property and inheritance.",
         "Write a class `Cart` with:\n"
         "- `add(name, price, qty=1)`: adds a product. Raise `ValueError` if price is below 0 or qty is below 1. "
         "Adding the same name again increases its quantity; if its price is different, raise `ValueError` and change "
         "nothing.\n"
         "- `remove(name)`: removes the product. Raise `KeyError` if it is not in the cart.\n"
         "- `total`: a read-only property with the sum of price x qty, rounded to 2 decimals.\n"
         "- `len(cart)`: the number of different products.\n\n"
         "Then write `DiscountCart(percent)`, a subclass of `Cart` whose `total` is reduced by that percentage. "
         "Raise `ValueError` if percent is not between 0 and 100.",
         "class Cart:\n    pass\n\n\nclass DiscountCart(Cart):\n    pass\n",
         "cart = Cart()\ncart.add('pen', 1.5, 2)\nassert cart.total == 3.0 and len(cart) == 1",
         {
             "adds products": "c = Cart()\nc.add('pen', 1.5, 2)\nc.add('book', 10)\nassert c.total == 13.0 and len(c) == 2",
             "same product again": "c = Cart()\nc.add('pen', 2)\nc.add('pen', 2, 3)\nassert c.total == 8 and len(c) == 1",
             "different price": "c = Cart()\nc.add('pen', 2)\n" + raises("c.add('pen', 3)", "ValueError")
                                + "\nassert c.total == 2 and len(c) == 1",
             "invalid input": raises("Cart().add('pen', -1)", "ValueError") + "\n"
                              + raises("Cart().add('pen', 1, 0)", "ValueError") + "\nc = Cart()\nc.add('gift', 0)\n"
                              "assert len(c) == 1",
             "remove": "c = Cart()\nc.add('pen', 2)\nc.remove('pen')\nassert c.total == 0 and len(c) == 0\n"
                       + raises("c.remove('pen')", "KeyError"),
             "carts are independent": "a, b = Cart(), Cart()\na.add('pen', 2)\nassert len(b) == 0 and b.total == 0",
             "total is read-only": "c = Cart()\nc.add('pen', 2)\n" + raises("c.total = 0", "AttributeError"),
             "discount": "d = DiscountCart(25)\nd.add('book', 10, 2)\nassert isinstance(d, Cart) and d.total == 15.0 "
                         "and len(d) == 1\nz = DiscountCart(0)\nz.add('a', 0.1, 3)\nassert z.total == 0.3",
             "invalid discount": raises("DiscountCart(101)", "ValueError") + "\n"
                                 + raises("DiscountCart(-1)", "ValueError"),
         }, concepts=["encapsulation", "properties", "inheritance"],
         hints=["Create the dictionary of products in __init__, not in the class body.",
                "In the subclass, super().total gives the total before the discount."], minutes=30),
    task("be-code-recent-cache", BE, "data-structures", "Keep only the most recently used items",
         "A service keeps a small cache in memory and must drop the item that was not used for the longest time.",
         "Combine fast lookup with ordering.",
         "Write a class `RecentCache(capacity)` with:\n"
         "- `get(key)`: returns the value, or `None` if the key is missing. Reading a key counts as using it.\n"
         "- `put(key, value)`: adds or updates a value. This also counts as using it. If the cache is then larger "
         "than `capacity`, remove the item that was used least recently.\n"
         "- `keys()`: a list of the keys from least to most recently used.\n\n"
         "Raise `ValueError` if capacity is below 1.",
         "class RecentCache:\n    def __init__(self, capacity):\n        pass\n",
         "c = RecentCache(2)\nc.put('a', 1)\nc.put('b', 2)\nassert c.get('a') == 1 and c.keys() == ['b', 'a']",
         {
             "get and put": "c = RecentCache(2)\nc.put('a', 1)\nassert c.get('a') == 1 and c.get('x') is None",
             "drops the oldest": "c = RecentCache(2)\nfor k in 'abc':\n    c.put(k, k)\n"
                                 "assert c.get('a') is None and list(c.keys()) == ['b', 'c']",
             "reading counts as use": "c = RecentCache(2)\nc.put('a', 1)\nc.put('b', 2)\nc.get('a')\nc.put('c', 3)\n"
                                      "assert c.get('b') is None and c.get('a') == 1",
             "updating counts as use": "c = RecentCache(2)\nc.put('a', 1)\nc.put('b', 2)\nc.put('a', 9)\nc.put('c', 3)\n"
                                       "assert c.get('a') == 9 and c.get('b') is None and len(list(c.keys())) == 2",
             "missing key changes nothing": "c = RecentCache(2)\nc.put('a', 1)\nc.put('b', 2)\nc.get('zzz')\n"
                                            "assert list(c.keys()) == ['a', 'b']",
             "capacity one": "c = RecentCache(1)\nc.put('a', 1)\nc.put('b', 2)\nassert list(c.keys()) == ['b']",
             "invalid capacity": raises("RecentCache(0)", "ValueError"),
         }, concepts=["dictionaries", "ordering", "LRU cache"],
         hints=["A dict keeps insertion order.", "Removing a key and adding it again moves it to the end."]),
    task("be-code-binary-search", BE, "algorithms", "Find the first event after a time",
         "A log holds millions of sorted timestamps. Reading them one by one is too slow.",
         "Implement a binary search with correct boundaries.",
         "Write `first_at_least(times, target)`. `times` is a list sorted in ascending order and may contain "
         "duplicates. Return the index of the first value that is greater than or equal to `target`, or `len(times)` "
         "if there is none.\n\nThe hidden tests count how many values you read: for 1,000,000 values, at most 25 reads "
         "are allowed. Do not copy or slice the list. The `bisect` module is not allowed.",
         "def first_at_least(times, target):\n    pass\n",
         "assert first_at_least([10, 20, 30], 15) == 1",
         {
             "between values": "assert first_at_least([10, 20, 30], 15) == 1",
             "exact match": "assert first_at_least([10, 20, 30], 20) == 1",
             "first of duplicates": "assert first_at_least([1, 5, 5, 5, 9], 5) == 1",
             "before and after": "assert first_at_least([10, 20], 5) == 0 and first_at_least([10, 20], 25) == 2",
             "small lists": "assert first_at_least([], 1) == 0\nassert first_at_least([3], 3) == 0\n"
                            "assert first_at_least([3], 4) == 1",
             "all positions": "data = list(range(0, 40, 2))\nfor t in range(-1, 41):\n"
                              "    assert first_at_least(data, t) == sum(x < t for x in data)",
             "few reads": "class Log(list):\n    reads = 0\n    def __getitem__(self, i):\n"
                          "        Log.reads += len(range(*i.indices(len(self)))) if isinstance(i, slice) else 1\n"
                          "        return list.__getitem__(self, i)\n    def __iter__(self):\n"
                          "        Log.reads += len(self)\n        return list.__iter__(self)\n"
                          "assert first_at_least(Log(range(1000000)), 765432) == 765432\n"
                          "assert 0 < Log.reads <= 25, f'{Log.reads} values were read'",
         }, concepts=["binary search", "O(log n)"],
         hints=["Keep two borders, low and high, and look at the value in the middle.",
                "On a match, keep searching to the left."], minutes=20, banned=("bisect", "_bisect")),
    task("be-code-write-tests", BE, "testing", "Write tests that catch the bugs",
         "Several people wrote a function that turns titles into web addresses. Only some versions are correct.",
         "Design test cases that cover normal use and edge cases.",
         "`slugify(text)` should turn a title into a web address:\n"
         "- letters become lowercase;\n"
         "- every run of spaces or hyphens becomes one hyphen;\n"
         "- all characters except a-z, 0-9, spaces and hyphens are removed;\n"
         "- the result does not start or end with a hyphen;\n"
         "- if nothing is left, the result is an empty string.\n\n"
         "Do not write slugify. Write `check_slugify(slugify)`, which tests the function it receives with `assert` "
         "statements. It must finish without an error for a correct version and raise `AssertionError` for a broken "
         "one. The hidden tests run it against a correct version and several broken ones.",
         "def check_slugify(slugify):\n    assert slugify(\"Hello\") == \"hello\"\n",
         "assert callable(check_slugify)",
         {
             "accepts a correct version": SLUGIFY + "check_slugify(good)\nassert rejects(lambda t: t)",
             "catches missing lowercase": SLUGIFY + "import re\nassert rejects(lambda t: "
                                                    "re.sub(r'[\\s-]+', '-', re.sub(r'[^A-Za-z0-9\\s-]', '', t)).strip('-'))",
             "catches repeated hyphens": SLUGIFY + "import re\nassert rejects(lambda t: "
                                                   "re.sub(r'[^a-z0-9\\s-]', '', t.lower()).strip(' -').replace(' ', '-'))",
             "catches kept punctuation": SLUGIFY + "import re\nassert rejects(lambda t: "
                                                   "re.sub(r'[\\s-]+', '-', t.lower()).strip('-'))",
             "catches hyphens at the ends": SLUGIFY + "import re\nassert rejects(lambda t: "
                                                      "re.sub(r'[\\s-]+', '-', re.sub(r'[^a-z0-9\\s-]', '', t.lower())))",
             "catches removed digits": SLUGIFY + "import re\nassert rejects(lambda t: "
                                                 "re.sub(r'[\\s-]+', '-', re.sub(r'[^a-z\\s-]', '', t.lower())).strip('-'))",
             "catches a wrong empty result": SLUGIFY + "assert rejects(lambda t: good(t) or 'untitled')",
         }, concepts=["edge cases", "assertions", "mutation testing"],
         hints=["Write at least one assert per rule.", "What should happen with \"  Hello   World! \" and with \"!!!\"?"]),
    # ======================================================== ML
    task("ml-code-linear-algebra", ML, "linear-algebra", "Matrix product and cosine similarity",
         "Write two basic operations yourself, without NumPy.",
         "Understand matrix multiplication, dot products and norms.",
         "Matrices are lists of rows, vectors are lists of numbers.\n"
         "- `matmul(a, b)`: returns the matrix product. Raise `ValueError` if the number of columns of `a` is not the "
         "number of rows of `b`.\n"
         "- `cosine(u, v)`: returns the cosine similarity: the dot product divided by the product of both lengths "
         "(Euclidean norms), rounded to 4 decimals. Return 0.0 if one vector contains only zeros.",
         "def matmul(a, b):\n    pass\n\n\ndef cosine(u, v):\n    pass\n",
         "assert matmul([[1, 2], [3, 4]], [[1], [1]]) == [[3], [7]]",
         {
             "square matrices": "assert matmul([[1, 2], [3, 4]], [[5, 6], [7, 8]]) == [[19, 22], [43, 50]]",
             "other shapes": "assert matmul([[1, 2, 3]], [[1], [2], [3]]) == [[14]]\n"
                             "assert matmul([[1], [2]], [[3, 4, 5]]) == [[3, 4, 5], [6, 8, 10]]",
             "identity": "m = [[2, -1], [0, 5]]\nassert matmul(m, [[1, 0], [0, 1]]) == m",
             "shape mismatch": raises("matmul([[1, 2]], [[1, 2]])", "ValueError"),
             "same and opposite direction": "assert cosine([1, 2], [2, 4]) == 1.0 and cosine([1, 0], [-3, 0]) == -1.0",
             "general angle": "assert cosine([1, 0], [0, 7]) == 0 and cosine([3, 4], [4, 3]) == 0.96\n"
                              "assert cosine([1, 1], [1, 0]) == 0.7071",
             "zero vector": "assert cosine([0, 0], [1, 2]) == 0.0",
         }, concepts=["matrix multiplication", "dot product", "norm"],
         hints=["Entry (i, j) is the dot product of row i of a and column j of b.", "zip(*b) gives the columns of b."],
         minutes=20),
    task("ml-code-point-in-time-features", ML, "feature-engineering", "Build features without looking into the future",
         "A model predicts on a certain day whether a customer will buy again. Its features may only use earlier "
         "orders.",
         "Create aggregate and date features and avoid target leakage.",
         "Write `customer_features(orders, cutoff)`. `orders` is a list of dicts with `customer`, `date` "
         "('YYYY-MM-DD') and `amount`, in any order. `cutoff` is a date in the same format.\n\n"
         "Use only orders dated before the cutoff, not on it. Return a dict: customer -> dict with\n"
         "- `orders`: number of orders;\n- `avg_amount`: average amount, rounded to 2 decimals;\n"
         "- `days_since_last`: days from the last order to the cutoff.\n\n"
         "Leave out customers who have no order before the cutoff.",
         "from datetime import date\n\n\ndef customer_features(orders, cutoff):\n    pass\n",
         "orders = [{'customer': 'A', 'date': '2024-01-01', 'amount': 10}]\n"
         "assert customer_features(orders, '2024-01-11') == {'A': {'orders': 1, 'avg_amount': 10, 'days_since_last': 10}}",
         {
             "aggregates": "o = [{'customer': 'A', 'date': '2024-01-01', 'amount': 10}, "
                           "{'customer': 'A', 'date': '2024-01-05', 'amount': 15}]\n"
                           "assert customer_features(o, '2024-01-11') == "
                           "{'A': {'orders': 2, 'avg_amount': 12.5, 'days_since_last': 6}}",
             "ignores future orders": "o = [{'customer': 'A', 'date': '2024-01-01', 'amount': 10}, "
                                      "{'customer': 'A', 'date': '2024-03-01', 'amount': 990}]\n"
                                      "assert customer_features(o, '2024-02-01')['A'] == "
                                      "{'orders': 1, 'avg_amount': 10, 'days_since_last': 31}",
             "ignores the cutoff day": "o = [{'customer': 'A', 'date': '2024-02-01', 'amount': 5}]\n"
                                       "assert customer_features(o, '2024-02-01') == {}",
             "unsorted orders": "o = [{'customer': 'A', 'date': '2024-01-09', 'amount': 1}, "
                                "{'customer': 'A', 'date': '2024-01-02', 'amount': 2}]\n"
                                "assert customer_features(o, '2024-01-10')['A']['days_since_last'] == 1",
             "several customers": "o = [{'customer': 'A', 'date': '2024-02-28', 'amount': 1}, "
                                  "{'customer': 'B', 'date': '2023-12-31', 'amount': 2}]\n"
                                  "r = customer_features(o, '2024-03-01')\nassert set(r) == {'A', 'B'} and "
                                  "r['A']['days_since_last'] == 2 and r['B']['days_since_last'] == 61",
             "rounding and empty input": "o = [{'customer': 'A', 'date': '2024-01-01', 'amount': a} for a in (1, 1, 2)]\n"
                                         "assert customer_features(o, '2024-01-02')['A']['avg_amount'] == 1.33\n"
                                         "assert customer_features([], '2024-01-02') == {}",
         }, concepts=["aggregate features", "recency", "target leakage"],
         hints=["Filter by date before you group.", "date.fromisoformat turns the text into a date."]),
    task("ml-code-knn-baseline", ML, "supervised-learning", "Train a k-NN classifier and beat the baseline",
         "A model is only useful if it does better than always guessing the most common class.",
         "Implement a classifier and compare it with a baseline on separate test data.",
         "- `knn_predict(train_X, train_y, X, k)`: for each row of `X`, find the `k` nearest training rows (Euclidean "
         "distance; on equal distance, the row that comes first in the training data wins) and return the most common "
         "label. If labels are tied, return the tied label whose nearest neighbour is closest.\n"
         "- `compare(train_y, test_y, predictions)`: returns a dict with `model` (accuracy of the predictions), "
         "`baseline` (accuracy of always predicting the most common label of the training data; if tied, the smallest "
         "label) and `better` (True if the model's accuracy is higher). Round both accuracies to 3 decimals.",
         "def knn_predict(train_X, train_y, X, k):\n    pass\n\n\ndef compare(train_y, test_y, predictions):\n    pass\n",
         "assert knn_predict([[0], [10]], ['a', 'b'], [[1], [9]], 1) == ['a', 'b']",
         {
             "nearest neighbour": "assert knn_predict([[0, 0], [5, 5]], [0, 1], [[1, 1], [4, 4]], 1) == [0, 1]",
             "majority of three": "assert knn_predict([[0], [1], [2], [3]], [1, 0, 0, 1], [[0.1]], 3) == [0]",
             "tied labels": "assert knn_predict([[4], [1]], ['b', 'a'], [[0]], 2) == ['a']\n"
                            "assert knn_predict([[1], [2], [3], [4]], ['z', 'a', 'a', 'z'], [[0]], 4) == ['z']",
             "equal distance": "assert knn_predict([[1], [-1]], ['y', 'x'], [[0]], 1) == ['y']",
             "all dimensions count": "assert knn_predict([[0, 9], [3, 0]], ['far', 'near'], [[0, 0]], 1) == ['near']",
             "comparison": "assert compare([0, 0, 1], [0, 1, 1], [0, 1, 0]) == "
                           "{'model': 0.667, 'baseline': 0.333, 'better': True}",
             "baseline comes from training": "assert compare([1, 1, 0], [0, 0, 1], [0, 0, 0]) == "
                                             "{'model': 0.667, 'baseline': 0.333, 'better': True}",
             "not better": "r = compare([1, 0], [0, 0, 1, 1], [1, 1, 1, 1])\n"
                           "assert r == {'model': 0.5, 'baseline': 0.5, 'better': False}",
         }, concepts=["k-nearest neighbours", "baseline", "accuracy"],
         hints=["sorted() keeps the original order of equal items.",
                "Go through the neighbours from near to far and return the first label with the highest count."],
         minutes=35, difficulty=3),
    task("ml-code-regression-line", ML, "regression", "Fit a line and measure its error",
         "Predict delivery time from distance with simple linear regression, without a library.",
         "Fit by least squares and evaluate with MAE, RMSE and R².",
         "- `fit_line(x, y)`: returns `(slope, intercept)` of the least-squares line, each rounded to 4 decimals. "
         "Raise `ValueError` if all x values are equal.\n"
         "- `evaluate(y_true, y_pred)`: returns a dict with `mae`, `rmse` and `r2`, each rounded to 3 decimals. "
         "R² is 1 - (sum of squared errors) / (sum of squared differences from the mean of y_true). Return 0.0 for r2 "
         "if all y_true values are equal.",
         "def fit_line(x, y):\n    pass\n\n\ndef evaluate(y_true, y_pred):\n    pass\n",
         "assert fit_line([0, 1, 2], [1, 3, 5]) == (2, 1)",
         {
             "exact line": "assert tuple(fit_line([0, 1, 2], [1, 3, 5])) == (2, 1)",
             "noisy points": "assert tuple(fit_line([1, 2, 3, 4], [2, 3, 5, 6])) == (1.4, 0.5)",
             "falling line": "assert tuple(fit_line([2, 4, 6], [9, 5, 1])) == (-2, 13)",
             "equal x values": raises("fit_line([3, 3], [1, 2])", "ValueError"),
             "errors": "assert evaluate([1, 2, 3, 4], [1, 2, 3, 8]) == {'mae': 1, 'rmse': 2, 'r2': -2.2}",
             "perfect": "assert evaluate([1, 2, 3], [1, 2, 3]) == {'mae': 0, 'rmse': 0, 'r2': 1}",
             "mean prediction": "assert evaluate([1, 2, 3], [2, 2, 2]) == {'mae': 0.667, 'rmse': 0.816, 'r2': 0}",
             "constant target": "assert evaluate([5, 5], [4, 6]) == {'mae': 1, 'rmse': 1, 'r2': 0}",
         }, concepts=["least squares", "MAE", "RMSE", "R²"],
         hints=["slope = sum((x - mean_x) * (y - mean_y)) / sum((x - mean_x) ** 2)",
                "R² can be negative when the model is worse than the mean."]),
    task("ml-code-kmeans", ML, "clustering", "Write k-means yourself",
         "Group customers by two numbers, starting from given centres.",
         "Understand the two repeated steps of k-means.",
         "Write `kmeans(points, centers, max_iter=100)`. Points and centres are lists of numbers of equal length.\n\n"
         "Repeat: (1) give each point the index of its nearest centre by Euclidean distance (on equal distance, the "
         "lowest index); (2) move each centre to the mean of its points. A centre without points stays where it is. "
         "Stop when no centre moves, or after `max_iter` rounds.\n\n"
         "Return `(labels, centers)`: the index of the nearest final centre for each point, and the final centres with "
         "every number rounded to 3 decimals. Do not change the input lists.",
         "def kmeans(points, centers, max_iter=100):\n    pass\n",
         "labels, centers = kmeans([[0, 0], [0, 2], [9, 9]], [[0, 0], [9, 9]])\n"
         "assert labels == [0, 0, 1] and [list(c) for c in centers] == [[0, 1], [9, 9]]",
         {
             "two groups": "l, c = kmeans([[0, 0], [0, 2], [9, 9], [9, 11]], [[0, 0], [9, 9]])\n"
                           "assert list(l) == [0, 0, 1, 1] and [list(x) for x in c] == [[0, 1], [9, 10]]",
             "needs several rounds": "l, c = kmeans([[1], [2], [3], [10], [11], [12]], [[1], [2]])\n"
                                     "assert list(l) == [0, 0, 0, 1, 1, 1] and [list(x) for x in c] == [[2], [11]]",
             "stops after max_iter": "l, c = kmeans([[1], [2], [3], [10], [11], [12]], [[1], [2]], max_iter=1)\n"
                                     "assert [list(x) for x in c] == [[1], [7.6]] and list(l) == [0, 0, 0, 1, 1, 1]",
             "equal distance": "l, c = kmeans([[0], [2], [1]], [[0], [2]], max_iter=1)\n"
                               "assert [list(x) for x in c] == [[0.5], [2]]",
             "empty cluster": "l, c = kmeans([[0], [1]], [[0], [50]])\n"
                              "assert list(l) == [0, 0] and [list(x) for x in c] == [[0.5], [50]]",
             "input is unchanged": "p, s = [[0], [4]], [[1], [3]]\nkmeans(p, s)\nassert p == [[0], [4]] and s == [[1], [3]]",
         }, concepts=["k-means", "centroids", "convergence"],
         hints=["Write one helper that returns the label of a point.",
                "Assign the labels once more after the last move."], minutes=30),
    task("ml-code-permutation-importance", ML, "model-explainability", "Measure which features a model uses",
         "A bank wants to know which inputs its model really depends on.",
         "Implement permutation importance for any model.",
         "Write `permutation_importance(predict, X, y, order)`. `predict` takes a list of rows and returns a list of "
         "labels. `order` is a list of row numbers used to shuffle.\n\n"
         "For each column: make a copy of `X` in which row i has that column's value from row `order[i]`, and all "
         "other columns are unchanged. The importance is the accuracy on `X` minus the accuracy on the copy.\n\n"
         "Return the list of importances, one per column, rounded to 4 decimals. Do not change `X`.",
         "def permutation_importance(predict, X, y, order):\n    pass\n",
         "model = lambda rows: [int(r[0] > 5) for r in rows]\n"
         "assert permutation_importance(model, [[1, 7], [9, 7]], [0, 1], [1, 0]) == [1.0, 0.0]",
         {
             "used and unused feature": "m = lambda rows: [int(r[0] > 5) for r in rows]\n"
                                        "assert permutation_importance(m, [[1, 3], [9, 4]], [0, 1], [1, 0]) == [1, 0]",
             "partial drop": "m = lambda rows: [int(r[1] > 5) for r in rows]\nX = [[0, 1], [0, 2], [0, 8], [0, 9]]\n"
                             "assert permutation_importance(m, X, [0, 0, 1, 1], [0, 2, 1, 3]) == [0, 0.5]",
             "imperfect model": "m = lambda rows: [int(r[0] > 5) for r in rows]\nX = [[1], [2], [9]]\n"
                                "assert permutation_importance(m, X, [0, 1, 1], [2, 1, 0]) == [0.6667]",
             "can be negative": "m = lambda rows: [int(r[0] > 5) for r in rows]\n"
                                "assert permutation_importance(m, [[1], [9]], [1, 0], [1, 0]) == [-1]",
             "one column at a time": "m = lambda rows: [int(r[0] > 5 and r[1] > 5) for r in rows]\n"
                                     "X = [[9, 9], [1, 9], [9, 1], [9, 9]]\n"
                                     "assert permutation_importance(m, X, [1, 0, 0, 1], [1, 2, 3, 0]) == [0.5, 0.25]",
             "input is unchanged": "X = [[1, 2], [3, 4]]\n"
                                   "permutation_importance(lambda rows: [0 for _ in rows], X, [0, 0], [1, 0])\n"
                                   "assert X == [[1, 2], [3, 4]]",
         }, concepts=["permutation importance", "model-agnostic explanation"],
         hints=["Calculate the normal accuracy once.", "list(row) copies a row."]),
    task("ml-code-drift-psi", ML, "model-monitoring", "Detect drift in production data",
         "A model was trained last year. Check whether today's inputs still look like the training data.",
         "Compare two distributions with the population stability index (PSI).",
         "Both functions support a drift alert.\n"
         "- `psi(expected, actual)`: both are lists with the number of rows per bin, in the same bins. Turn each list "
         "into shares of its total and replace a share of 0 with 0.0001. Return the sum over all bins of "
         "(actual - expected) x ln(actual / expected), rounded to 4 decimals. Raise `ValueError` if the lists have "
         "different lengths or one of them has a total of 0.\n"
         "- `drift_level(value)`: returns 'stable' below 0.1, 'watch' from 0.1 and below 0.25, and 'alert' from 0.25.",
         "import math\n\n\ndef psi(expected, actual):\n    pass\n\n\ndef drift_level(value):\n    pass\n",
         "assert psi([50, 50], [50, 50]) == 0 and drift_level(0.02) == 'stable'",
         {
             "no drift": "assert psi([50, 50], [50, 50]) == 0",
             "different totals": "assert psi([10, 30], [100, 300]) == 0",
             "drift": "assert psi([50, 50], [80, 20]) == 0.4159",
             "small drift": "assert psi([25, 25, 25, 25], [30, 25, 25, 20]) == 0.0203",
             "empty bin": "assert psi([50, 50], [100, 0]) == 4.6043",
             "invalid input": raises("psi([1, 2], [1])", "ValueError") + "\n" + raises("psi([0, 0], [1, 1])", "ValueError")
                              + "\n" + raises("psi([1, 1], [0, 0])", "ValueError"),
             "levels": "assert [drift_level(v) for v in (0, 0.0999, 0.1, 0.2499, 0.25, 3)] == "
                       "['stable', 'stable', 'watch', 'watch', 'alert', 'alert']",
         }, concepts=["data drift", "population stability index", "alert thresholds"],
         hints=["Calculate the shares first, then replace zeros.", "zip pairs the bins of both lists."], minutes=20),
]
