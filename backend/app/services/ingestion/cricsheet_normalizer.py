"""
SuperScout Backend — Cricsheet Entity Normalizers

Provides deterministic normalization for IPL franchises, historical team names,
venues/cities/countries, dismissal kinds, and match phases without fabricating data.
"""
from typing import Dict, Optional, Tuple

from app.models.enums import DismissalType

# Canonical Franchise Definitions: key = canonical_name
FRANCHISE_CATALOG: Dict[str, Dict[str, object]] = {
    "Mumbai Indians": {"short_name": "MI", "city": "Mumbai", "country": "India", "founded_year": 2008, "is_active": True},
    "Chennai Super Kings": {"short_name": "CSK", "city": "Chennai", "country": "India", "founded_year": 2008, "is_active": True},
    "Delhi Capitals": {"short_name": "DC", "city": "Delhi", "country": "India", "founded_year": 2008, "is_active": True},
    "Royal Challengers Bengaluru": {"short_name": "RCB", "city": "Bengaluru", "country": "India", "founded_year": 2008, "is_active": True},
    "Kolkata Knight Riders": {"short_name": "KKR", "city": "Kolkata", "country": "India", "founded_year": 2008, "is_active": True},
    "Sunrisers Hyderabad": {"short_name": "SRH", "city": "Hyderabad", "country": "India", "founded_year": 2013, "is_active": True},
    "Rajasthan Royals": {"short_name": "RR", "city": "Jaipur", "country": "India", "founded_year": 2008, "is_active": True},
    "Punjab Kings": {"short_name": "PBKS", "city": "Mohali", "country": "India", "founded_year": 2008, "is_active": True},
    "Gujarat Titans": {"short_name": "GT", "city": "Ahmedabad", "country": "India", "founded_year": 2022, "is_active": True},
    "Lucknow Super Giants": {"short_name": "LSG", "city": "Lucknow", "country": "India", "founded_year": 2022, "is_active": True},
    "Deccan Chargers": {"short_name": "DEC", "city": "Hyderabad", "country": "India", "founded_year": 2008, "is_active": False},
    "Kochi Tuskers Kerala": {"short_name": "KTK", "city": "Kochi", "country": "India", "founded_year": 2011, "is_active": False},
    "Pune Warriors": {"short_name": "PWI", "city": "Pune", "country": "India", "founded_year": 2011, "is_active": False},
    "Rising Pune Supergiant": {"short_name": "RPS", "city": "Pune", "country": "India", "founded_year": 2016, "is_active": False},
    "Gujarat Lions": {"short_name": "GL", "city": "Rajkot", "country": "India", "founded_year": 2016, "is_active": False},
}

TEAM_TO_FRANCHISE: Dict[str, Tuple[str, str]] = {
    "Mumbai Indians": ("Mumbai Indians", "MI"),
    "Chennai Super Kings": ("Chennai Super Kings", "CSK"),
    "Delhi Capitals": ("Delhi Capitals", "DC"),
    "Delhi Daredevils": ("Delhi Capitals", "DD"),
    "Royal Challengers Bengaluru": ("Royal Challengers Bengaluru", "RCB"),
    "Royal Challengers Bangalore": ("Royal Challengers Bengaluru", "RCB"),
    "Kolkata Knight Riders": ("Kolkata Knight Riders", "KKR"),
    "Sunrisers Hyderabad": ("Sunrisers Hyderabad", "SRH"),
    "Rajasthan Royals": ("Rajasthan Royals", "RR"),
    "Punjab Kings": ("Punjab Kings", "PBKS"),
    "Kings XI Punjab": ("Punjab Kings", "KXIP"),
    "Gujarat Titans": ("Gujarat Titans", "GT"),
    "Lucknow Super Giants": ("Lucknow Super Giants", "LSG"),
    "Deccan Chargers": ("Deccan Chargers", "DEC"),
    "Kochi Tuskers Kerala": ("Kochi Tuskers Kerala", "KTK"),
    "Pune Warriors": ("Pune Warriors", "PWI"),
    "Rising Pune Supergiant": ("Rising Pune Supergiant", "RPS"),
    "Rising Pune Supergiants": ("Rising Pune Supergiant", "RPS"),
    "Gujarat Lions": ("Gujarat Lions", "GL"),
}

# Canonical Venue Mapping: raw name -> (canonical_name, default_city, default_country)
VENUE_CANONICAL_MAP: Dict[str, Tuple[str, Optional[str], Optional[str]]] = {
    "M Chinnaswamy Stadium": ("M. Chinnaswamy Stadium", "Bengaluru", "India"),
    "M.Chinnaswamy Stadium": ("M. Chinnaswamy Stadium", "Bengaluru", "India"),
    "M Chinnaswamy Stadium, Bengaluru": ("M. Chinnaswamy Stadium", "Bengaluru", "India"),
    "Wankhede Stadium": ("Wankhede Stadium", "Mumbai", "India"),
    "Wankhede Stadium, Mumbai": ("Wankhede Stadium", "Mumbai", "India"),
    "MA Chidambaram Stadium": ("MA Chidambaram Stadium", "Chennai", "India"),
    "MA Chidambaram Stadium, Chepauk": ("MA Chidambaram Stadium", "Chennai", "India"),
    "MA Chidambaram Stadium, Chepauk, Chennai": ("MA Chidambaram Stadium", "Chennai", "India"),
    "Eden Gardens": ("Eden Gardens", "Kolkata", "India"),
    "Eden Gardens, Kolkata": ("Eden Gardens", "Kolkata", "India"),
    "Feroz Shah Kotla": ("Arun Jaitley Stadium", "Delhi", "India"),
    "Arun Jaitley Stadium": ("Arun Jaitley Stadium", "Delhi", "India"),
    "Arun Jaitley Stadium, Delhi": ("Arun Jaitley Stadium", "Delhi", "India"),
    "Rajiv Gandhi International Stadium": ("Rajiv Gandhi International Stadium", "Hyderabad", "India"),
    "Rajiv Gandhi International Stadium, Uppal": ("Rajiv Gandhi International Stadium", "Hyderabad", "India"),
    "Rajiv Gandhi International Stadium, Uppal, Hyderabad": ("Rajiv Gandhi International Stadium", "Hyderabad", "India"),
    "Sawai Mansingh Stadium": ("Sawai Mansingh Stadium", "Jaipur", "India"),
    "Sawai Mansingh Stadium, Jaipur": ("Sawai Mansingh Stadium", "Jaipur", "India"),
    "Punjab Cricket Association Stadium, Mohali": ("IS Bindra Stadium", "Mohali", "India"),
    "Punjab Cricket Association IS Bindra Stadium, Mohali": ("IS Bindra Stadium", "Mohali", "India"),
    "Punjab Cricket Association IS Bindra Stadium, Mohali, Chandigarh": ("IS Bindra Stadium", "Mohali", "India"),
    "Punjab Cricket Association IS Bindra Stadium": ("IS Bindra Stadium", "Mohali", "India"),
    "Maharaja Yadavindra Singh International Cricket Stadium, Mullanpur": ("Mullanpur International Cricket Stadium", "Mullanpur", "India"),
    "Maharaja Yadavindra Singh International Cricket Stadium, New Chandigarh": ("Mullanpur International Cricket Stadium", "Mullanpur", "India"),
    "Sardar Patel Stadium, Motera": ("Narendra Modi Stadium", "Ahmedabad", "India"),
    "Narendra Modi Stadium, Ahmedabad": ("Narendra Modi Stadium", "Ahmedabad", "India"),
    "Bharat Ratna Shri Atal Bihari Vajpayee Ekana Cricket Stadium, Lucknow": ("Ekana Cricket Stadium", "Lucknow", "India"),
    "Brabourne Stadium": ("Brabourne Stadium", "Mumbai", "India"),
    "Brabourne Stadium, Mumbai": ("Brabourne Stadium", "Mumbai", "India"),
    "Dr DY Patil Sports Academy": ("DY Patil Stadium", "Navi Mumbai", "India"),
    "Dr DY Patil Sports Academy, Mumbai": ("DY Patil Stadium", "Navi Mumbai", "India"),
    "Maharashtra Cricket Association Stadium": ("MCA Stadium", "Pune", "India"),
    "Maharashtra Cricket Association Stadium, Pune": ("MCA Stadium", "Pune", "India"),
    "Subrata Roy Sahara Stadium": ("MCA Stadium", "Pune", "India"),
    "Himachal Pradesh Cricket Association Stadium": ("HPCA Stadium", "Dharamsala", "India"),
    "Himachal Pradesh Cricket Association Stadium, Dharamsala": ("HPCA Stadium", "Dharamsala", "India"),
    "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium": ("ACA-VDCA Stadium", "Visakhapatnam", "India"),
    "Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium, Visakhapatnam": ("ACA-VDCA Stadium", "Visakhapatnam", "India"),
    "Barsapara Cricket Stadium, Guwahati": ("Barsapara Cricket Stadium", "Guwahati", "India"),
    "Holkar Cricket Stadium": ("Holkar Cricket Stadium", "Indore", "India"),
    "Saurashtra Cricket Association Stadium": ("Saurashtra Cricket Association Stadium", "Rajkot", "India"),
    "JSCA International Stadium Complex": ("JSCA International Stadium Complex", "Ranchi", "India"),
    "Barabati Stadium": ("Barabati Stadium", "Cuttack", "India"),
    "Nehru Stadium": ("Nehru Stadium", "Kochi", "India"),
    "Shaheed Veer Narayan Singh International Stadium": ("Shaheed Veer Narayan Singh International Stadium", "Raipur", "India"),
    "Vidarbha Cricket Association Stadium, Jamtha": ("VCA Stadium", "Nagpur", "India"),
    "Green Park": ("Green Park", "Kanpur", "India"),
    "Dubai International Cricket Stadium": ("Dubai International Cricket Stadium", "Dubai", "UAE"),
    "Sharjah Cricket Stadium": ("Sharjah Cricket Stadium", "Sharjah", "UAE"),
    "Sheikh Zayed Stadium": ("Sheikh Zayed Stadium", "Abu Dhabi", "UAE"),
    "Zayed Cricket Stadium, Abu Dhabi": ("Sheikh Zayed Stadium", "Abu Dhabi", "UAE"),
    "Newlands": ("Newlands", "Cape Town", "South Africa"),
    "SuperSport Park": ("SuperSport Park", "Centurion", "South Africa"),
    "Kingsmead": ("Kingsmead", "Durban", "South Africa"),
    "New Wanderers Stadium": ("Wanderers Stadium", "Johannesburg", "South Africa"),
    "St George's Park": ("St George's Park", "Gqeberha", "South Africa"),
    "OUTsurance Oval": ("Mangaung Oval", "Bloemfontein", "South Africa"),
    "Buffalo Park": ("Buffalo Park", "East London", "South Africa"),
    "De Beers Diamond Oval": ("Diamond Oval", "Kimberley", "South Africa"),
}


def normalize_franchise_and_team(raw_team_name: str) -> Tuple[str, str, str]:
    """Return (team_name, canonical_franchise_name, abbreviation)."""
    clean = raw_team_name.strip()
    if clean in TEAM_TO_FRANCHISE:
        franchise_name, abbr = TEAM_TO_FRANCHISE[clean]
        return clean, franchise_name, abbr
    abbr = "".join(word[0].upper() for word in clean.split()[:4]) or clean[:4].upper()
    return clean, clean, abbr


def normalize_venue(raw_venue: str, raw_city: Optional[str]) -> Tuple[str, Optional[str], Optional[str]]:
    """Return (canonical_name, city, country)."""
    clean = raw_venue.strip()
    if clean in VENUE_CANONICAL_MAP:
        canonical, default_city, country = VENUE_CANONICAL_MAP[clean]
        return canonical, raw_city.strip() if raw_city else default_city, country
    # Heuristic suffix strip if venue includes ", City"
    city = raw_city.strip() if raw_city else None
    canonical = clean.split(",")[0].strip() if "," in clean else clean
    return canonical, city, None


def map_dismissal_kind(raw_kind: Optional[str]) -> str:
    """Map Cricsheet dismissal kind to SuperScout DismissalType value."""
    if not raw_kind:
        return DismissalType.OTHER.value
    k = raw_kind.strip().lower().replace(" ", "_")
    mapping = {
        "bowled": DismissalType.BOWLED.value,
        "caught": DismissalType.CAUGHT.value,
        "caught_and_bowled": DismissalType.CAUGHT.value,
        "lbw": DismissalType.LBW.value,
        "run_out": DismissalType.RUN_OUT.value,
        "stumped": DismissalType.STUMPED.value,
        "hit_wicket": DismissalType.HIT_WICKET.value,
        "retired_hurt": DismissalType.RETIRED.value,
        "retired_out": DismissalType.RETIRED.value,
        "not_out": DismissalType.NOT_OUT.value,
    }
    return mapping.get(k, DismissalType.OTHER.value)


def classify_phase(over_number: int, is_super_over: bool = False) -> str:
    """Classify T20 delivery over (0-indexed) into phase."""
    if is_super_over:
        return "super_over"
    if over_number < 6:
        return "powerplay"
    if over_number < 15:
        return "middle"
    return "death"

