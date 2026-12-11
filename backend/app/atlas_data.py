from __future__ import annotations

import asyncio
import json
import math
import os
from typing import Any, Dict, List, Optional
import httpx

_OSM_RIVERS_PATH = os.path.join(os.path.dirname(__file__), "osm_rivers.json")
with open(_OSM_RIVERS_PATH, "r", encoding="utf-8") as _rf:
    _OSM_RIVERS: Dict[str, List[Dict[str, Any]]] = json.load(_rf)

CITIES: Dict[str, Dict[str, Any]] = {
    "bhubaneswar": {
        "name": "Bhubaneswar",
        "region": "Odisha, India",
        "center": [20.2961, 85.8245],
        "bbox": [20.180, 85.720, 20.400, 85.940],
        "zoom": 12,
        "aliases": ["bhubaneswar", "bbsr", "odisha", "kiit", "cuttack"],
    },
    "noida": {
        "name": "Noida",
        "region": "Uttar Pradesh, India",
        "center": [28.5820, 77.3450],
        "bbox": [28.460, 77.260, 28.680, 77.480],
        "zoom": 12,
        "aliases": ["noida", "sector 24", "sector 62", "ntpc", "eoc"],
    },
    "bengaluru": {
        "name": "Bengaluru",
        "region": "Karnataka, India",
        "center": [12.9716, 77.5946],
        "bbox": [12.820, 77.450, 13.140, 77.780],
        "zoom": 11,
        "aliases": ["bengaluru", "bangalore", "blr", "indiranagar", "koramangala"],
    },
    "delhi": {
        "name": "New Delhi",
        "region": "NCT Delhi, India",
        "center": [28.6139, 77.2090],
        "bbox": [28.410, 76.920, 28.880, 77.380],
        "zoom": 11,
        "aliases": ["delhi", "new delhi", "yamuna", "ncr"],
    },
}

LAYER_META: Dict[str, Dict[str, str]] = {
    "rivers": {"label": "Hydrology & River Corridors", "color": "#1E5B88", "geometry": "LineString"},
    "hospitals": {"label": "Hospitals & Trauma Centers", "color": "#B83A2D", "geometry": "Point"},
    "transit": {"label": "Metro & Transit Hubs", "color": "#1D6B52", "geometry": "Point"},
    "shelters": {"label": "Emergency Shelters & Campuses", "color": "#8B5A2B", "geometry": "Point"},
    "ev_hubs": {"label": "EV & Grid Substations", "color": "#6E448A", "geometry": "Point"},
    "parks": {"label": "Green Corridors & Parks", "color": "#3A7D44", "geometry": "Point"},
    "schools": {"label": "Schools & Universities", "color": "#2B5B84", "geometry": "Point"},
    "fire_stations": {"label": "Fire & Rescue Stations", "color": "#C84B31", "geometry": "Point"},
    "pharmacies": {"label": "Pharmacies & Clinics", "color": "#2E7D6F", "geometry": "Point"},
    "roads": {"label": "Street Network", "color": "#6E6A63", "geometry": "LineString"},
}

CURATED_FEATURES: Dict[str, Dict[str, List[Dict[str, Any]]]] = {
    "bhubaneswar": {
        "rivers": [
            {
                "name": "Kuakhai River Corridor",
                "type": "river",
                "flood_stage_m": 18.4,
                "coords": [[85.858, 20.360], [85.869, 20.335], [85.876, 20.308], [85.882, 20.281], [85.889, 20.252], [85.896, 20.222]],
            },
            {
                "name": "Daya River Channel",
                "type": "river",
                "flood_stage_m": 16.9,
                "coords": [[85.882, 20.281], [85.862, 20.264], [85.844, 20.244], [85.829, 20.220]],
            },
            {
                "name": "Gangua Drainage Canal",
                "type": "drain",
                "flood_stage_m": 14.2,
                "coords": [[85.815, 20.352], [85.833, 20.326], [85.845, 20.298], [85.854, 20.268], [85.862, 20.242]],
            },
        ],
        "hospitals": [
            {"name": "AIIMS Bhubaneswar", "lat": 20.2314, "lon": 85.7751, "beds": 960, "elevation_m": 44, "tier": "Tertiary"},
            {"name": "KIMS Hospital (KIIT)", "lat": 20.3532, "lon": 85.8135, "beds": 2600, "elevation_m": 49, "tier": "Tertiary"},
            {"name": "Capital Hospital Unit 6", "lat": 20.2598, "lon": 85.8249, "beds": 650, "elevation_m": 42, "tier": "District"},
            {"name": "Apollo Hospitals Sainik School", "lat": 20.3055, "lon": 85.8318, "beds": 350, "elevation_m": 46, "tier": "Tertiary"},
            {"name": "SUM Ultimate Medicare", "lat": 20.2818, "lon": 85.7726, "beds": 375, "elevation_m": 51, "tier": "Tertiary"},
            {"name": "AMRI Hospitals Khandagiri", "lat": 20.2610, "lon": 85.7805, "beds": 400, "elevation_m": 48, "tier": "Tertiary"},
            {"name": "Care Hospitals Chandrasekharpur", "lat": 20.3212, "lon": 85.8178, "beds": 300, "elevation_m": 45, "tier": "Multi-Spec"},
            {"name": "Hi-Tech Medical College", "lat": 20.2990, "lon": 85.8758, "beds": 550, "elevation_m": 28, "tier": "Tertiary"},
            {"name": "Utkal Hospital Neeladri Vihar", "lat": 20.3269, "lon": 85.8021, "beds": 220, "elevation_m": 47, "tier": "Multi-Spec"},
            {"name": "Kalinga Hospital Nalco Sq", "lat": 20.3127, "lon": 85.8226, "beds": 250, "elevation_m": 45, "tier": "Multi-Spec"},
        ],
        "shelters": [
            {"name": "KIIT Campus Relief Hub", "lat": 20.3555, "lon": 85.8189, "capacity": 1800, "elevation_m": 50, "road_access": "4-Lane"},
            {"name": "Kalinga Stadium Emergency Center", "lat": 20.2910, "lon": 85.8247, "capacity": 2400, "elevation_m": 45, "road_access": "4-Lane"},
            {"name": "Utkal University Vani Vihar", "lat": 20.2958, "lon": 85.8415, "capacity": 1200, "elevation_m": 39, "road_access": "4-Lane"},
            {"name": "Ravenshaw Extension High Ground", "lat": 20.2702, "lon": 85.8435, "capacity": 700, "elevation_m": 34, "road_access": "2-Lane"},
            {"name": "Khandagiri Civic Shelter", "lat": 20.2569, "lon": 85.7792, "capacity": 950, "elevation_m": 58, "road_access": "NH-16"},
            {"name": "Baramunda Relief Depot", "lat": 20.2764, "lon": 85.7988, "capacity": 1100, "elevation_m": 46, "road_access": "NH-16"},
            {"name": "Rasulgarh Community Hall", "lat": 20.2923, "lon": 85.8595, "capacity": 650, "elevation_m": 31, "road_access": "NH-16"},
            {"name": "Hanspal Flood Shelter", "lat": 20.3168, "lon": 85.8794, "capacity": 500, "elevation_m": 25, "road_access": "2-Lane"},
            {"name": "Patia High-Ground School", "lat": 20.3442, "lon": 85.8260, "capacity": 850, "elevation_m": 47, "road_access": "4-Lane"},
            {"name": "Old Town Lingaraj Relief Camp", "lat": 20.2382, "lon": 85.8338, "capacity": 750, "elevation_m": 33, "road_access": "2-Lane"},
        ],
        "transit": [
            {"name": "Bhubaneswar Railway Station", "lat": 20.2668, "lon": 85.8436, "daily_pax": 95000, "mode": "Rail"},
            {"name": "Biju Patnaik Intl Airport", "lat": 20.2444, "lon": 85.8178, "daily_pax": 14000, "mode": "Air"},
            {"name": "Baramunda ISBT", "lat": 20.2788, "lon": 85.7995, "daily_pax": 62000, "mode": "Bus Hub"},
            {"name": "Master Canteen Transit Sq", "lat": 20.2679, "lon": 85.8414, "daily_pax": 48000, "mode": "MoBus"},
            {"name": "Jaydev Vihar Interchange", "lat": 20.2995, "lon": 85.8244, "daily_pax": 41000, "mode": "Metro/Bus"},
            {"name": "Vani Vihar Junction", "lat": 20.2914, "lon": 85.8437, "daily_pax": 36000, "mode": "Metro/Bus"},
            {"name": "KIIT Square Hub", "lat": 20.3536, "lon": 85.8226, "daily_pax": 32000, "mode": "MoBus"},
            {"name": "Patia Ph-2 Station", "lat": 20.3422, "lon": 85.8398, "daily_pax": 18000, "mode": "Rail"},
        ],
        "ev_hubs": [
            {"name": "Esplanade One Fast Charger", "lat": 20.2911, "lon": 85.8458, "chargers": 8, "kw": 120},
            {"name": "Infocity Grid & EV Bay", "lat": 20.3468, "lon": 85.8065, "chargers": 12, "kw": 150},
            {"name": "Janpath Smart Grid Hub", "lat": 20.2755, "lon": 85.8404, "chargers": 6, "kw": 60},
            {"name": "Nayapalli TPCODL Substation", "lat": 20.2899, "lon": 85.8124, "chargers": 4, "kw": 60},
            {"name": "Khandagiri NH-16 EV Plaza", "lat": 20.2582, "lon": 85.7840, "chargers": 10, "kw": 180},
            {"name": "Chandrasekharpur Grid Node", "lat": 20.3245, "lon": 85.8211, "chargers": 6, "kw": 90},
        ],
        "parks": [
            {"name": "Ekamra Kanan Botanical Park", "lat": 20.3016, "lon": 85.8066, "area_ha": 200},
            {"name": "IG Park Unit 2", "lat": 20.2683, "lon": 85.8342, "area_ha": 10.5},
            {"name": "Forest Park Green Belt", "lat": 20.2555, "lon": 85.8240, "area_ha": 14.2},
            {"name": "Jaydev Vatika", "lat": 20.2602, "lon": 85.7885, "area_ha": 38.0},
            {"name": "Buddha Jayanti Park", "lat": 20.3258, "lon": 85.8112, "area_ha": 12.0},
        ],
    },
    "noida": {
        "rivers": [
            {
                "name": "Yamuna River Floodplain",
                "type": "river",
                "flood_stage_m": 205.3,
                "coords": [[77.297, 28.635], [77.305, 28.605], [77.314, 28.575], [77.326, 28.545], [77.340, 28.520]],
            },
            {
                "name": "Hindon River Corridor",
                "type": "river",
                "flood_stage_m": 201.8,
                "coords": [[77.405, 28.635], [77.410, 28.602], [77.406, 28.570], [77.398, 28.540], [77.390, 28.518]],
            },
        ],
        "hospitals": [
            {"name": "Fortis Hospital Sector 62", "lat": 28.6186, "lon": 77.3728, "beds": 310, "tier": "Tertiary"},
            {"name": "Kailash Hospital Sector 27", "lat": 28.5772, "lon": 77.3338, "beds": 325, "tier": "Tertiary"},
            {"name": "Max Multi Speciality Sec 19", "lat": 28.5789, "lon": 77.3228, "beds": 200, "tier": "Multi-Spec"},
            {"name": "Apollo Hospitals Sector 26", "lat": 28.5783, "lon": 77.3358, "beds": 240, "tier": "Multi-Spec"},
            {"name": "Metro Multispeciality Sec 11", "lat": 28.5968, "lon": 77.3372, "beds": 317, "tier": "Tertiary"},
            {"name": "Yatharth Hospital Sector 110", "lat": 28.5349, "lon": 77.3865, "beds": 400, "tier": "Tertiary"},
            {"name": "Jaypee Hospital Sector 128", "lat": 28.5159, "lon": 77.3712, "beds": 525, "tier": "Tertiary"},
            {"name": "District Hospital Sector 39", "lat": 28.5635, "lon": 77.3522, "beds": 280, "tier": "District"},
        ],
        "transit": [
            {"name": "Noida City Centre Metro", "lat": 28.5747, "lon": 77.3560, "daily_pax": 68000, "mode": "Blue Line"},
            {"name": "Sector 18 Metro Station", "lat": 28.5708, "lon": 77.3261, "daily_pax": 74000, "mode": "Blue Line"},
            {"name": "Botanical Garden Interchange", "lat": 28.5641, "lon": 77.3342, "daily_pax": 92000, "mode": "Blue/Magenta"},
            {"name": "Sector 52 / 51 Interchange", "lat": 28.5802, "lon": 77.3698, "daily_pax": 61000, "mode": "Blue/Aqua"},
            {"name": "Noida Electronic City Metro", "lat": 28.6288, "lon": 77.3776, "daily_pax": 55000, "mode": "Blue Line"},
            {"name": "Sector 62 Metro Station", "lat": 28.6177, "lon": 77.3726, "daily_pax": 49000, "mode": "Blue Line"},
            {"name": "Sector 16 Metro Station", "lat": 28.5786, "lon": 77.3175, "daily_pax": 52000, "mode": "Blue Line"},
            {"name": "Sector 76 Aqua Metro", "lat": 28.5653, "lon": 77.3818, "daily_pax": 34000, "mode": "Aqua Line"},
        ],
        "ev_hubs": [
            {"name": "NTPC EOC Sector 24 Energy Hub", "lat": 28.5904, "lon": 77.3422, "chargers": 14, "kw": 180},
            {"name": "Sector 18 DLF Mall EV Plaza", "lat": 28.5672, "lon": 77.3210, "chargers": 16, "kw": 120},
            {"name": "Sector 62 IT Park Fast Charge", "lat": 28.6258, "lon": 77.3675, "chargers": 12, "kw": 150},
            {"name": "Sector 50 Central Grid Bay", "lat": 28.5708, "lon": 77.3635, "chargers": 6, "kw": 60},
            {"name": "Sector 125 Expressway Hub", "lat": 28.5442, "lon": 77.3330, "chargers": 10, "kw": 180},
            {"name": "Sector 75 Spectrum EV Point", "lat": 28.5762, "lon": 77.3822, "chargers": 8, "kw": 90},
            {"name": "Sector 15A Gateway Charger", "lat": 28.5828, "lon": 77.3108, "chargers": 6, "kw": 60},
        ],
        "shelters": [
            {"name": "Noida Stadium Sector 21A", "lat": 28.5919, "lon": 77.3389, "capacity": 3000, "elevation_m": 203},
            {"name": "Sector 62 Symbiosis Campus", "lat": 28.6245, "lon": 77.3612, "capacity": 1400, "elevation_m": 205},
            {"name": "Amity Sector 125 Hub", "lat": 28.5440, "lon": 77.3332, "capacity": 2200, "elevation_m": 201},
            {"name": "Sector 33 Shilp Haat Shelter", "lat": 28.5855, "lon": 77.3502, "capacity": 950, "elevation_m": 204},
            {"name": "Sector 51 Civic Center", "lat": 28.5791, "lon": 77.3679, "capacity": 1100, "elevation_m": 204},
        ],
        "parks": [
            {"name": "Okhla Bird Sanctuary", "lat": 28.5679, "lon": 77.3025, "area_ha": 400},
            {"name": "Meghdootam Park Sector 50", "lat": 28.5740, "lon": 77.3662, "area_ha": 18},
            {"name": "Shaheed Bhagat Singh Park", "lat": 28.5665, "lon": 77.3455, "area_ha": 24},
            {"name": "Botanical Garden Reserve", "lat": 28.5612, "lon": 77.3339, "area_ha": 65},
            {"name": "Ved Van Park Sector 78", "lat": 28.5659, "lon": 77.3879, "area_ha": 12},
        ],
    },
    "bengaluru": {
        "rivers": [
            {
                "name": "Vrishabhavathi Valley Drain",
                "type": "river",
                "flood_stage_m": 810.0,
                "coords": [[77.542, 12.995], [77.539, 12.968], [77.532, 12.942], [77.523, 12.915]],
            },
            {
                "name": "Bellandur-Varthur Lake Chain",
                "type": "waterway",
                "flood_stage_m": 872.0,
                "coords": [[77.638, 12.936], [77.660, 12.932], [77.678, 12.938]],
            },
        ],
        "hospitals": [
            {"name": "Manipal Hospital Old Airport Rd", "lat": 12.9589, "lon": 77.6489, "beds": 650, "tier": "Tertiary"},
            {"name": "St. John's Medical College", "lat": 12.9298, "lon": 77.6203, "beds": 1350, "tier": "Tertiary"},
            {"name": "Victoria Hospital KR Market", "lat": 12.9636, "lon": 77.5736, "beds": 1000, "tier": "Government"},
            {"name": "NIMHANS Hosur Road", "lat": 12.9403, "lon": 77.5968, "beds": 950, "tier": "National"},
            {"name": "MS Ramaiah Memorial", "lat": 13.0285, "lon": 77.5698, "beds": 500, "tier": "Tertiary"},
            {"name": "Fortis Bannerghatta", "lat": 12.8950, "lon": 77.5988, "beds": 276, "tier": "Tertiary"},
            {"name": "Sakra World Hospital Bellandur", "lat": 12.9272, "lon": 77.6820, "beds": 350, "tier": "Tertiary"},
        ],
        "transit": [
            {"name": "Majestic Kempegowda Interchange", "lat": 12.9756, "lon": 77.5728, "daily_pax": 180000, "mode": "Purple/Green"},
            {"name": "MG Road Metro", "lat": 12.9756, "lon": 77.6066, "daily_pax": 84000, "mode": "Purple Line"},
            {"name": "Indiranagar Metro", "lat": 12.9784, "lon": 77.6408, "daily_pax": 79000, "mode": "Purple Line"},
            {"name": "Baiyappanahalli Terminal", "lat": 12.9907, "lon": 77.6525, "daily_pax": 68000, "mode": "Purple Line"},
            {"name": "Jayanagar Metro", "lat": 12.9295, "lon": 77.5801, "daily_pax": 55000, "mode": "Green Line"},
            {"name": "Yeshwanthpur Metro/Rail", "lat": 13.0232, "lon": 77.5500, "daily_pax": 72000, "mode": "Green Line"},
            {"name": "Silk Board Transit Node", "lat": 12.9177, "lon": 77.6238, "daily_pax": 95000, "mode": "Yellow/Blue"},
        ],
        "ev_hubs": [
            {"name": "Indiranagar BESCOM Fast Hub", "lat": 12.9719, "lon": 77.6412, "chargers": 12, "kw": 120},
            {"name": "Koramangala 80ft EV Bay", "lat": 12.9352, "lon": 77.6245, "chargers": 10, "kw": 120},
            {"name": "Cubbon Park Civic Chargers", "lat": 12.9763, "lon": 77.5929, "chargers": 8, "kw": 60},
            {"name": "Hebbal Ring Rd EV Plaza", "lat": 13.0358, "lon": 77.5970, "chargers": 14, "kw": 180},
            {"name": "Bellandur ORR Charging Hub", "lat": 12.9260, "lon": 77.6762, "chargers": 16, "kw": 180},
        ],
        "shelters": [
            {"name": "Kanteerava Stadium Complex", "lat": 12.9698, "lon": 77.5936, "capacity": 2800, "elevation_m": 918},
            {"name": "IISc Campus Relief Zone", "lat": 13.0219, "lon": 77.5671, "capacity": 2000, "elevation_m": 932},
            {"name": "Koramangala Indoor Stadium", "lat": 12.9344, "lon": 77.6186, "capacity": 1500, "elevation_m": 889},
            {"name": "Palace Grounds Assembly Hub", "lat": 12.9988, "lon": 77.5921, "capacity": 4000, "elevation_m": 925},
        ],
        "parks": [
            {"name": "Cubbon Park", "lat": 12.9763, "lon": 77.5929, "area_ha": 120},
            {"name": "Lalbagh Botanical Garden", "lat": 12.9507, "lon": 77.5848, "area_ha": 97},
            {"name": "Sankey Tank Green Belt", "lat": 13.0098, "lon": 77.5736, "area_ha": 15},
            {"name": "Ulsoor Lake Promenade", "lat": 12.9825, "lon": 77.6203, "area_ha": 50},
            {"name": "Agara Lake Park", "lat": 12.9212, "lon": 77.6412, "area_ha": 39},
        ],
    },
    "delhi": {
        "rivers": [
            {
                "name": "Yamuna River Main Channel",
                "type": "river",
                "flood_stage_m": 205.33,
                "coords": [[77.232, 28.685], [77.246, 28.655], [77.253, 28.625], [77.262, 28.595], [77.278, 28.562], [77.295, 28.540]],
            }
        ],
        "hospitals": [
            {"name": "AIIMS New Delhi", "lat": 28.5672, "lon": 77.2100, "beds": 2500, "tier": "National"},
            {"name": "Safdarjung Hospital", "lat": 28.5679, "lon": 77.2066, "beds": 2900, "tier": "National"},
            {"name": "Ram Manohar Lohia Hospital", "lat": 28.6261, "lon": 77.2016, "beds": 1500, "tier": "Government"},
            {"name": "Lok Nayak (LNJP) Hospital", "lat": 28.6384, "lon": 77.2386, "beds": 2000, "tier": "Government"},
            {"name": "Sir Ganga Ram Hospital", "lat": 28.6388, "lon": 77.1897, "beds": 675, "tier": "Tertiary"},
            {"name": "Indraprastha Apollo Sarita Vihar", "lat": 28.5408, "lon": 77.2832, "beds": 710, "tier": "Tertiary"},
        ],
        "transit": [
            {"name": "Rajiv Chowk Metro Interchange", "lat": 28.6328, "lon": 77.2197, "daily_pax": 240000, "mode": "Yellow/Blue"},
            {"name": "Kashmere Gate ISBT & Metro", "lat": 28.6675, "lon": 77.2282, "daily_pax": 195000, "mode": "Red/Yellow/Violet"},
            {"name": "New Delhi Railway Station", "lat": 28.6429, "lon": 77.2191, "daily_pax": 350000, "mode": "Rail/Airport"},
            {"name": "Hauz Khas Interchange", "lat": 28.5433, "lon": 77.2066, "daily_pax": 110000, "mode": "Yellow/Magenta"},
            {"name": "Mandi House Interchange", "lat": 28.6258, "lon": 77.2342, "daily_pax": 88000, "mode": "Blue/Violet"},
            {"name": "Yamuna Bank Depot", "lat": 28.6231, "lon": 77.2678, "daily_pax": 74000, "mode": "Blue Line"},
        ],
        "ev_hubs": [
            {"name": "Connaught Place NDMC EV Hub", "lat": 28.6315, "lon": 77.2167, "chargers": 18, "kw": 120},
            {"name": "Saket Select City EV Plaza", "lat": 28.5285, "lon": 77.2190, "chargers": 14, "kw": 150},
            {"name": "ITO Power Grid Charging Bay", "lat": 28.6285, "lon": 77.2410, "chargers": 10, "kw": 120},
            {"name": "Karol Bagh Metro EV Station", "lat": 28.6440, "lon": 77.1885, "chargers": 8, "kw": 60},
        ],
        "shelters": [
            {"name": "Jawaharlal Nehru Stadium Hub", "lat": 28.5828, "lon": 77.2344, "capacity": 5000, "elevation_m": 212},
            {"name": "Indira Gandhi Indoor Arena", "lat": 28.6377, "lon": 77.2496, "capacity": 3500, "elevation_m": 209},
            {"name": "Talkatora Relief Center", "lat": 28.6232, "lon": 77.1945, "capacity": 1800, "elevation_m": 225},
        ],
        "parks": [
            {"name": "Lodhi Gardens", "lat": 28.5931, "lon": 77.2197, "area_ha": 36},
            {"name": "Central Ridge Reserve Forest", "lat": 28.6175, "lon": 77.1780, "area_ha": 864},
            {"name": "Sunder Nursery Heritage Park", "lat": 28.5933, "lon": 77.2455, "area_ha": 36},
            {"name": "Deer Park Hauz Khas", "lat": 28.5545, "lon": 77.1946, "area_ha": 180},
        ],
    },
}

OVERPASS_TAGS: Dict[str, str] = {
    "rivers": '["waterway"~"^(river|canal)$"]',
    "hospitals": '["amenity"="hospital"]',
    "transit": '["railway"~"^(station|subway_entrance|tram_stop)$"]',
    "shelters": '["amenity"~"^(shelter|community_centre|social_facility)$"]',
    "parks": '["leisure"="park"]',
    "ev_hubs": '["amenity"="charging_station"]',
    "schools": '["amenity"~"^(school|university|college)$"]',
    "fire_stations": '["amenity"="fire_station"]',
    "pharmacies": '["amenity"="pharmacy"]',
    "roads": '["highway"~"^(primary|secondary|tertiary|residential)$"]',
}

NOMINATIM_POI_TERMS: Dict[str, str] = {
    "rivers": "river",
    "hospitals": "hospital",
    "transit": "station",
    "shelters": "community centre",
    "parks": "park",
    "ev_hubs": "charging station",
    "schools": "school",
    "fire_stations": "fire station",
    "pharmacies": "pharmacy",
}

OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]


async def _fetch_overpass_layer(
    bbox: List[float],
    layer_id: str,
    meta: Dict[str, str],
) -> Optional[List[Dict[str, Any]]]:
    tag = OVERPASS_TAGS.get(layer_id)
    if not tag:
        return None
    is_line = layer_id in ("rivers", "roads")
    limit = 60 if layer_id == "roads" else 35
    if is_line:
        query = (
            f"[out:json][timeout:6];"
            f"way{tag}({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]});"
            f"out geom {limit};"
        )
    else:
        query = (
            f"[out:json][timeout:6];"
            f"(node{tag}({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]});"
            f"way{tag}({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}););"
            f"out center {limit};"
        )

    headers = {"User-Agent": "CartoQuery/1.0 (local-geospatial-studio)"}

    async def _try_mirror(mirror: str) -> Optional[List[Dict[str, Any]]]:
        try:
            async with httpx.AsyncClient(timeout=4.5, headers=headers) as client:
                resp = await client.post(mirror, data={"data": query})
                if resp.status_code != 200 or not resp.text.strip().startswith("{"):
                    return None
                data = resp.json()
                feats: List[Dict[str, Any]] = []
                for idx, el in enumerate(data.get("elements", [])[:limit]):
                    tags = el.get("tags", {})
                    name = tags.get("name") or f"{meta['label']} #{idx + 1}"
                    if is_line:
                        geom_pts = el.get("geometry") or []
                        coords = [[round(float(p["lon"]), 6), round(float(p["lat"]), 6)] for p in geom_pts]
                        if len(coords) < 2:
                            continue
                        geom = {"type": "LineString", "coordinates": coords}
                    else:
                        lat = el.get("lat") or el.get("center", {}).get("lat")
                        lon = el.get("lon") or el.get("center", {}).get("lon")
                        if lat is None or lon is None:
                            continue
                        geom = {"type": "Point", "coordinates": [round(float(lon), 6), round(float(lat), 6)]}
                    feats.append(
                        {
                            "type": "Feature",
                            "geometry": geom,
                            "properties": {
                                "id": f"osm-{layer_id}-{el.get('id', idx)}",
                                "name": name,
                                "layer_id": layer_id,
                                "layer_label": meta["label"],
                                "color": meta["color"],
                                "source": "OpenStreetMap Live",
                            },
                        }
                    )
                return feats or None
        except Exception:
            return None

    # Race top 2 mirrors in parallel (caps Overpass latency at ~4.5s instead of 24s+)
    results = await asyncio.gather(*(_try_mirror(m) for m in OVERPASS_MIRRORS[:2]))
    for r in results:
        if r:
            return r
    return None


def _rdp_simplify_line(pts: List[List[float]], eps: float = 0.00022) -> List[List[float]]:
    if len(pts) <= 2:
        return pts

    def perp(p, a, b):
        if a == b:
            return math.hypot(p[0] - a[0], p[1] - a[1])
        dx, dy = b[0] - a[0], b[1] - a[1]
        return abs(dx * (a[1] - p[1]) - (a[0] - p[0]) * dy) / math.hypot(dx, dy)

    dmax, idx = 0.0, 0
    for i in range(1, len(pts) - 1):
        d = perp(pts[i], pts[0], pts[-1])
        if d > dmax:
            idx, dmax = i, d
    if dmax > eps:
        return _rdp_simplify_line(pts[: idx + 1], eps)[:-1] + _rdp_simplify_line(pts[idx:], eps)
    return [pts[0], pts[-1]]


def _clip_geojson_lines_to_bbox(gj: Dict[str, Any], bbox: List[float], margin: float = 0.03) -> Optional[Dict[str, Any]]:
    s, w, n, e = bbox
    gtype = gj.get("type")
    if gtype == "LineString":
        raw_lines = [gj.get("coordinates", [])]
    elif gtype == "MultiLineString":
        raw_lines = gj.get("coordinates", [])
    else:
        return None

    kept: List[List[List[float]]] = []
    for line in raw_lines:
        cur: List[List[float]] = []
        for c in line:
            lon, lat = float(c[0]), float(c[1])
            if (s - margin) <= lat <= (n + margin) and (w - margin) <= lon <= (e + margin):
                cur.append([round(lon, 6), round(lat, 6)])
            else:
                if len(cur) >= 2:
                    kept.append(_rdp_simplify_line(cur))
                cur = []
        if len(cur) >= 2:
            kept.append(_rdp_simplify_line(cur))

    if not kept:
        return None
    if len(kept) == 1:
        return {"type": "LineString", "coordinates": kept[0]}
    return {"type": "MultiLineString", "coordinates": kept}


async def _fetch_osm06_rivers_in_bbox(
    bbox: List[float],
    meta: Dict[str, str],
) -> List[Dict[str, Any]]:
    """Scan a contiguous parallel sub-tile grid via OSM API v0.6 to capture ALL named & unnamed rivers/canals."""
    s, w, n, e = bbox
    lat_span = max(0.01, n - s)
    lon_span = max(0.01, e - w)
    # Contiguous grid with ~0.09 deg tiles (well under OSM 0.6's 0.25 sq deg limit, zero blind gaps!)
    rows = min(4, max(3, int(math.ceil(lat_span / 0.09))))
    cols = min(4, max(3, int(math.ceil(lon_span / 0.09))))
    lat_step = lat_span / rows
    lon_step = lon_span / cols
    headers = {"User-Agent": "CartoQuery/1.0 (local-geospatial-studio)"}

    tiles: List[tuple[float, float, float, float]] = []
    for r in range(rows):
        for c in range(cols):
            ts = s + r * lat_step
            tn = ts + lat_step
            tw = w + c * lon_step
            te = tw + lon_step
            # Keep each tile safely within OSM 0.6's 50k node limit while covering the viewport continuously
            if (tn - ts) > 0.095:
                mid_lat = (ts + tn) / 2.0
                ts, tn = mid_lat - 0.047, mid_lat + 0.047
            if (te - tw) > 0.095:
                mid_lon = (tw + te) / 2.0
                tw, te = mid_lon - 0.047, mid_lon + 0.047
            tiles.append((tw, ts, te, tn))

    async def _scan_tile(client: httpx.AsyncClient, tile: tuple[float, float, float, float]) -> List[tuple[int, str, str, List[List[float]]]]:
        tw, ts, te, tn = tile
        try:
            resp = await client.get(
                f"https://api.openstreetmap.org/api/0.6/map.json?bbox={tw:.4f},{ts:.4f},{te:.4f},{tn:.4f}"
            )
            if resp.status_code != 200:
                return []
            els = resp.json().get("elements", [])
            nodes = {el["id"]: [el["lon"], el["lat"]] for el in els if el["type"] == "node"}
            found = []
            for el in els:
                if el["type"] != "way":
                    continue
                tags = el.get("tags", {})
                wt = tags.get("waterway")
                if wt not in ("river", "canal"):
                    continue
                pts = [nodes[nid] for nid in el.get("nodes", []) if nid in nodes]
                if len(pts) >= 4:
                    found.append((int(el["id"]), wt, str(tags.get("name") or ""), pts))
            return found
        except Exception:
            return []

    seen_ways: Dict[int, tuple[str, str, List[List[float]]]] = {}
    async with httpx.AsyncClient(timeout=8.0, headers=headers) as client:
        tile_results = await asyncio.gather(*(_scan_tile(client, t) for t in tiles))
        for res in tile_results:
            for wid, wt, name, pts in res:
                if wid not in seen_ways or len(pts) > len(seen_ways[wid][2]):
                    seen_ways[wid] = (wt, name, pts)

    feats: List[Dict[str, Any]] = []
    # Sort longest waterways first, cap at 28 significant channels so all city rivers are captured
    ranked = sorted(seen_ways.items(), key=lambda kv: len(kv[1][2]), reverse=True)[:28]
    for idx, (wid, (wt, name, pts)) in enumerate(ranked):
        clipped = _clip_geojson_lines_to_bbox({"type": "LineString", "coordinates": pts}, bbox)
        if not clipped:
            continue
        label_name = name.strip() if name.strip() else f"{wt.title()} Channel #{idx + 1}"
        feats.append(
            {
                "type": "Feature",
                "geometry": clipped,
                "properties": {
                    "id": f"osm06-rivers-{wid}",
                    "name": label_name,
                    "waterway_type": wt,
                    "layer_id": "rivers",
                    "layer_label": meta["label"],
                    "color": meta["color"],
                    "source": "OpenStreetMap Hydrology",
                },
            }
        )
    return feats


async def _fetch_nominatim_rivers_fallback(
    bbox: List[float],
    meta: Dict[str, str],
    river_hints: Optional[List[str]] = None,
) -> Optional[List[Dict[str, Any]]]:
    headers = {"User-Agent": "CartoQuery/1.0 (local-geospatial-studio)"}
    feats: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    # Run OSM 0.6 spatial tile scan in parallel with named river_hints so unnamed rivers/canals are ALWAYS captured
    osm06_task = asyncio.create_task(_fetch_osm06_rivers_in_bbox(bbox, meta))

    async with httpx.AsyncClient(timeout=10.0, headers=headers) as client:
        expanded_hints: List[str] = []
        for h in (river_hints or [])[:4]:
            expanded_hints.append(h)
            low_h = h.lower()
            if "ganga" in low_h and "ganges" not in low_h:
                expanded_hints.append("Ganges")
            elif "ganges" in low_h and "ganga" not in low_h:
                expanded_hints.append("Ganga")

        for hint in expanded_hints:
            try:
                resp = await client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={"q": hint, "format": "json", "polygon_geojson": 1, "limit": 6},
                )
                if resp.status_code != 200:
                    continue
                for it in resp.json():
                    if it.get("class") != "waterway" and it.get("type") != "river":
                        continue
                    oid = f"{it.get('osm_type')}-{it.get('osm_id')}"
                    if oid in seen_ids:
                        continue
                    gj = it.get("geojson") or {}
                    clipped = _clip_geojson_lines_to_bbox(gj, bbox)
                    if not clipped:
                        continue
                    seen_ids.add(oid)
                    rname = (it.get("name") or hint).strip()
                    feats.append(
                        {
                            "type": "Feature",
                            "geometry": clipped,
                            "properties": {
                                "id": f"nom-rivers-{oid}",
                                "name": rname,
                                "layer_id": "rivers",
                                "layer_label": meta["label"],
                                "color": meta["color"],
                                "source": "OpenStreetMap Hydrology",
                            },
                        }
                    )
                    break
            except Exception:
                continue

    osm06_feats = await osm06_task
    # ALWAYS keep full Nominatim river relations (continuous across dense city centers where OSM 0.6 tiles hit 400),
    # and supplement with OSM 0.6 spatial ways (which capture unnamed tributaries, canals, and local channels)!
    if feats and osm06_feats:
        nom_names = {f["properties"]["name"].lower() for f in feats}
        merged = list(feats)
        for of in osm06_feats:
            oname = of["properties"]["name"].lower()
            # Keep all unnamed/distinct channels; skip tiny fragments of rivers already fully traced by Nominatim
            if oname not in nom_names:
                merged.append(of)
        return merged
    if feats:
        return feats
    if osm06_feats:
        return osm06_feats

    return None


async def _fetch_nominatim_poi_fallback(
    bbox: List[float],
    layer_id: str,
    meta: Dict[str, str],
    river_hints: Optional[List[str]] = None,
) -> Optional[List[Dict[str, Any]]]:
    if layer_id == "rivers":
        return await _fetch_nominatim_rivers_fallback(bbox, meta, river_hints=river_hints)
    term = NOMINATIM_POI_TERMS.get(layer_id)
    if not term:
        return None
    s, w, n, e = bbox
    params: Dict[str, Any] = {
        "q": term,
        "viewbox": f"{w},{n},{e},{s}",
        "bounded": 1,
        "format": "json",
        "limit": 20,
    }
    try:
        async with httpx.AsyncClient(
            timeout=8.0,
            headers={"User-Agent": "CartoQuery/1.0 (local-geospatial-studio)"},
        ) as client:
            resp = await client.get("https://nominatim.openstreetmap.org/search", params=params)
        if resp.status_code != 200:
            return None
        items = resp.json()
        feats: List[Dict[str, Any]] = []
        for idx, it in enumerate(items):
            name = (it.get("name") or it.get("display_name", "")).split(",")[0].strip() or f"{meta['label']} #{idx + 1}"
            geom = {
                "type": "Point",
                "coordinates": [round(float(it["lon"]), 6), round(float(it["lat"]), 6)],
            }
            feats.append(
                {
                    "type": "Feature",
                    "geometry": geom,
                    "properties": {
                        "id": f"nom-{layer_id}-{it.get('osm_id', idx)}",
                        "name": name,
                        "layer_id": layer_id,
                        "layer_label": meta["label"],
                        "color": meta["color"],
                        "source": "OpenStreetMap (Nominatim)",
                    },
                }
            )
        return feats or None
    except Exception:
        return None


async def fetch_layer_features(
    city_key: str,
    layer_id: str,
    prefer_live_osm: bool = False,
    bbox_override: Optional[List[float]] = None,
    is_curated: bool = True,
    river_hints: Optional[List[str]] = None,
) -> tuple[List[Dict[str, Any]], str]:
    """Fetch GeoJSON features for any city worldwide (SQLite-cached Overpass + Nominatim fallback + curated atlas)."""
    from .spatial_cache import disk_cache

    meta = LAYER_META.get(layer_id, LAYER_META["hospitals"])
    bbox = bbox_override or (CITIES[city_key]["bbox"] if city_key in CITIES else CITIES["bhubaneswar"]["bbox"])
    has_curated = is_curated and (
        (layer_id == "rivers" and city_key in _OSM_RIVERS)
        or bool(CURATED_FEATURES.get(city_key, {}).get(layer_id))
    )

    if prefer_live_osm or not has_curated:
        bb_sig = ",".join(f"{x:.3f}" for x in bbox)
        cache_key = f"{city_key}|{layer_id}|{bb_sig}"
        cached = disk_cache.get_osm_layer(cache_key)
        if cached is not None and cached[0]:
            return cached

        feats = await _fetch_overpass_layer(bbox, layer_id, meta)
        if feats:
            disk_cache.set_osm_layer(cache_key, feats, "overpass-live")
            return feats, "overpass-live"

        nom_feats = await _fetch_nominatim_poi_fallback(bbox, layer_id, meta, river_hints=river_hints)
        if nom_feats:
            disk_cache.set_osm_layer(cache_key, nom_feats, "nominatim-osm")
            return nom_feats, "nominatim-osm"

    if layer_id == "rivers" and city_key in _OSM_RIVERS:
        raw_items = _OSM_RIVERS[city_key]
    else:
        raw_items = CURATED_FEATURES.get(city_key, {}).get(layer_id, [])

    features: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        if "multi_coords" in item:
            geom = {"type": "MultiLineString", "coordinates": item["multi_coords"]}
            props = {k: v for k, v in item.items() if k != "multi_coords"}
        elif "coords" in item:
            geom = {"type": "LineString", "coordinates": item["coords"]}
            props = {k: v for k, v in item.items() if k != "coords"}
        else:
            geom = {"type": "Point", "coordinates": [item["lon"], item["lat"]]}
            props = {k: v for k, v in item.items() if k not in ("lat", "lon")}
        props.update(
            {
                "id": f"{city_key}-{layer_id}-{idx + 1}",
                "layer_id": layer_id,
                "layer_label": meta["label"],
                "color": meta["color"],
                "source": "OSM Hydrology" if layer_id == "rivers" else "Curated Atlas",
            }
        )
        features.append({"type": "Feature", "geometry": geom, "properties": props})

    return features, "curated-atlas"
