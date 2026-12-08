import re
import os

try:
    import joblib
except ImportError:
    joblib = None

_MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "priority_model.joblib")
_PRIORITY_MODEL = None
_MODEL_LOAD_ATTEMPTED = False


CATEGORY_BASE_WEIGHTS = {
    "electricity": 28.0,
    "drainage": 25.0,
    "water supply": 22.0,
    "roads": 20.0,
    "roads & infrastructure": 20.0,
    "sanitation": 18.0,
    "garbage": 18.0,
    "streetlights": 28.0,
    "public safety": 28.0,
    "other": 18.0
}


CATEGORY_DEPT_MAPPING = {
    "electricity": "Electricity",
    "drainage": "Drainage",
    "water supply": "Water Supply",
    "roads": "Roads",
    "roads & infrastructure": "Roads",
    "sanitation": "Sanitation",
    "garbage": "Sanitation",
    "streetlights": "Electricity",
    "public safety": "Roads",
    "other": "Roads"
}

CATEGORY_MODEL_TOKENS = {
    "electricity": "streetlight electricity",
    "drainage": "drainage",
    "water supply": "water_leakage water-leak water supply",
    "roads": "pothole roads",
    "roads & infrastructure": "pothole roads",
    "sanitation": "garbage illegal-dumping sanitation",
    "garbage": "garbage illegal-dumping",
    "streetlights": "streetlight streetlights",
    "public safety": "illegal_parking public safety",
    "other": "other"
}


CRITICAL_PATTERNS = [
    r"\b(open\s+manholes?|uncovered\s+manholes?)\b",
    r"\b(live\s+(electric\s+|electrical\s+)?wires?|exposed\s+(live\s+|electric\s+|electrical\s+)?wires?|hanging\s+(electric\s+|live\s+)?wires?|sparking\s+wires?|fallen\s+(electric\s+|live\s+)?wires?|electric\s+wires?\s+fallen)\b",
    r"\b(electrocution|electric\s+shocks?|short\s+circuits?|transformer\s+(blasts?|fires?|sparking))\b",
    r"\b(cave[\s-]?ins?|roads?\s+collapse|bridge\s+collapse|buildings?\s+collapse)\b",
    r"\b(gas\s+leaks?|chemical\s+leaks?|toxic\s+fumes?|sewage\s+contaminations?)\b",
    r"\b(fatal|fatalit(y|ies)|casualt(y|ies)|loss\s+of\s+life|severe\s+injur(y|ies)|life\s+threatening)\b",
    r"\b(hospitals?\s+roads?\s+blocked|ambulances?\s+blocked|fire\s+engines?\s+blocked)\b",
    r"\b(heavy\s+flooding|sewage\s+flooding|waterlogged\s+hospitals?|submerged\s+roads?)\b",
    r"\b(deep\s+craters?|deep\s+trench(es)?|massive\s+holes?)\b"
]

HIGH_PATTERNS = [
    r"\b(water\s+mains?\s+(burst|rupture|leak(ing|age)?)|main\s+water\s+(pipe|line)\s+(burst|rupture|leak(ing|age)?)|water\s+pipes?\s+(burst|rupture)|pipelines?\s+(burst|rupture)|major\s+(water\s+)?(leaks?|leakage|rupture|burst)|severe\s+(water\s+)?(leaks?|leakage|rupture|burst)|heav(y|ily)\s+flood(ing|ed)?|flooding\s+(main\s+)?(streets?|roads?|commercial|residential|schools?|hospitals?))\b",
    r"\b(complete\s+blackouts?|total\s+blackouts?|power\s+outages?|entire\s+(streets?|roads?|areas?)\s+dark)\b",
    r"\b(sewage\s+overflow(s|ing)?|sewer\s+overflow(s|ing)?|drains?\s+overflow(s|ing)?|choked\s+drains?|blocked\s+drains?|gutters?\s+overflow(s|ing)?)\b",
    r"\b((large|big|deep|dangerous|severe|major)\s+(potholes?|holes?)|causing\s+accidents?|accident\s+prone)\b",
    r"\b(traffic\s+lights?\s+failure|signals?\s+down|junction\s+jams?)\b",
    r"\b(falling\s+trees?|falling\s+poles?|leaning\s+poles?|hanging\s+branch(es)?)\b",
    r"\b(dengue|malaria|mosquito\s+menace|epidemics?)\b",
    r"\b(near\s+(schools?|hospitals?|clinics?|kindergartens?)|schools?\s+gates?|schools?\s+children|elderly\s+residents?)\b",
    r"\b(water\s+contaminations?|dirty\s+drinking\s+water|contaminated\s+(drinking\s+)?water)\b"
]

MEDIUM_PATTERNS = [
    r"\b((broken|faulty|damaged|blinking|dim|non[\s-]?working)\s+street\s*lights?|street\s*lights?\s+(are\s+)?not\s+working|lamp\s+posts?)\b",
    r"\b(potholes?|cracked?\s+roads?|damaged?\s+roads?|uneven\s+roads?|speed\s+breakers?)\b",
    r"\b(garbage\s+(dumps?|piles?|bins?|smells?|causing\s+smell|accumulation)|overflowing\s+bins?|waste\s+piles?|trash\s+piles?|foul\s+smells?|bad\s+smells?|stink(ing)?)\b",
    r"\b(water\s+leak(age|ing)?|pipe\s+leak(age|ing)?|low\s+water\s+pressure|irregular\s+water\s+supply|no\s+water\s+supply)\b",
    r"\b(drainage\s+(clogs?|block(ed|age)?|issues?)|slow\s+drainage|waterlogg(ing|ed)|standing\s+water)\b",
    r"\b(broken\s+(sidewalks?|footpaths?)|paver\s+blocks?|stray\s+(dogs?|cattle))\b"
]

LOW_PATTERNS = [
    r"\b(minor\s+(litters?|garbage|trash|waste)|loose\s+garbage|dry\s+leaves|fallen\s+leaves)\b",
    r"\b(graffiti|posters?|wall\s+writings?)\b",
    r"\b(park\s+bench(es)?|lawn\s+mowing|garden\s+waste)\b",
    r"\b(faded\s+(signboards?|markings?|name\s+plates?)|signboards?\s+faded|name\s+plates?|faded\s+markings?)\b",
    r"\b(cosmetics?|aesthetics?|noise\s+complaints?)\b"
]

URGENCY_AMPLIFIERS = [
    (r"\b(urgent|urgently|emergency|critical|immediate|immediately|danger|dangerous|hazard|hazardous)\b", 14.0),
    (r"\b(schools?|hospitals?|kindergartens?|clinics?|dispensar(y|ies))\b", 10.0),
    (r"\b(children|kids|elderly|pregnant|pedestrians?)\b", 8.0),
    (r"\b(accidents?|collisions?|injur(y|ies)|injured|fallen|slipped)\b", 14.0),
    (r"\b(overflow(ing)?|ruptures?|burst|flood(ing|ed)?|submerged|block(ing|ed)?)\b", 8.0)
]

def _assess_complaint_priority_rules(title: str, description: str, category: str, location: str = "") -> dict:

    title_text = (title or "").strip()
    desc_text = (description or "").strip()
    cat_text = (category or "").strip().lower()
    loc_text = (location or "").strip()

    combined_text = f"{title_text} {desc_text} {loc_text}".lower()

    score = CATEGORY_BASE_WEIGHTS.get(cat_text, 18.0)

    critical_matches = []
    for pat in CRITICAL_PATTERNS:
        match = re.search(pat, combined_text, re.IGNORECASE)
        if match:
            critical_matches.append(match.group(0))

    if critical_matches:
        score += 45.0 + min(len(critical_matches) * 5.0, 15.0)

    high_matches = []
    for pat in HIGH_PATTERNS:
        match = re.search(pat, combined_text, re.IGNORECASE)
        if match:
            high_matches.append(match.group(0))

    if high_matches:
        score += 24.0 + min(len(high_matches) * 4.0, 12.0)

    medium_matches = []
    for pat in MEDIUM_PATTERNS:
        match = re.search(pat, combined_text, re.IGNORECASE)
        if match:
            medium_matches.append(match.group(0))

    if medium_matches and not critical_matches and not high_matches:
        score += 15.0 + min(len(medium_matches) * 3.0, 10.0)

    low_matches = []
    for pat in LOW_PATTERNS:
        match = re.search(pat, combined_text, re.IGNORECASE)
        if match:
            low_matches.append(match.group(0))

    if low_matches and not critical_matches and not high_matches:
        score -= 10.0

    for pattern, weight in URGENCY_AMPLIFIERS:
        if re.search(pattern, combined_text, re.IGNORECASE):
            score += weight

    if critical_matches:
        score = max(score, 82.0)
    elif high_matches:
        score = max(score, 62.0)
    elif medium_matches and not low_matches:
        score = max(score, 38.0)

    score = max(5.0, min(99.0, score))

    if score >= 80.0:
        predicted_priority = "Critical"
    elif score >= 60.0:
        predicted_priority = "High"
    elif score >= 35.0:
        predicted_priority = "Medium"
    else:
        predicted_priority = "Low"

    dept = CATEGORY_DEPT_MAPPING.get(cat_text, "Roads")

    if predicted_priority == "Critical":
        recommendation = (
            f"CRITICAL SEVERITY (Score: {score:.1f}/100). Imminent public safety hazard detected. "
            f"Key risk triggers: {', '.join(critical_matches[:3]) or 'High-risk infrastructure failure'}. "
            f"Action: Immediately dispatch emergency field response crew from {dept} Department within 2 hours. "
            f"Cordon off perimeter and notify ward supervisor."
        )
    elif predicted_priority == "High":
        recommendation = (
            f"HIGH PRIORITY (Score: {score:.1f}/100). Significant community disruption or infrastructure hazard. "
            f"Key triggers: {', '.join((critical_matches + high_matches)[:3]) or 'Severe civic impact'}. "
            f"Action: Route to {dept} Department duty team with 12-hour resolution SLA. "
            f"Schedule on-site inspection today."
        )
    elif predicted_priority == "Medium":
        recommendation = (
            f"MEDIUM PRIORITY (Score: {score:.1f}/100). Standard municipal issue affecting local service quality. "
            f"Action: Assign to regular work order queue for {dept} Department. Target turnaround: 48-72 hours."
        )
    else:
        recommendation = (
            f"LOW PRIORITY (Score: {score:.1f}/100). Routine maintenance or cosmetic civic complaint. "
            f"Action: Consolidate with scheduled bi-weekly ward maintenance roster under {dept} Department."
        )

    return {
        "priority_score": round(score, 2),
        "predicted_priority": predicted_priority,
        "ai_recommendation": recommendation,
        "suggested_department": dept,
        "has_explicit_low": bool(low_matches and not critical_matches and not high_matches)
    }


def _load_priority_model():

    global _PRIORITY_MODEL, _MODEL_LOAD_ATTEMPTED
    if _MODEL_LOAD_ATTEMPTED:
        return _PRIORITY_MODEL
    _MODEL_LOAD_ATTEMPTED = True
    if joblib is None or not os.path.isfile(_MODEL_PATH):
        return None
    try:
        _PRIORITY_MODEL = joblib.load(_MODEL_PATH)
    except Exception as exc:

        print(f"WARNING: Could not load trained priority model: {exc}")
        _PRIORITY_MODEL = None
    return _PRIORITY_MODEL


def assess_complaint_priority(title: str, description: str, category: str, location: str = "") -> dict:
    rule_result = _assess_complaint_priority_rules(title, description, category, location)
    has_explicit_low = bool(rule_result.pop("has_explicit_low", False))

    model = _load_priority_model()
    if model is None:
        rule_result["model_used"] = "nlp_domain_heuristics"
        return rule_result

    cat_key = (category or "").strip().lower()
    model_cat = CATEGORY_MODEL_TOKENS.get(cat_key, cat_key)
    issue_text = f"{model_cat} {(title or '').strip()} {(description or '').strip()}".strip()
    try:
        predicted_label = str(model.predict([issue_text])[0]).strip().lower()
        label_map = {
            "low": "Low",
            "medium": "Medium",
            "high": "High",
            "critical": "Critical"
        }
        rf_priority = label_map.get(predicted_label, "Medium")

        confidence = None
        if hasattr(model, "predict_proba"):
            probabilities = model.predict_proba([issue_text])[0]
            confidence = float(max(probabilities))

        rule_priority = rule_result["predicted_priority"]
        rule_score = rule_result["priority_score"]
        dept = rule_result["suggested_department"]

        if has_explicit_low and rule_priority == "Low":
            final_priority = "Low"
            final_score = rule_score
            recommendation = rule_result["ai_recommendation"]
            model_used = "hybrid_domain_nlp"
        else:
            severity_rank = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}

            if severity_rank.get(rule_priority, 2) >= severity_rank.get(rf_priority, 2):
                final_priority = rule_priority
                final_score = rule_score
                recommendation = rule_result["ai_recommendation"]
                model_used = "hybrid_domain_nlp"
            else:
                final_priority = rf_priority
                score_map = {"Low": 25.0, "Medium": 45.0, "High": 70.0, "Critical": 90.0}
                final_score = max(rule_score, score_map.get(rf_priority, 50.0))
                conf_pct = f"{confidence * 100:.1f}%" if confidence is not None else "N/A"
                recommendation = (
                    f"{final_priority.upper()} PRIORITY (Score: {final_score:.1f}/100). "
                    f"ML classifier flagged issue with {conf_pct} confidence. "
                    f"Action: Forward to {dept} Department queue for timely field action."
                )
                model_used = "hybrid_statistical_rf"

        return {
            "priority_score": round(final_score, 2),
            "predicted_priority": final_priority,
            "ai_recommendation": recommendation,
            "suggested_department": dept,
            "model_used": model_used,
            "model_confidence": round(confidence, 4) if confidence is not None else None
        }

    except Exception as exc:
        print(f"WARNING: Hybrid model prediction encountered: {exc}; using NLP heuristics.")
        rule_result["model_used"] = "nlp_domain_heuristics"
        return rule_result


if __name__ == "__main__":
    test_cases = [
        ("Damage road recovery", "The damaged roads are causing accidents", "Roads", "Ward 2 - 5th cross road"),
        ("Open Drainage Manhole near Primary School", "Open manhole cover on main sidewalk posing severe drowning hazard for kids", "Drainage", "Ward 7"),
        ("Minor graffiti on boundary wall", "Spray paint drawing on public garden bench", "Sanitation", "Ward 4"),
        ("Live wire sparking on tree", "Exposed live electrical cable broken and sparking near apartment entrance", "Electricity", "Ward 12")
    ]
    for title, desc, cat, loc in test_cases:
        res = assess_complaint_priority(title, desc, cat, loc)
        print(f"\nTitle: {title}\n  Category: {cat} -> Priority: {res['predicted_priority']} (Score: {res['priority_score']})\n  Rec: {res['ai_recommendation']}")
