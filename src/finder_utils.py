"""Wording and HTML for the area finder page (aggregate numbers only)."""
from html import escape

import pandas as pd

from app_data import SQ_FT_PER_SQ_YD, format_pkr
from format_utils import format_half_up, round_half_up

LOOSE_MATCH_BELOW = 65  # similarity under this is a loose match
FIT_TEXT = {
    "tight": "Only the lower priced listings fit",
    "fits": "A typical listing fits",
    "comfortable": "Most listings fit",
}
STYLE = """
<style>
.areas{display:grid;gap:.75rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,21rem),1fr))}
.area{border:1px solid #cfdcdf;border-radius:8px;padding:.9rem 1rem;color:#14232B}
.area h3{font-size:1.1rem;margin:0;padding:0}
.area p{margin:.3rem 0}
.area .fit{color:#0B5563;font-weight:600}
.area ul{margin:.4rem 0;padding-left:1.1rem;font-size:.9rem}
.area .why,.key{font-size:.85rem;color:#4d626b}
.track{position:relative;height:12px;margin:.6rem 0;background:#EDF3F4;border-radius:6px}
.track span{position:absolute;top:0;height:12px}
.band{background:#8bbcc4;border-radius:6px}
.mid{width:2px;background:#0B5563}
.budget{width:4px;margin:-4px 0 0 -2px;height:20px !important;background:#C2410C}
.key b{color:#C2410C}
</style>
"""


def need_labels(purpose):
    """The priorities a person can pick. Rental return matters to buyers only."""
    if purpose == "rent":
        return {"low_price": "Lower price", "central": "More central",
                "growth": "Slower rent rise", "data": "More listings"}
    return {"low_price": "Lower price", "central": "More central", "yield": "Rental return",
            "growth": "Price growth", "data": "More listings"}


def near_text(count):
    if count < 1:
        return "No listings estimated close to your budget"
    word = "listing" if count == 1 else "listings"
    return f"About {count} {word} close to your budget (estimate)"


def yield_text(row):
    if pd.isna(row["gross_yield_percent"]):
        return ""
    rough = ", rough" if row["yield_quality"] == "noisy" else ""
    return (
        f"Yearly rent is about {format_half_up(row['gross_yield_percent'], 1)}% of the price, "
        f"before costs ({int(row['yield_sale_listings'])} sale and "
        f"{int(row['yield_rent_listings'])} rent listings{rough})"
    )


def growth_text(row, purpose):
    if pd.isna(row["growth_ratio"]):
        return ""
    noun = "rents" if purpose == "rent" else "prices"
    place = "here" if row["growth_scope"] == "area" else f"across {row['growth_place']}"
    unsure = " (uncertain)" if row["growth_confidence"] == "low" else ""
    ratio = format_half_up(row["growth_ratio"], 1)
    return f"Asking {noun} {place} are {ratio} times the 2018-19 level{unsure}"


def size_text(size_sq_yd, type_group):
    """Flats are usually spoken of in sq ft, everything else in sq yd."""
    if type_group == "flat":
        return f"{int(round_half_up(size_sq_yd * SQ_FT_PER_SQ_YD, 0))} sq ft"
    return f"{int(round_half_up(size_sq_yd, 0))} sq yd"


def card_html(row, budget, top, purpose, type_group):
    """One result card. All cards share the same bar scale: 0 to top."""
    def at(value):
        return round(min(value / top, 1) * 100, 1)

    period = " a month" if purpose == "rent" else ""
    low, mid, high = row["price_low_pkr"], row["price_mid_pkr"], row["price_high_pkr"]
    distance = "" if pd.isna(row["dist_centre_km"]) else (
        f"{format_half_up(row['dist_centre_km'], 0)} km from the middle point of all listings (straight line)"
    )
    facts = [near_text(row["near_budget_estimate"]), yield_text(row),
             growth_text(row, purpose), distance, f"Based on {int(row['listings'])} listings"]
    items = "".join(f"<li>{escape(fact)}</li>" for fact in facts if fact)
    return (
        f'<article class="area"><h3>{int(row["rank"])}. {escape(row["area"])}</h3>'
        f'<p class="fit">{FIT_TEXT[row["budget_fit"]]}</p>'
        f"<p>Usual price for {size_text(row['size_used_sq_yd'], type_group)}: "
        f"<strong>{format_pkr(low)} to {format_pkr(high)}</strong>{period}</p>"
        f'<div class="track" aria-hidden="true">'
        f'<span class="band" style="left:{at(low)}%;width:{round(at(high) - at(low), 1)}%"></span>'
        f'<span class="mid" style="left:{at(mid)}%"></span>'
        f'<span class="budget" style="left:{at(budget)}%"></span></div>'
        f'<ul>{items}</ul><p class="why">{escape(row["reason"])}</p></article>'
    )


def similar_html(rows):
    """Cards for areas that look like the chosen one."""
    cards = []
    for _, row in rows.iterrows():
        gap = row["price_vs_target_pct"]
        if abs(gap) < 0.5:
            price = "About the same price per sq yd"
        else:
            word = "more" if gap > 0 else "less"
            price = f"{format_half_up(abs(gap), 0)}% {word} per sq yd"
        match = "Loose match" if row["similarity"] < LOOSE_MATCH_BELOW else "Close match"
        cards.append(
            f'<article class="area"><h3>{escape(row["area"])}</h3><p class="fit">{price}</p>'
            f'<p class="why">{match}, similarity {format_half_up(row["similarity"], 0)} of 100. '
            f"{int(row['listings'])} listings.</p></article>"
        )
    return STYLE + '<div class="areas">' + "".join(cards) + "</div>"
