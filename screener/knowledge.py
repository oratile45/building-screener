"""
Safety knowledge used to turn a predicted construction period into an inspection priority.

Everything here is a transparent rule of thumb for screening, not an engineering assessment.
Each rule returns the reason it fired, so the user can see why a building was prioritised.
"""

CITIES = {
    "amsterdam": dict(
        name="Amsterdam",
        labels={1: "Before 1945", 2: "1945–1984", 3: "1984–2004", 4: "2004–2024"},
        default_hazards=["flooding", "subsidence", "storm", "heat", "fire"],
    ),
    "madrid": dict(
        name="Madrid",
        labels={1: "Before 1960", 2: "1960–1984", 3: "1984–2004", 4: "2004–2024"},
        default_hazards=["heat", "flooding", "wildfire", "fire"],
    ),
}

# ── Typical construction by period ─────────────────────────────────────────────
ERA_PROFILES = {
    "amsterdam": {
        1: dict(materials="Load-bearing brick masonry with timber floors and roofs",
                structure="Masonry walls; many buildings stand on timber pile foundations",
                typical_material="masonry",
                watch=["Timber pile foundations can rot when groundwater levels drop",
                       "Timber floors and stairs burn readily and lack modern fire separation",
                       "Damp and moisture damage in old masonry"],
                codes="Built before modern national building regulations."),
        2: dict(materials="Reinforced concrete, prefabricated concrete panels and brick cavity walls",
                structure="Concrete frames and system-built flats on concrete piles",
                typical_material="concrete",
                watch=["Asbestos was widely used until the Dutch ban in 1993",
                       "Concrete can carbonate over time and corrode its steel reinforcement",
                       "Poor insulation, with risk of overheating and damp"],
                codes="Built before the 1992 national Building Decree."),
        3: dict(materials="Concrete and insulated brick cavity walls",
                structure="Concrete frames or masonry with concrete floors",
                typical_material="concrete",
                watch=["Buildings finished before 1993 may still contain asbestos",
                       "Check the upkeep of facades, balconies and roofs"],
                codes="Partly built under the 1992 national Building Decree."),
        4: dict(materials="Concrete, steel and glass, with growing use of engineered timber",
                structure="Modern frames designed to current structural and fire codes",
                typical_material="concrete",
                watch=["Usually the lowest structural concern of the four periods",
                       "Check the fire performance of facade cladding and insulation"],
                codes="Built under the national Building Decree and its 2003 and 2012 revisions."),
    },
    "madrid": {
        1: dict(materials="Load-bearing brick walls with timber or steel-joist floors",
                structure="Masonry walls and timber floors, with no seismic or modern fire design",
                typical_material="masonry",
                watch=["Timber floors and roofs can decay or be attacked by insects",
                       "No modern fire separation or protected escape routes",
                       "Access is often limited, with no lifts"],
                codes="Built before modern Spanish building codes."),
        2: dict(materials="Reinforced concrete frames with brick infill walls",
                structure="Concrete frames and concrete-joist floors from the 1960s–70s expansion",
                typical_material="concrete",
                watch=["Some floor joists of this period used aluminous cement, which can lose strength over time",
                       "Asbestos cement was used until Spain's ban in 2002",
                       "Little or no thermal insulation before the 1979 thermal standard"],
                codes="Built under early national standards, before the 2006 Technical Building Code."),
        3: dict(materials="Reinforced concrete and brick cavity walls",
                structure="Concrete frames designed under the national standards of the time",
                typical_material="concrete",
                watch=["Asbestos products may be present (banned in 2002)",
                       "Check balconies, facades and waterproofing"],
                codes="Built before the 2006 Technical Building Code."),
        4: dict(materials="Reinforced concrete, steel and modern insulated facades",
                structure="Mostly designed under the 2006 Technical Building Code",
                typical_material="concrete",
                watch=["Usually the lowest structural concern of the four periods",
                       "Check the fire performance of facade cladding"],
                codes="Mostly built under the Technical Building Code (2006)."),
    },
}

MATERIALS = {
    "unknown":  "Not sure (use the typical material for its period)",
    "masonry":  "Brick or stone masonry",
    "concrete": "Reinforced concrete",
    "steel":    "Steel frame",
    "timber":   "Timber",
    "mixed":    "Mixed materials",
}

USES = {
    "residential": dict(label="Homes", intensity=1),
    "office":      dict(label="Offices", intensity=1),
    "retail":      dict(label="Shops", intensity=1),
    "school":      dict(label="Schools and childcare", intensity=2),
    "assembly":    dict(label="Public events, worship and sport", intensity=2),
    "healthcare":  dict(label="Clinics and care homes", intensity=2),
    "industrial":  dict(label="Workshops and heavy storage", intensity=2),
}

ISSUES = {
    "cracks":  dict(label="Cracks in walls or a leaning facade", points=4),
    "sagging": dict(label="Sagging floors or a deformed roof", points=4),
    "damp":    dict(label="Damp, mould or water damage", points=1),
}

HAZARDS = {
    "flooding":   "Flooding",
    "subsidence": "Ground movement and foundation decay",
    "storm":      "Storms and strong winds",
    "heat":       "Heatwaves",
    "fire":       "Fire",
    "wildfire":   "Wildfire",
    "earthquake": "Earthquakes",
}

HAZARD_CONTEXT = {
    "amsterdam": {
        "flooding":   "Much of the city lies below sea level and relies on dikes and pumping; heavy rain can overwhelm drainage.",
        "subsidence": "Soft peat and clay soils. Older buildings often stand on timber piles that decay when groundwater drops.",
        "storm":      "North Sea storms bring strong winds, mostly in autumn and winter.",
        "heat":       "Heatwaves are becoming more frequent; older, poorly insulated homes overheat.",
        "fire":       "Fire is the most common building emergency in any city.",
        "wildfire":   "Wildfire risk inside the city is very low.",
        "earthquake": "Natural earthquake hazard in Amsterdam is very low.",
    },
    "madrid": {
        "flooding":   "Short, intense storms can cause flash flooding in streets and low-lying areas.",
        "subsidence": "Clay soils can shrink and swell with drought and rain, affecting shallow foundations.",
        "storm":      "Strong winds are occasional, mainly with storm fronts.",
        "heat":       "Hot, dry summers with intense heatwaves.",
        "fire":       "Fire is the most common building emergency in any city.",
        "wildfire":   "Wildfire risk exists at the city's edge, near scrub and woodland.",
        "earthquake": "Seismic hazard in Madrid is low.",
    },
}

LEVELS = [  # (minimum score, level, meaning). Without reported problems the maximum score is 11 (High),
            # so Urgent always involves damage someone has actually seen.
    (13, "Urgent", "Arrange a structural inspection before continued use."),
    (9,  "High",   "Schedule an inspection soon, starting with the watch points below."),
    (5,  "Medium", "Include in the regular inspection programme."),
    (0,  "Low",    "Routine maintenance checks are usually enough."),
]


# ── Rules ──────────────────────────────────────────────────────────────────────
def _hazard_points(hazard, era, material, city):
    """Points for one hazard, and the reason, given the building's period and material."""
    old = era in (1, 2)
    if hazard == "flooding":
        return (2, "Flooding can damage older masonry and timber") if material in ("masonry", "timber") and old \
            else (1, "Exposed to flooding")
    if hazard == "subsidence":
        if era == 1:
            return 2, ("Pre-war foundations, often timber piles, are sensitive to ground movement"
                       if city == "amsterdam" else "Pre-war shallow foundations are sensitive to ground movement")
        return (1, "Older foundations may be sensitive to ground movement") if era == 2 else (0, None)
    if hazard == "storm":
        return (1, "Older roofs, chimneys and facade elements are vulnerable to strong winds") if era == 1 else (0, None)
    if hazard == "heat":
        return (1, "Older buildings with little insulation overheat, a risk to occupants") if old else (0, None)
    if hazard == "fire":
        if material == "timber":
            return 2, "Timber structure is combustible"
        return (1, "Built before modern fire separation and escape-route rules") if old else (0, None)
    if hazard == "wildfire":
        return (1, "Timber buildings near vegetation are exposed to wildfire") if material == "timber" else (0, None)
    if hazard == "earthquake":
        if material == "masonry":
            return 2, "Unreinforced masonry performs poorly in earthquakes"
        return (1, "Built before modern seismic design rules") if old else (0, None)
    return 0, None


def assess(city, era, confidence, material, use, hazards, issues):
    """Return an inspection-priority screening with the reason for every point."""
    profile = ERA_PROFILES[city][era]
    used_material = profile["typical_material"] if material == "unknown" else material
    factors = []

    age_points = {1: 3, 2: 2, 3: 1, 4: 0}[era]
    if age_points:
        factors.append(dict(points=age_points, reason=f"Predicted period {CITIES[city]['labels'][era]}: older building rules and materials"))

    mat_points, mat_reason = 0, None
    if used_material == "masonry" and era in (1, 2):
        mat_points, mat_reason = 2, "Load-bearing masonry, which cracks under ground movement"
    elif used_material == "timber":
        mat_points, mat_reason = 2, "Timber structure, vulnerable to fire, rot and insects"
    elif used_material == "concrete" and era == 2:
        mat_points, mat_reason = 1, "Concrete from this period can suffer carbonation and reinforcement corrosion"
    elif used_material == "mixed":
        mat_points, mat_reason = 1, "Mixed materials make the structure harder to assess"
    if mat_points:
        suffix = " (typical for its period; confirm on site)" if material == "unknown" else ""
        factors.append(dict(points=mat_points, reason=mat_reason + suffix))

    hazard_rows, hazard_total = [], 0
    for h in hazards:
        pts, why = _hazard_points(h, era, used_material, city)
        hazard_total += pts
        hazard_rows.append(dict(key=h, label=HAZARDS[h], context=HAZARD_CONTEXT[city][h],
                                points=pts, note=why or "No extra concern for this period and material"))
    hazard_points = min(hazard_total, 4)                    # cap so hazards don't swamp the score
    if hazard_points:
        capped = " (capped at 4)" if hazard_total > 4 else ""
        factors.append(dict(points=hazard_points, reason=f"Exposure to the selected local hazards{capped}"))

    intensity = USES[use]["intensity"]
    factors.append(dict(points=intensity, reason=f"Use: {USES[use]['label'].lower()}"
                        + (", with many occupants or heavy loads" if intensity == 2 else "")))

    for i in issues:
        factors.append(dict(points=ISSUES[i]["points"], reason=f"Reported: {ISSUES[i]['label'].lower()}"))

    score = sum(f["points"] for f in factors)
    level, meaning = next((lv, m) for lo, lv, m in LEVELS if score >= lo)
    notes = []
    if confidence == "low":
        notes.append("The age prediction is uncertain. Confirm the construction year from municipal records "
                     "before relying on this screening.")
    if material == "unknown":
        notes.append(f"Material assumed from the predicted period: {MATERIALS[used_material].lower()}.")

    return dict(score=score, level=level, meaning=meaning, factors=factors, notes=notes,
                hazards=hazard_rows, assumed_material=used_material,
                activities=_activities(level))


def _activities(level):
    """Guidance per type of use, from the inspection priority and how demanding the use is."""
    rows = []
    for key, u in USES.items():
        heavy = u["intensity"] == 2
        if level == "Urgent":
            status, text = "stop", "Get a structural inspection before continued use."
        elif level == "High":
            status, text = ("assess", "Needs a structural and fire safety assessment first.") if heavy \
                else ("check", "Inspect before use, starting with the watch points.")
        elif level == "Medium":
            status, text = ("check", "Check structure, fire exits and occupancy limits before this use.") if heavy \
                else ("ok", "Lower risk with routine maintenance checks.")
        else:
            status, text = ("check", "Confirm fire exits and occupancy limits for this use.") if heavy \
                else ("ok", "Lower risk with routine maintenance checks.")
        rows.append(dict(key=key, label=u["label"], status=status, text=text))
    return rows


def confidence_of(max_prob):
    if max_prob >= 0.6:
        return "high"
    return "medium" if max_prob >= 0.4 else "low"
