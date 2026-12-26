"""Curated Bihar, Samastipur & major Indian locations for instant suggestions and GPS fallback."""

import math

BIHAR_POPULAR_PLACES = [
    {
        'name': 'Samastipur',
        'address': 'Bihar, India',
        'display_name': 'Samastipur, Bihar, India',
        'lat': 25.8597,
        'lng': 85.7839,
        'aliases': ('samastipur', 'samastipur town'),
    },
    {
        'name': 'Samastipur Railway Station',
        'address': 'Samastipur Jn., Railway Colony, Samastipur, Bihar, India',
        'display_name': 'Samastipur Railway Station, Samastipur, Bihar, India',
        'lat': 25.8593,
        'lng': 85.7866,
        'aliases': ('samastipur junction', 'samastipur railway station', 'station road'),
    },
    {
        'name': 'Maheshpatti, Ujiarpur',
        'address': 'Ujiarpur, Samastipur, Bihar, India',
        'display_name': 'Maheshpatti, Ujiarpur, Samastipur, Bihar, India',
        'lat': 25.7365,
        'lng': 85.8180,
        'aliases': ('maheshpati', 'maheshpatti', 'ujiarpur'),
    },
    {
        'name': 'Kashipur, Samastipur',
        'address': 'Kashipur, Samastipur, Bihar, India',
        'display_name': 'Kashipur, Samastipur, Bihar, India',
        'lat': 25.8555,
        'lng': 85.7745,
        'aliases': ('kashipur',),
    },
    {
        'name': 'Tajpur Road, Samastipur',
        'address': 'Tajpur, Samastipur, Bihar, India',
        'display_name': 'Tajpur Road, Samastipur, Bihar, India',
        'lat': 25.8570,
        'lng': 85.7020,
        'aliases': ('tajpur', 'tajpur road'),
    },
    {
        'name': 'Dalsinghsarai',
        'address': 'Dalsinghsarai, Samastipur, Bihar, India',
        'display_name': 'Dalsinghsarai, Samastipur, Bihar, India',
        'lat': 25.6675,
        'lng': 85.8355,
        'aliases': ('dalsinghsarai', 'dalsingh sarai'),
    },
    {
        'name': 'Rosera',
        'address': 'Rosera, Samastipur, Bihar, India',
        'display_name': 'Rosera, Samastipur, Bihar, India',
        'lat': 25.7525,
        'lng': 86.0260,
        'aliases': ('rosera',),
    },
    {
        'name': 'Patori',
        'address': 'Shahpur Patori, Samastipur, Bihar, India',
        'display_name': 'Patori, Samastipur, Bihar, India',
        'lat': 25.6470,
        'lng': 85.5520,
        'aliases': ('patori', 'shahpur patori'),
    },
    {
        'name': 'Pusa (RPCAU)',
        'address': 'Pusa, Samastipur, Bihar, India',
        'display_name': 'Pusa, Samastipur, Bihar, India',
        'lat': 25.9830,
        'lng': 85.6735,
        'aliases': ('pusa', 'rpcau'),
    },
    {
        'name': 'Patna Airport',
        'address': 'Jay Prakash Narayan International Airport, Patna, Bihar, India',
        'display_name': 'Patna Airport, Patna, Bihar, India',
        'lat': 25.5913,
        'lng': 85.0880,
        'aliases': ('patna airport', 'pat', 'jai prakash narayan airport'),
    },
    {
        'name': 'Patna Junction',
        'address': 'Fraser Road Area, Patna, Bihar, India',
        'display_name': 'Patna Junction, Patna, Bihar, India',
        'lat': 25.6030,
        'lng': 85.1376,
        'aliases': ('patna', 'patna junction'),
    },
    {
        'name': 'AIIMS Patna',
        'address': 'Phulwari Sharif, Patna, Bihar, India',
        'display_name': 'AIIMS Patna, Phulwari Sharif, Patna, Bihar, India',
        'lat': 25.5612,
        'lng': 85.0414,
        'aliases': ('aiims patna', 'patna aiims'),
    },
    {
        'name': 'PMCH Patna',
        'address': 'Ashok Rajpath, Patna, Bihar, India',
        'display_name': 'PMCH Patna, Ashok Rajpath, Patna, Bihar, India',
        'lat': 25.6207,
        'lng': 85.1604,
        'aliases': ('pmch', 'pmch patna'),
    },
    {
        'name': 'Darbhanga Airport',
        'address': 'Darbhanga Airport (DBR), Darbhanga, Bihar, India',
        'display_name': 'Darbhanga Airport, Darbhanga, Bihar, India',
        'lat': 26.1924,
        'lng': 85.9182,
        'aliases': ('darbhanga airport', 'dbr'),
    },
    {
        'name': 'Darbhanga',
        'address': 'Darbhanga Division, Bihar, India',
        'display_name': 'Darbhanga, Bihar, India',
        'lat': 26.1542,
        'lng': 85.8918,
        'aliases': ('darbhanga', 'dmch'),
    },
    {
        'name': 'Muzaffarpur',
        'address': 'Muzaffarpur, Tirhut Division, Bihar, India',
        'display_name': 'Muzaffarpur, Bihar, India',
        'lat': 26.1209,
        'lng': 85.3647,
        'aliases': ('muzaffarpur',),
    },
    {
        'name': 'Begusarai',
        'address': 'Begusarai, Bihar, India',
        'display_name': 'Begusarai, Bihar, India',
        'lat': 25.4182,
        'lng': 86.1272,
        'aliases': ('begusarai', 'barauni'),
    },
    {
        'name': 'Hajipur',
        'address': 'Hajipur, Vaishali, Bihar, India',
        'display_name': 'Hajipur, Bihar, India',
        'lat': 25.6892,
        'lng': 85.2089,
        'aliases': ('hajipur', 'vaishali'),
    },
    {
        'name': 'Deoghar',
        'address': 'Baba Baidyanath Dham, Deoghar, Jharkhand, India',
        'display_name': 'Deoghar, Jharkhand, India',
        'lat': 24.4852,
        'lng': 86.6947,
        'aliases': ('deoghar', 'baidyanath dham'),
    },
    {
        'name': 'Sitamarhi',
        'address': 'Sitamarhi, Bihar, India',
        'display_name': 'Sitamarhi, Bihar, India',
        'lat': 26.5955,
        'lng': 85.4900,
        'aliases': ('sitamarhi',),
    },
    {
        'name': 'Madhubani',
        'address': 'Madhubani, Bihar, India',
        'display_name': 'Madhubani, Bihar, India',
        'lat': 26.3483,
        'lng': 86.0712,
        'aliases': ('madhubani',),
    },
    {
        'name': 'Gaya',
        'address': 'Gaya & Bodh Gaya, Bihar, India',
        'display_name': 'Gaya, Bihar, India',
        'lat': 24.7914,
        'lng': 85.0002,
        'aliases': ('gaya', 'bodh gaya'),
    },
    {
        'name': 'Rajgir',
        'address': 'Rajgir, Nalanda, Bihar, India',
        'display_name': 'Rajgir, Nalanda, Bihar, India',
        'lat': 25.0285,
        'lng': 85.4216,
        'aliases': ('rajgir', 'nalanda'),
    },
    {
        'name': 'Bhagalpur',
        'address': 'Bhagalpur, Bihar, India',
        'display_name': 'Bhagalpur, Bihar, India',
        'lat': 25.2425,
        'lng': 86.9842,
        'aliases': ('bhagalpur',),
    },
    {
        'name': 'Purnia',
        'address': 'Purnia, Bihar, India',
        'display_name': 'Purnia, Bihar, India',
        'lat': 25.7771,
        'lng': 87.4753,
        'aliases': ('purnia', 'purnea'),
    },
    {
        'name': 'Khagaria',
        'address': 'Khagaria, Bihar, India',
        'display_name': 'Khagaria, Bihar, India',
        'lat': 25.5023,
        'lng': 86.4730,
        'aliases': ('khagaria',),
    },
    {
        'name': 'Motihari',
        'address': 'Motihari, East Champaran, Bihar, India',
        'display_name': 'Motihari, Bihar, India',
        'lat': 26.6486,
        'lng': 84.9165,
        'aliases': ('motihari',),
    },
    {
        'name': 'Varanasi',
        'address': 'Varanasi, Uttar Pradesh, India',
        'display_name': 'Varanasi, Uttar Pradesh, India',
        'lat': 25.3176,
        'lng': 82.9739,
        'aliases': ('varanasi', 'kashi', 'banaras'),
    },
    {
        'name': 'Ranchi',
        'address': 'Ranchi, Jharkhand, India',
        'display_name': 'Ranchi, Jharkhand, India',
        'lat': 23.3441,
        'lng': 85.3096,
        'aliases': ('ranchi',),
    },
    {
        'name': 'Kolkata',
        'address': 'Kolkata, West Bengal, India',
        'display_name': 'Kolkata, West Bengal, India',
        'lat': 22.5726,
        'lng': 88.3639,
        'aliases': ('kolkata', 'calcutta'),
    },
]

DEFAULT_POPULAR_PICKUPS = [
    {k: p[k] for k in ('name', 'address', 'display_name', 'lat', 'lng')}
    for p in BIHAR_POPULAR_PLACES[:5]
]

DEFAULT_POPULAR_DROPS = [
    {k: p[k] for k in ('name', 'address', 'display_name', 'lat', 'lng')}
    for p in BIHAR_POPULAR_PLACES
    if p['name'] in ('Patna Airport', 'Patna Junction', 'AIIMS Patna', 'Darbhanga Airport', 'Muzaffarpur')
]


def search_known_places(query, limit=5):
    """Return matching curated Bihar/India places for instant search or fallback."""
    norm = ' '.join((query or '').strip().lower().split())
    if len(norm) < 2:
        return []
    matches = []
    for place in BIHAR_POPULAR_PLACES:
        haystack = f"{place['name']} {place['address']} {' '.join(place['aliases'])}".lower()
        if norm in haystack:
            matches.append({k: place[k] for k in ('name', 'address', 'display_name', 'lat', 'lng')})
            if len(matches) >= limit:
                break
    return matches


def nearest_known_place(lat, lng):
    """Return the nearest curated place name/address for GPS reverse fallback."""
    best = None
    best_dist = float('inf')
    for place in BIHAR_POPULAR_PLACES:
        d = math.hypot(lat - place['lat'], lng - place['lng'])
        if d < best_dist:
            best_dist = d
            best = place
    if best:
        return {
            'name': f"Near {best['name']}",
            'address': best['address'],
            'display_name': f"Near {best['name']}, {best['address']}",
            'lat': round(float(lat), 6),
            'lng': round(float(lng), 6),
        }
    return {
        'name': f'Pinned ({float(lat):.4f}, {float(lng):.4f})',
        'address': 'Bihar, India',
        'display_name': f'Pinned ({float(lat):.4f}, {float(lng):.4f}), Bihar, India',
        'lat': round(float(lat), 6),
        'lng': round(float(lng), 6),
    }
