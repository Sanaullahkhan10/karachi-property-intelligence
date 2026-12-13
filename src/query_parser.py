"""Turn a plain English property search into structured fields.

Rule based: no model and no listing data. It reads money (thousand, lakh, crore, arab,
million) as PKR, sizes in sq yd or sq ft, the purpose, the property type, area names and
stated needs. Anything it cannot read safely becomes a warning, never a guess.
"""
import difflib
import re
from dataclasses import dataclass, field

from format_utils import round_half_up
from parsing_utils import PRICE_MULTIPLIERS, SQ_FT_PER_SQ_YD

# A need the user names gets this recommender weight. The value is not tuned.
STATED_NEED_WEIGHT = 2.0

MONEY_UNITS = {
    "k": PRICE_MULTIPLIERS["thousand"],
    "thousand": PRICE_MULTIPLIERS["thousand"],
    "lakh": PRICE_MULTIPLIERS["lakh"],
    "lakhs": PRICE_MULTIPLIERS["lakh"],
    "lac": PRICE_MULTIPLIERS["lakh"],
    "lacs": PRICE_MULTIPLIERS["lakh"],
    "million": 1_000_000,
    "cr": PRICE_MULTIPLIERS["crore"],
    "crore": PRICE_MULTIPLIERS["crore"],
    "crores": PRICE_MULTIPLIERS["crore"],
    "arab": PRICE_MULTIPLIERS["arab"],
}
UNIT_MONEY = re.compile(
    r"\b(\d+(?:\.\d+)?) ?(thousand|lakhs|lakh|lacs|lac|million|crores|crore|cr|arab|k)\b"
)
# Numbers without a unit word count as PKR only with a currency word or with 5+ digits.
PLAIN_MONEY = [
    re.compile(r"\b(?:rs|pkr|rupees) ?(\d+)\b"),
    re.compile(r"\b(\d+) ?(?:rs|pkr|rupees)\b"),
    re.compile(r"\b([1-9]\d{4,9})\b"),  # not phone numbers
]
BARE_BUDGET = re.compile(
    r"\b(?:under|below|budget|max|maximum|upto|up to|within)(?: of| is)? (\d{1,4}(?:\.\d+)?)\b"
)

SQ_YD_SIZE = re.compile(r"\b(\d+(?:\.\d+)?) ?(?:(?:sq|square) ?)?(?:yards?|yds?|gaz)\b")
SQ_FT_SIZE = re.compile(r"\b(\d+(?:\.\d+)?) ?(?:sq|square) ?(?:feet|foot|ft)\b")
LOCAL_UNITS = re.compile(r"(?:\b\d+(?:\.\d+)? ?)?\b(?:marlas?|kanals?)\b")
BEDROOMS = re.compile(r"\b(\d{1,2}) ?(?:bed ?rooms?|beds?|bhk|br)\b")

# Phrases with a rent word that really describe a buyer (they are read first).
BUYER_YIELD = re.compile(r"\b(?:rental (?:yield|income|returns?)|rent income|rent out)\b")
INSTALLMENTS = re.compile(r"\b(?:(?:monthly|easy) )?(?:installments?|instalments?)\b")
RENT_WORDS = re.compile(r"\b(?:rent|rental|renting|tenant|lease|per month|monthly)\b")
SALE_WORDS = re.compile(r"\b(?:buy|buying|purchase|sale|invest|investment|investing)\b")

TYPE_WORDS = {
    "flat": re.compile(r"\b(?:flats?|apartments?|studio)\b"),
    "house": re.compile(r"\b(?:houses?|bungalows?|villas?|townhouse)\b"),
    "portion": re.compile(r"\bportions?\b"),
    "plot": re.compile(r"\b(?:plots?|land)\b"),
}
# "near my office" is a location hint, not a request for an office
NOT_COVERED = re.compile(
    r"\b(?<!near )(?<!my )(?:farm ?house|penthouse|shops?|offices?|warehouses?|factory|"
    r"room(?= (?:for|on) rent))\b"
)

NEED_WORDS = {
    "low_price": re.compile(
        r"\b(?:cheap|cheaper|cheapest|affordable|economical|inexpensive|low priced?|"
        r"low budget|budget friendly)\b"
    ),
    "yield": re.compile(r"\b(?:yield|rental (?:income|returns?)|rent income|rent out)\b"),
    "growth": re.compile(r"\b(?:growth|appreciation|capital gains?|invest|investment|investing)\b"),
    "central": re.compile(
        r"\b(?:central|downtown|city cent(?:er|re)|(?:near|close to)(?: the)? cent(?:er|re))\b"
    ),
}

# Everyday words that are part of some area names: they never trigger a name suggestion.
COMMON_WORDS = {
    "apartments", "area", "association", "audit", "avenue", "bank", "block", "capital",
    "central", "city", "civil", "colony", "commercial", "complex", "cooperative",
    "department", "dreams", "employees", "extension", "federal", "foundation", "garden",
    "golf", "government", "hills", "house", "housing", "ideal", "karachi", "lines",
    "merchant", "navy", "north", "paradise", "phase", "point", "precinct", "radio",
    "residency", "road", "sector", "society", "sports", "state", "town", "towers", "view",
    "views", "villas", "with", "zone",
}
# Words after "in" or "near" that are not a place name
NOT_PLACES = {
    "airport", "any", "beach", "best", "budget", "cash", "center", "centre", "city",
    "college", "condition", "family", "front", "good", "hospital", "karachi", "main", "market",
    "masjid", "metro", "mind", "mosque", "nice", "office", "park", "price", "quiet",
    "range", "safe", "school", "schools", "sea", "some", "station", "the", "total",
    "university",
}


@dataclass
class ParsedQuery:
    """What was understood from one search text. None or empty means not stated."""

    purpose: str | None = None
    type_group: str | None = None
    budget_pkr: int | None = None
    size_sq_yd: float | None = None
    bedrooms: int | None = None
    places: list = field(default_factory=list)
    areas: list = field(default_factory=list)
    needs: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    place_problems: list = field(default_factory=list)

    def missing_fields(self):
        """Names of the fields the recommender needs that were not found."""
        needed = ["purpose", "type_group", "budget_pkr"]
        return [name for name in needed if getattr(self, name) is None]

    def weights(self):
        """Weight changes for recommend_areas, from the stated needs."""
        return {need: STATED_NEED_WEIGHT for need in self.needs}


def normalise(text):
    """Lower case, simple spacing and one spelling, so queries and area names compare."""
    text = str(text).lower()
    # Commas inside numbers go away (45,000) and .5 becomes 0.5
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    text = re.sub(r"(?<![a-z0-9])\.(?=\d)", "0.", text)
    # Block labels such as 10-a or 13-d2 stay together as one word
    text = re.sub(r"\b(\d+)-([a-z]\d?)\b", r"\1\2", text)
    # Gulshan-e-Iqbal and gulshan iqbal are the same name
    text = re.sub(r"\b(gulshan|gulistan|gulzar|shahra|shahrah)[\s-]*e[\s-]+", r"\1 ", text)
    # Keep letters, digits and decimal points only
    text = re.sub(r"[^a-z0-9.]+", " ", text)
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
    text = re.sub(r"\b(phase|block|sector|precinct)(\d)", r"\1 \2", text)
    # Common other spellings
    text = re.sub(r"\bph ?(\d)", r"phase \1", text)
    text = re.sub(r"\bblock (\d+) ([a-z]\d)\b", r"block \1\2", text)
    text = re.sub(r"\bshahrah\b", "shahra", text)
    text = re.sub(r"\bjohar\b", "jauhar", text)
    text = re.sub(r"(?<!gulistan )\bjauhar\b", "gulistan jauhar", text)
    text = re.sub(r"\bf ?b area\b", "federal b area", text)
    text = re.sub(r"\bdefence\b(?! view)", "dha", text)
    text = re.sub(r"\bdha(?: dha)+\b", "dha", text)
    # "bahria" alone means Bahria Town
    other_bahria = r"(?! (?:town|apartments|golf|hills|paradise|sports))"
    text = re.sub(r"\bbahria\b" + other_bahria, "bahria town", text)
    return " ".join(text.split())


def name_variants(name):
    """Other ways people write one area name (normalised)."""
    variants = set()
    # "North Nazimabad - Block F" is also written "Block F North Nazimabad"
    parts = name.split(" - ")
    if len(parts) == 2:
        variants.add(normalise(parts[1] + " " + parts[0]))
        if parts[1].startswith("Precinct "):
            variants.add(normalise(parts[1]))
    elif " Block " in name:
        parent, block = name.split(" Block ", 1)
        variants.add(normalise("Block " + block + " " + parent))

    # "DHA Phase 6" is also written "Phase 6 DHA"
    if name.startswith("DHA Phase "):
        variants.add(normalise(name.removeprefix("DHA ") + " DHA"))

    # Endings that people often leave out
    full = normalise(name)
    for ending in [" karachi", " cooperative housing society", " society", " road", " area"]:
        if not full.endswith(ending):
            continue
        short = full[: -len(ending)]
        if ending == " cooperative housing society":
            variants.add(short + " society")
        if ending == " area" and not short.endswith("commercial"):
            continue
        if len(short) >= 3 and short not in COMMON_WORDS:
            variants.add(short)
    return variants


def place_names(area_roots):
    """All area names, plus parent area names that are not areas themselves."""
    names = set(area_roots)
    known_lower = {name.lower() for name in names}
    for root in set(area_roots.values()):
        if isinstance(root, str) and root.lower() not in known_lower:
            names.add(root)
    return names


def build_name_index(area_roots):
    """Map every written form of an area or parent area to the names it can mean.

    area_roots is a dict {area name: parent area name}.
    """
    names = place_names(area_roots)

    # Full names first: a short form never replaces a real full name
    index = {}
    for name in sorted(names):
        index.setdefault(normalise(name), set()).add(name)
    full_names = set(index)
    for name in sorted(names):
        for variant in name_variants(name):
            if variant not in full_names:
                index.setdefault(variant, set()).add(name)
    return index


def expand_place(place, area_roots):
    """Return the area itself and every area under it (blocks, sectors, precincts)."""
    low = place.lower()
    base = low.removesuffix(" karachi")
    found = []
    for area, root in area_roots.items():
        text = area.lower()
        parent = root.lower() if isinstance(root, str) else ""
        same = text == low or parent == low
        below = text.startswith((base + " - ", base + " block "))
        if same or below or parent.startswith(base + " - "):
            found.append(area)
    return sorted(found)


def match_places(text, area_roots, parsed):
    """Find area names in the text, longest first. Return the text without them."""
    index = build_name_index(area_roots)
    words = text.split()
    used = [False] * len(words)
    longest = max((len(key.split()) for key in index), default=0)

    for length in range(longest, 0, -1):
        for start in range(len(words) - length + 1):
            end = start + length
            if any(used[start:end]):
                continue
            key = " ".join(words[start:end])
            if key not in index:
                continue
            used[start:end] = [True] * length
            options = sorted(index[key])
            before = words[max(0, start - 2) : start]
            if before[-1:] in (["not"], ["except"], ["outside"], ["without"]) or before == [
                "not",
                "in",
            ]:
                flag_place(parsed, "leaving out an area is not supported: " + options[0])
            elif len(options) > 1:
                flag_place(parsed, key + " could mean: " + ", ".join(options))
            elif options[0] not in parsed.places:
                parsed.places.append(options[0])

    for place in parsed.places:
        for area in expand_place(place, area_roots):
            if area not in parsed.areas:
                parsed.areas.append(area)

    # A | stands where a name was, so numbers on both sides are never joined
    rest = []
    for position, word in enumerate(words):
        if not used[position]:
            rest.append(word)
        elif not rest or rest[-1] != "|":
            rest.append("|")
    return " ".join(rest)


def take(pattern, text):
    """Return every match of a pattern and the text with those matches blanked."""
    matches = list(pattern.finditer(text))
    return matches, pattern.sub(" | ", text)


def read_size(text, parsed):
    """Read a size as sq yd. Marla and kanal are never converted."""
    local, text = take(LOCAL_UNITS, text)
    if local:
        parsed.warnings.append("marla and kanal are not converted: give sq yd or sq ft")
    yards, text = take(SQ_YD_SIZE, text)
    feet, text = take(SQ_FT_SIZE, text)
    sizes = {round_half_up(float(match.group(1)), 2) for match in yards}
    sizes |= {round_half_up(float(match.group(1)) / SQ_FT_PER_SQ_YD, 2) for match in feet}
    sizes.discard(0.0)
    if len(sizes) == 1:
        parsed.size_sq_yd = sizes.pop()
    elif len(sizes) > 1:
        parsed.warnings.append("several sizes found: none is used")
    return text


def read_budget(text, parsed):
    """Read the budget in PKR. With several amounts the largest one is the budget."""
    amounts = []
    matches = list(UNIT_MONEY.finditer(text))
    previous = None
    for match in matches:
        value = float(match.group(1)) * MONEY_UNITS[match.group(2)]
        # "1 crore 50 lakh" is one amount: a smaller unit right after a bigger one
        joined = False
        if previous is not None:
            between = text[previous.end() : match.start()].strip()
            smaller = MONEY_UNITS[match.group(2)] < MONEY_UNITS[previous.group(2)]
            and_joins = between == "and" and "between" not in text.split()
            joined = smaller and (between == "" or and_joins)
        if joined:
            amounts[-1] += value
        else:
            amounts.append(value)
        previous = match
    text = UNIT_MONEY.sub(" | ", text)
    for pattern in PLAIN_MONEY:
        found, text = take(pattern, text)
        amounts += [float(match.group(1)) for match in found]

    values = sorted({int(round_half_up(value, 0)) for value in amounts if value > 0})
    if values:
        parsed.budget_pkr = values[-1]
        if len(values) > 1:
            parsed.warnings.append("several amounts found: the largest is used as the budget")
    elif BARE_BUDGET.search(text):
        parsed.warnings.append("write the budget with a unit, for example 80 lakh or 2 crore")
    return text


def read_purpose_type_needs(text, parsed):
    """Read needs, purpose and property type. Return the words that are left."""
    parsed.needs = [need for need, pattern in NEED_WORDS.items() if pattern.search(text)]

    other, text = take(NOT_COVERED, text)
    for match in other:
        parsed.warnings.append("not covered: " + match.group(0))

    buyer_phrases, text = take(BUYER_YIELD, text)
    installments, text = take(INSTALLMENTS, text)
    if installments:
        parsed.warnings.append("installment plans are not covered")
    rent, text = take(RENT_WORDS, text)
    sale, text = take(SALE_WORDS, text)
    if rent and (sale or buyer_phrases):
        parsed.warnings.append("both buying and renting mentioned: choose one")
    elif rent:
        parsed.purpose = "rent"
    elif sale or buyer_phrases:
        parsed.purpose = "sale"

    commercial = re.search(r"\bcommercial\b", text) is not None
    found = []
    for type_group, pattern in TYPE_WORDS.items():
        matches, text = take(pattern, text)
        if matches:
            found.append(type_group)
    # "portion of a house" is a portion
    if "portion" in found and "house" in found:
        found.remove("house")
    if commercial:
        parsed.warnings.append("commercial property is not covered")
        found = []
    if len(found) == 1:
        parsed.type_group = found[0]
    elif len(found) > 1:
        parsed.warnings.append("more than one property type: " + ", ".join(found))
    return text


# Words that end a place phrase such as "in tariq road for sale"
PLACE_STOP_WORDS = {
    "above",
    "and",
    "around",
    "below",
    "budget",
    "buy",
    "for",
    "max",
    "on",
    "only",
    "or",
    "per",
    "rent",
    "sale",
    "to",
    "under",
    "with",
    "within",
}


def flag_place(parsed, message):
    """Record a problem with a place the person named. The search must not run on it."""
    parsed.warnings.append(message)
    parsed.place_problems.append(message)


def add_name_hints(text, area_roots, parsed):
    """Flag words that look like part of an area name, a typing mistake or an unknown place."""
    unmatched = re.findall(r"\b(?:phase|block|sector|precinct|zone) [a-z0-9]+\b", text)
    for label in unmatched:
        flag_place(parsed, "not matched to an area: " + label)

    word_names = {}
    for name in place_names(area_roots):
        for word in normalise(name).split():
            if len(word) >= 4 and word.isalpha() and word not in COMMON_WORDS:
                word_names.setdefault(word, set()).add(name)

    hinted = False
    for word in text.split():
        if len(word) < 4 or not word.isalpha() or word in COMMON_WORDS:
            continue
        key = word
        if key not in word_names:
            close = difflib.get_close_matches(word, sorted(word_names), n=1, cutoff=0.8)
            if len(word) < 5 or not close:
                continue
            key = close[0]
        # Short names first, so parent areas come before their blocks
        names = sorted(word_names[key], key=lambda name: (len(name), name))[:4]
        flag_place(parsed, word + ": did you mean " + ", ".join(names) + "?")
        hinted = True

    # A place we have no numbers for must not be dropped silently
    if not parsed.places and not hinted:
        for found in re.finditer(r"\b(?:in|near) ([a-z]{3,}(?: [a-z]{3,}){0,2})\b", text):
            phrase = []
            for word in found.group(1).split():
                if word in PLACE_STOP_WORDS:
                    break
                phrase.append(word)
            if phrase and phrase[0] not in NOT_PLACES | COMMON_WORDS:
                flag_place(parsed, "no area stats found for: " + " ".join(phrase))


def parse_query(text, area_roots):
    """Parse one search text. area_roots is a dict {area name: parent area name}."""
    parsed = ParsedQuery()
    rest = match_places(normalise(text), area_roots, parsed)

    beds, rest = take(BEDROOMS, rest)
    if beds:
        parsed.bedrooms = int(beds[-1].group(1))
        parsed.warnings.append("bedrooms are noted but area ranking does not use them")
    rest = read_size(rest, parsed)
    rest = read_budget(rest, parsed)
    rest = read_purpose_type_needs(rest, parsed)
    add_name_hints(rest, area_roots, parsed)
    return parsed
