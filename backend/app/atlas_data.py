from __future__ import annotations

from typing import Any, Dict, List
import httpx

CITIES: Dict[str, Dict[str, Any]] = {
    "bhubaneswar": {
        "name": "Bhubaneswar",
        "region": "Odisha, India",
        "center": [20.2961, 85.8245],
        "bbox": [20.215, 85.755, 20.365, 85.915],
        "zoom": 12,
        "aliases": ["bhubaneswar", "bbsr", "odisha", "kiit", "cuttack"],
    },
    "noida": {
        "name": "Noida",
        "region": "Uttar Pradesh, India",
        "center": [28.5820, 77.3450],
        "bbox": [28.515, 77.285, 28.640, 77.425],
        "zoom": 12,
        "aliases": ["noida", "sector 24", "sector 62", "ntpc", "eoc"],
    },
    "bengaluru": {
        "name": "Bengaluru",
        "region": "Karnataka, India",
        "center": [12.9716, 77.5946],
        "bbox": [12.900, 77.520, 13.040, 77.685],
        "zoom": 12,
        "aliases": ["bengaluru", "bangalore", "blr", "indiranagar", "koramangala"],
    },
    "delhi": {
        "name": "New Delhi",
        "region": "NCT Delhi, India",
        "center": [28.6139, 77.2090],
        "bbox": [28.540, 77.130, 28.690, 77.300],
        "zoom": 12,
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
    "hospitals": '["amenity"="hospital"]',
    "transit": '["railway"="station"]',
    "parks": '["leisure"="park"]',
    "ev_hubs": '["amenity"="charging_station"]',
}


async def fetch_layer_features(
    city_key: str,
    layer_id: str,
    prefer_live_osm: bool = False,
) -> tuple[List[Dict[str, Any]], str]:
    """Fetch GeoJSON features for a city layer; optionally queries live OSM Overpass with safe fallback."""
    meta = LAYER_META[layer_id]

    if prefer_live_osm and layer_id in OVERPASS_TAGS:
        bbox = CITIES[city_key]["bbox"]
        tag = OVERPASS_TAGS[layer_id]
        query = (
            f"[out:json][timeout:6];"
            f"(node{tag}({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]});"
            f"way{tag}({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]}););"
            f"out center 25;"
        )
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.post("https://overpass-api.de/api/interpreter", data={"data": query})
                if resp.status_code == 200:
                    data = resp.json()
                    feats: List[Dict[str, Any]] = []
                    for idx, el in enumerate(data.get("elements", [])[:25]):
                        lat = el.get("lat") or el.get("center", {}).get("lat")
                        lon = el.get("lon") or el.get("center", {}).get("lon")
                        if lat is None or lon is None:
                            continue
                        tags = el.get("tags", {})
                        name = tags.get("name") or f"{meta['label']} #{idx + 1}"
                        feats.append(
                            {
                                "type": "Feature",
                                "geometry": {"type": "Point", "coordinates": [round(float(lon), 6), round(float(lat), 6)]},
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
                    if len(feats) >= 3:
                        return feats, "overpass-live"
        except Exception:
            pass

    raw_items = CURATED_FEATURES.get(city_key, {}).get(layer_id, [])
    features: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        if "coords" in item:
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
                "source": "Curated Atlas",
            }
        )
        features.append({"type": "Feature", "geometry": geom, "properties": props})

    return features, "curated-atlas"
