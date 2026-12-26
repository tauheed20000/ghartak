import difflib
import re
from datetime import date, datetime, timedelta

from django.core.exceptions import ValidationError

from core.models import Booking, ChatFAQ, Enquiry, Route, Vehicle
from core.notifications import notify_owner_email, notify_owner_whatsapp
from core.services import (
    WHATSAPP_NUMBER,
    build_booking_whatsapp_url,
    calculate_fare,
    find_matching_route,
)
from core.validators import normalize_indian_phone, validate_indian_phone

from .ai import get_ai_fallback_reply

SESSION_KEY = 'chatbot_state'
CALL_URL = 'tel:+919835080380'
WHATSAPP_URL = f'https://wa.me/{WHATSAPP_NUMBER}?text=Namaste%20GharTak%20Cab!%20I%20need%20help%20with%20a%20cab.'

WELCOME_QUICK_REPLIES = [
    {'label': '🚗 Book a Cab', 'value': 'Book a Cab'},
    {'label': '💰 Get Fare Estimate', 'value': 'Get Fare Estimate'},
    {'label': '🛣️ Popular Routes', 'value': 'Popular Routes'},
    {'label': '❤️ Special Assist', 'value': 'Special Assist'},
    {'label': '🚙 Our Fleet', 'value': 'Our Fleet'},
    {'label': '✈️ Airport Taxi', 'value': 'Airport Taxi'},
    {'label': '❓ FAQs', 'value': 'FAQs'},
    {'label': '📞 Talk to Us', 'value': 'Talk to Us'},
]


def _t(lang, hinglish, english):
    return english if lang == 'english' else hinglish


def _get_state(session):
    state = session.get(SESSION_KEY)
    if not isinstance(state, dict):
        state = {'lang': 'hinglish', 'flow': None, 'step': None, 'data': {}}
        session[SESSION_KEY] = state
        session.modified = True
    state.setdefault('lang', 'hinglish')
    state.setdefault('flow', None)
    state.setdefault('step', None)
    state.setdefault('data', {})
    return state


def _save_state(session, state):
    session[SESSION_KEY] = state
    session.modified = True


def _reset_flow(session, state):
    state['flow'] = None
    state['step'] = None
    state['data'] = {}
    _save_state(session, state)


def _strip_emoji_prefix(text):
    cleaned = re.sub(r'^[^\w\s]+', '', (text or '').strip()).strip()
    return cleaned or (text or '').strip()


def _response(reply, intent, lang, quick_replies=None, actions=None):
    return {
        'reply': reply,
        'intent': intent,
        'lang': lang,
        'quick_replies': quick_replies or [],
        'actions': actions or [],
    }


def _welcome_response(lang, intent='welcome'):
    msg = _t(
        lang,
        'Hello! 🙏 Main GharTak Saathi hoon. Aapki kya madad karun?',
        'Hello! 🙏 I am GharTak Saathi. How may I assist you today?',
    )
    return _response(msg, intent, lang, quick_replies=WELCOME_QUICK_REPLIES)


def _vehicle_buttons():
    return [
        {'label': f'{v.name} (₹{v.rate_per_km}/km)', 'value': v.name}
        for v in Vehicle.objects.filter(is_available=True)
    ]


def _match_vehicle(text):
    norm = _strip_emoji_prefix(text).lower()
    available = list(Vehicle.objects.filter(is_available=True))
    for v in available:
        if v.name.lower() in norm or norm in v.name.lower() or v.slug.lower() == norm:
            return v
    for v in available:
        if v.category.lower() in norm:
            return v
        if v.category == 'mpv' and 'ertiga' in norm:
            return v
        if v.category == 'sedan' and ('skoda' in norm or 'slavia' in norm or 'rapid' in norm or 'dzire' in norm or 'aura' in norm):
            return v
        if v.category == 'hatchback' and ('wagon' in norm or 'swift' in norm):
            return v
    return None


def _parse_trip_mode(text):
    norm = _strip_emoji_prefix(text).lower()
    if any(k in norm for k in ('round', 'return', 'aana jana', 'both', 'two way')):
        return 'round_trip'
    if any(k in norm for k in ('one', 'single', 'ek taraf', 'drop')):
        return 'one_way'
    return None


def _parse_trip_type(text):
    norm = _strip_emoji_prefix(text).lower()
    if any(k in norm for k in ('special', 'assist', 'senior', 'elder', 'hospital', 'medical', 'aiims')):
        return 'special_assist'
    if any(k in norm for k in ('airport', 'flight', 'pat', 'dbr')):
        return 'airport'
    if any(k in norm for k in ('local', 'rental', 'hour', 'ghanta')):
        return 'local'
    if any(k in norm for k in ('outstation', 'city', 'bahar')):
        return 'outstation'
    return None


def _parse_date(text):
    raw = (text or '').strip().lower()
    today = date.today()
    if raw in ('today', 'aaj'):
        return today
    if raw in ('tomorrow', 'kal'):
        return today + timedelta(days=1)
    for fmt in ('%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%d %b %Y', '%d %B %Y'):
        try:
            parsed = datetime.strptime(text.strip(), fmt).date()
            return parsed
        except ValueError:
            continue
    return None


def _parse_time(text):
    raw = (text or '').strip().upper().replace('.', ':')
    for fmt in ('%H:%M', '%I:%M %p', '%I:%M%p', '%I %p', '%I%p'):
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            continue
    return None


def _match_faq(user_text):
    norm = ' '.join((user_text or '').strip().lower().split())
    if len(norm) < 2:
        return None

    best_faq = None
    best_score = 0.0
    user_words = set(re.findall(r'[a-z0-9]+', norm))

    for faq in ChatFAQ.objects.filter(is_active=True):
        score = 0.0
        keywords = faq.keyword_list()

        # Strong direct keyword / phrase match
        for kw in keywords:
            if kw in norm:
                score = max(score, 0.92 if len(kw) > 4 else 0.80)
            elif len(kw) >= 4:
                ratio = difflib.SequenceMatcher(None, norm, kw).ratio()
                score = max(score, ratio)
                for word in user_words:
                    if len(word) >= 4:
                        w_ratio = difflib.SequenceMatcher(None, word, kw).ratio()
                        if w_ratio >= 0.82:
                            score = max(score, w_ratio * 0.9)

        # Fuzzy match against question title
        q_norm = faq.question.lower()
        q_words = set(re.findall(r'[a-z0-9]+', q_norm))
        overlap = len(user_words & q_words)
        if overlap >= 2:
            score = max(score, 0.78)
        q_ratio = difflib.SequenceMatcher(None, norm, q_norm).ratio()
        score = max(score, q_ratio)

        if score > best_score:
            best_score = score
            best_faq = faq

    return best_faq if best_score >= 0.58 else None


def _detect_intent(text):
    norm = _strip_emoji_prefix(text).lower()
    if norm in ('start over', 'restart', 'reset', 'menu', 'hi', 'hello', 'namaste', 'hey'):
        return 'welcome'
    if any(k in norm for k in ('book a cab', 'book cab', 'cab book', 'book this cab', 'book airport', 'book special', 'booking karna')):
        return 'book_cab'
    if any(k in norm for k in ('fare estimate', 'get fare', 'estimate', 'kiraya', 'kitna paisa', 'price', 'rate batao', 'fare')):
        return 'fare_estimate'
    if any(k in norm for k in ('popular routes', 'routes', 'kahan ja sakte', 'destinations')):
        return 'popular_routes'
    if any(k in norm for k in ('special assist', 'senior', 'hospital', 'patient', 'elder', 'medical')):
        return 'special_assist'
    if any(k in norm for k in ('our fleet', 'fleet', 'cars', 'vehicles', 'kaun si gaadi', 'ertiga')):
        return 'our_fleet'
    if any(k in norm for k in ('airport taxi', 'airport', 'patna airport', 'darbhanga airport', 'flight')):
        return 'airport_taxi'
    if any(k in norm for k in ('faq', 'faqs', 'question', 'sawal', 'help topics')):
        return 'faqs_menu'
    if any(k in norm for k in ('talk to us', 'contact', 'phone number', 'call', 'helpline', 'support')):
        return 'talk_to_us'
    if any(k in norm for k in ('leave a message', 'leave message', 'callback', 'message chhodna')):
        return 'leave_message'
    return None


def _start_fare_flow(session, state):
    lang = state['lang']
    state['flow'] = 'fare_estimate'
    state['step'] = 'pickup'
    state['data'] = {}
    _save_state(session, state)

    msg = _t(
        lang,
        'Zaroor! Fare estimate ke liye batayein — aap kahan se pickup chahte hain? (Pickup city likhein ya select karein)',
        'Sure! To estimate your fare, where should we pick you up from?',
    )
    replies = [
        {'label': 'Samastipur', 'value': 'Samastipur'},
        {'label': 'Maheshpati, Ujiarpur', 'value': 'Maheshpati, Ujiarpur'},
        {'label': 'Darbhanga', 'value': 'Darbhanga'},
        {'label': 'Patna', 'value': 'Patna'},
        {'label': '🔄 Start Over', 'value': 'Start over'},
    ]
    return _response(msg, 'fare_estimate', lang, quick_replies=replies)


def _handle_fare_flow(message, session, state):
    lang = state['lang']
    step = state['step']
    data = state['data']
    clean = _strip_emoji_prefix(message)

    if step == 'pickup':
        if len(clean) < 2:
            return _response(
                _t(lang, 'Kripya sahi pickup city ya jagah ka naam likhein.', 'Please enter a valid pickup city or locality.'),
                'fare_estimate',
                lang,
            )
        data['pickup'] = clean
        state['step'] = 'drop'
        _save_state(session, state)
        replies = [
            {'label': 'Patna', 'value': 'Patna'},
            {'label': 'Patna Airport', 'value': 'Patna Airport'},
            {'label': 'Darbhanga Airport', 'value': 'Darbhanga Airport'},
            {'label': 'Muzaffarpur', 'value': 'Muzaffarpur'},
            {'label': 'Deoghar', 'value': 'Deoghar'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ]
        return _response(
            _t(lang, f'Thik hai, pickup: {clean}. Ab Drop city / destination batayein:', f'Got it, pickup from {clean}. Where would you like to go?'),
            'fare_estimate',
            lang,
            quick_replies=replies,
        )

    if step == 'drop':
        if len(clean) < 2:
            return _response(
                _t(lang, 'Kripya drop city ka naam likhein.', 'Please enter a valid drop destination.'),
                'fare_estimate',
                lang,
            )
        data['drop'] = clean
        state['step'] = 'trip_mode'
        _save_state(session, state)
        replies = [
            {'label': 'One Way', 'value': 'One Way'},
            {'label': 'Round Trip', 'value': 'Round Trip'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ]
        return _response(
            _t(lang, 'Kya aapko One Way chahiye ya Round Trip (aana-jana)?', 'Do you need a One Way or Round Trip?'),
            'fare_estimate',
            lang,
            quick_replies=replies,
        )

    if step == 'trip_mode':
        mode = _parse_trip_mode(clean)
        if not mode:
            return _response(
                _t(lang, 'Kripya One Way ya Round Trip select karein.', 'Please choose One Way or Round Trip.'),
                'fare_estimate',
                lang,
                quick_replies=[{'label': 'One Way', 'value': 'One Way'}, {'label': 'Round Trip', 'value': 'Round Trip'}],
            )
        data['trip_mode'] = mode
        state['step'] = 'vehicle'
        _save_state(session, state)
        replies = _vehicle_buttons() + [{'label': '🔄 Start Over', 'value': 'Start over'}]
        return _response(
            _t(lang, 'Kaun si gaadi pasand karenge?', 'Which cab category would you like?'),
            'fare_estimate',
            lang,
            quick_replies=replies,
        )

    if step == 'vehicle':
        vehicle = _match_vehicle(clean)
        if not vehicle:
            return _response(
                _t(lang, 'Kripya niche diye options mein se gaadi chunein:', 'Please pick one of the available cabs below:'),
                'fare_estimate',
                lang,
                quick_replies=_vehicle_buttons(),
            )

        pickup = data['pickup']
        drop = data['drop']
        trip_mode = data['trip_mode']
        route = find_matching_route(pickup, drop)

        if not route:
            _reset_flow(session, state)
            msg = _t(
                lang,
                f'Is route ka fare hum call pe batayenge ({pickup} → {drop} ka distance hamare database mein listed nahi hai). Humari 24×7 team turant sahi rate bata degi.',
                f'Is route ka fare hum call pe batayenge — "{pickup} → {drop}" distance is not listed in our database yet. Call or WhatsApp us for an exact upfront quote.',
            )
            return _response(
                msg,
                'fare_estimate_unknown',
                lang,
                quick_replies=[{'label': '🚗 Book a Cab', 'value': 'Book a Cab'}, {'label': '🔄 Start Over', 'value': 'Start over'}],
                actions=[
                    {'label': '📞 Call Now', 'url': CALL_URL, 'style': 'call'},
                    {'label': '💬 WhatsApp', 'url': WHATSAPP_URL, 'style': 'whatsapp'},
                ],
            )

        effective_km, est_fare = calculate_fare(route, trip_mode, vehicle)
        mode_label = 'Round Trip' if trip_mode == 'round_trip' else 'One Way'

        # Save quote context so "Book This Cab" skips already answered steps
        state['flow'] = None
        state['step'] = None
        state['data'] = {
            'prefill_pickup': pickup,
            'prefill_drop': drop,
            'prefill_trip_mode': trip_mode,
            'prefill_vehicle_id': vehicle.id,
        }
        _save_state(session, state)

        msg = _t(
            lang,
            f'✅ Estimated Fare ({vehicle.name} · {mode_label}):\n'
            f'Route: {pickup} → {drop} ({effective_km} km × ₹{vehicle.rate_per_km}/km)\n'
            f'💰 Estimated Fare: ₹{est_fare}\n'
            f'(Toll & parking extra as actuals. AC included.)',
            f'✅ Estimated Fare ({vehicle.name} · {mode_label}):\n'
            f'Route: {pickup} → {drop} ({effective_km} km × ₹{vehicle.rate_per_km}/km)\n'
            f'💰 Estimated Fare: ₹{est_fare}\n'
            f'(Toll & parking extra as actuals. AC included.)',
        )
        return _response(
            msg,
            'fare_estimate_result',
            lang,
            quick_replies=[
                {'label': '🚗 Book This Cab', 'value': 'Book This Cab'},
                {'label': '💰 Check Another Route', 'value': 'Get Fare Estimate'},
                {'label': '🔄 Start Over', 'value': 'Start over'},
            ],
        )

    _reset_flow(session, state)
    return _welcome_response(lang)


def _start_booking_flow(session, state, preset_trip_type=None, use_prefill=False):
    lang = state['lang']
    prev_data = state.get('data', {}) if use_prefill else {}

    data = {}
    if preset_trip_type:
        data['trip_type'] = preset_trip_type
    elif prev_data.get('prefill_pickup'):
        data['trip_type'] = 'airport' if 'airport' in prev_data['prefill_drop'].lower() else 'outstation'
        data['trip_mode'] = prev_data.get('prefill_trip_mode', 'one_way')
        data['pickup'] = prev_data['prefill_pickup']
        data['drop'] = prev_data['prefill_drop']
        data['vehicle_id'] = prev_data.get('prefill_vehicle_id')

    state['flow'] = 'book_cab'
    state['data'] = data

    if 'trip_type' not in data:
        state['step'] = 'trip_type'
        _save_state(session, state)
        replies = [
            {'label': 'Outstation', 'value': 'Outstation'},
            {'label': 'Local Rental', 'value': 'Local Rental'},
            {'label': 'Airport Taxi', 'value': 'Airport Taxi'},
            {'label': 'Special Assist', 'value': 'Special Assist'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ]
        return _response(
            _t(lang, 'Chaliye cab book karte hain! Kis tarah ki service chahiye?', 'Let’s book your cab! Which service do you need?'),
            'book_cab',
            lang,
            quick_replies=replies,
        )

    if 'pickup' in data and 'drop' in data:
        state['step'] = 'date'
        _save_state(session, state)
        return _response(
            _t(lang, f'Great! {data["pickup"]} → {data["drop"]} ke liye Pickup Date batayein (e.g. Tomorrow ya YYYY-MM-DD):', f'Great! Enter your Pickup Date for {data["pickup"]} → {data["drop"]} (e.g. Tomorrow or YYYY-MM-DD):'),
            'book_cab',
            lang,
            quick_replies=[{'label': 'Today', 'value': 'Today'}, {'label': 'Tomorrow', 'value': 'Tomorrow'}],
        )

    state['step'] = 'trip_mode'
    _save_state(session, state)
    return _response(
        _t(lang, 'Kya aapko One Way chahiye ya Round Trip?', 'Would you like One Way or Round Trip?'),
        'book_cab',
        lang,
        quick_replies=[{'label': 'One Way', 'value': 'One Way'}, {'label': 'Round Trip', 'value': 'Round Trip'}],
    )


def _handle_booking_flow(message, session, state):
    lang = state['lang']
    step = state['step']
    data = state['data']
    clean = _strip_emoji_prefix(message)

    if step == 'trip_type':
        tt = _parse_trip_type(clean)
        if not tt:
            return _response(
                _t(lang, 'Kripya Outstation, Local Rental, Airport Taxi ya Special Assist chunein.', 'Please choose Outstation, Local Rental, Airport Taxi, or Special Assist.'),
                'book_cab',
                lang,
                quick_replies=[
                    {'label': 'Outstation', 'value': 'Outstation'},
                    {'label': 'Local Rental', 'value': 'Local Rental'},
                    {'label': 'Airport Taxi', 'value': 'Airport Taxi'},
                    {'label': 'Special Assist', 'value': 'Special Assist'},
                ],
            )
        data['trip_type'] = tt
        state['step'] = 'trip_mode'
        _save_state(session, state)
        return _response(
            _t(lang, 'Trip mode select karein: One Way ya Round Trip?', 'Select trip mode: One Way or Round Trip?'),
            'book_cab',
            lang,
            quick_replies=[{'label': 'One Way', 'value': 'One Way'}, {'label': 'Round Trip', 'value': 'Round Trip'}],
        )

    if step == 'trip_mode':
        mode = _parse_trip_mode(clean)
        if not mode:
            return _response(
                _t(lang, 'Kripya One Way ya Round Trip select karein.', 'Please pick One Way or Round Trip.'),
                'book_cab',
                lang,
                quick_replies=[{'label': 'One Way', 'value': 'One Way'}, {'label': 'Round Trip', 'value': 'Round Trip'}],
            )
        data['trip_mode'] = mode
        state['step'] = 'pickup'
        _save_state(session, state)
        return _response(
            _t(lang, 'Pickup address / city batayein:', 'Enter your pickup address or city:'),
            'book_cab',
            lang,
            quick_replies=[{'label': 'Maheshpati, Ujiarpur', 'value': 'Maheshpati, Ujiarpur'}, {'label': 'Samastipur', 'value': 'Samastipur'}],
        )

    if step == 'pickup':
        if len(clean) < 2:
            return _response(_t(lang, 'Kripya sahi pickup address likhein.', 'Please enter a valid pickup address.'), 'book_cab', lang)
        data['pickup'] = clean
        state['step'] = 'drop'
        _save_state(session, state)
        return _response(
            _t(lang, 'Drop destination batayein:', 'Enter your drop destination:'),
            'book_cab',
            lang,
            quick_replies=[
                {'label': 'Patna Airport', 'value': 'Patna Airport'},
                {'label': 'Patna', 'value': 'Patna'},
                {'label': 'Darbhanga Airport', 'value': 'Darbhanga Airport'},
                {'label': 'Deoghar', 'value': 'Deoghar'},
            ],
        )

    if step == 'drop':
        if len(clean) < 2:
            return _response(_t(lang, 'Kripya sahi drop destination likhein.', 'Please enter a valid drop destination.'), 'book_cab', lang)
        data['drop'] = clean
        state['step'] = 'date'
        _save_state(session, state)
        return _response(
            _t(lang, 'Pickup date batayein (Today, Tomorrow ya YYYY-MM-DD):', 'Enter pickup date (Today, Tomorrow, or YYYY-MM-DD):'),
            'book_cab',
            lang,
            quick_replies=[{'label': 'Today', 'value': 'Today'}, {'label': 'Tomorrow', 'value': 'Tomorrow'}],
        )

    if step == 'date':
        parsed_date = _parse_date(clean)
        if not parsed_date:
            return _response(
                _t(lang, 'Date samajh nahi aayi. Kripya Today, Tomorrow ya YYYY-MM-DD format mein likhein.', 'Could not read that date. Please enter Today, Tomorrow, or YYYY-MM-DD.'),
                'book_cab',
                lang,
                quick_replies=[{'label': 'Today', 'value': 'Today'}, {'label': 'Tomorrow', 'value': 'Tomorrow'}],
            )
        if parsed_date < date.today():
            return _response(
                _t(lang, 'Beeti hui date select nahi kar sakte. Aaj ya aage ki date dein.', 'Pickup date cannot be in the past. Please choose today or a future date.'),
                'book_cab',
                lang,
            )
        data['date'] = parsed_date.isoformat()
        state['step'] = 'time'
        _save_state(session, state)
        return _response(
            _t(lang, 'Pickup time batayein (e.g. 06:30 AM ya 14:00):', 'Enter pickup time (e.g. 06:30 AM or 14:00):'),
            'book_cab',
            lang,
            quick_replies=[
                {'label': '06:30 AM', 'value': '06:30 AM'},
                {'label': '10:00 AM', 'value': '10:00 AM'},
                {'label': '04:00 PM', 'value': '04:00 PM'},
            ],
        )

    if step == 'time':
        parsed_time = _parse_time(clean)
        if not parsed_time:
            return _response(
                _t(lang, 'Time samajh nahi aaya. Example: 06:30 AM ya 18:00 likhein.', 'Please enter a valid time like 06:30 AM or 18:00.'),
                'book_cab',
                lang,
            )
        data['time'] = parsed_time.strftime('%H:%M')
        if data.get('vehicle_id'):
            state['step'] = 'name'
            _save_state(session, state)
            return _response(_t(lang, 'Passenger ka poora naam batayein:', 'Please enter the passenger’s full name:'), 'book_cab', lang)
        state['step'] = 'vehicle'
        _save_state(session, state)
        return _response(
            _t(lang, 'Kaun si cab chahiye?', 'Which cab would you like to book?'),
            'book_cab',
            lang,
            quick_replies=_vehicle_buttons(),
        )

    if step == 'vehicle':
        vehicle = _match_vehicle(clean)
        if not vehicle:
            return _response(
                _t(lang, 'Kripya available cabs mein se ek chunein:', 'Please select one of the available vehicles below:'),
                'book_cab',
                lang,
                quick_replies=_vehicle_buttons(),
            )
        data['vehicle_id'] = vehicle.id
        state['step'] = 'name'
        _save_state(session, state)
        return _response(_t(lang, 'Passenger ka poora naam batayein:', 'Please enter the passenger’s full name:'), 'book_cab', lang)

    if step == 'name':
        if len(clean) < 2:
            return _response(_t(lang, 'Kripya kam se kam 2 letters ka naam likhein.', 'Please enter a valid full name.'), 'book_cab', lang)
        data['name'] = clean
        state['step'] = 'phone'
        _save_state(session, state)
        return _response(
            _t(lang, 'Ab apna 10-digit Indian mobile number batayein:', 'Now please enter your 10-digit Indian mobile number:'),
            'book_cab',
            lang,
        )

    if step == 'phone':
        try:
            validate_indian_phone(clean)
        except ValidationError:
            return _response(
                _t(
                    lang,
                    'Ye valid 10-digit Indian mobile number nahi lag raha (6, 7, 8 ya 9 se shuru hona chahiye). Dobara likhein:',
                    'Please enter a valid 10-digit Indian mobile number (starting with 6–9):',
                ),
                'book_cab',
                lang,
            )
        phone_digits = normalize_indian_phone(clean)
        vehicle = Vehicle.objects.filter(id=data.get('vehicle_id'), is_available=True).first() or Vehicle.objects.filter(is_available=True).first()
        matched_route = find_matching_route(data['pickup'], data['drop'])
        eff_dist, est_fare = calculate_fare(matched_route, data['trip_mode'], vehicle)

        booking = Booking.objects.create(
            trip_type=data['trip_type'],
            trip_mode=data['trip_mode'],
            pickup=data['pickup'],
            drop=data['drop'],
            date=date.fromisoformat(data['date']),
            time=datetime.strptime(data['time'], '%H:%M').time(),
            distance_km=eff_dist,
            duration_text=matched_route.duration_text if matched_route else '',
            name=data['name'],
            phone=phone_digits,
            vehicle=vehicle,
            estimated_fare=est_fare,
            status='new_request',
            source='chatbot',
        )
        notify_owner_email(booking)
        notify_owner_whatsapp(booking)
        _reset_flow(session, state)

        fare_text = f'₹{booking.estimated_fare}' if booking.estimated_fare else _t(lang, 'Call pe confirm hoga', 'Fare on call')
        msg = _t(
            lang,
            f'🎉 Booking Request Save Ho Gayi!\n'
            f'Booking ID: {booking.booking_code}\n'
            f'Cab: {booking.vehicle.name}\n'
            f'Route: {booking.pickup} → {booking.drop}\n'
            f'Date & Time: {booking.date.strftime("%d %b %Y")} · {booking.time.strftime("%I:%M %p")}\n'
            f'Estimated Fare: {fare_text}\n\n'
            f'Instant driver confirmation ke liye niche "Confirm on WhatsApp" dabayein:',
            f'🎉 Booking Request Saved!\n'
            f'Booking ID: {booking.booking_code}\n'
            f'Cab: {booking.vehicle.name}\n'
            f'Route: {booking.pickup} → {booking.drop}\n'
            f'Date & Time: {booking.date.strftime("%d %b %Y")} · {booking.time.strftime("%I:%M %p")}\n'
            f'Estimated Fare: {fare_text}\n\n'
            f'Tap "Confirm on WhatsApp" below for instant driver assignment:',
        )
        return _response(
            msg,
            'booking_confirmed',
            lang,
            quick_replies=[{'label': '🔄 Start Over', 'value': 'Start over'}],
            actions=[
                {'label': 'Confirm on WhatsApp', 'url': build_booking_whatsapp_url(booking), 'style': 'whatsapp'},
                {'label': '📞 Call Now', 'url': CALL_URL, 'style': 'call'},
            ],
        )

    _reset_flow(session, state)
    return _welcome_response(lang)


def _start_leave_message_flow(session, state):
    lang = state['lang']
    last_unknown = state.get('data', {}).get('last_unmatched_message', '')
    state['flow'] = 'leave_message'
    state['step'] = 'name'
    state['data'] = {'last_unmatched_message': last_unknown}
    _save_state(session, state)
    return _response(
        _t(lang, 'Bilkul! Aapka message hamari team ko bhejne ke liye apna naam batayein:', 'Sure! To leave a message for our team, please enter your name:'),
        'leave_message',
        lang,
        quick_replies=[{'label': '🔄 Start Over', 'value': 'Start over'}],
    )


def _handle_leave_message_flow(message, session, state):
    lang = state['lang']
    step = state['step']
    data = state['data']
    clean = _strip_emoji_prefix(message)

    if step == 'name':
        if len(clean) < 2:
            return _response(_t(lang, 'Kripya apna naam likhein.', 'Please enter your name.'), 'leave_message', lang)
        data['name'] = clean
        state['step'] = 'phone'
        _save_state(session, state)
        return _response(
            _t(lang, 'Apna 10-digit Indian mobile number likhein:', 'Please enter your 10-digit Indian mobile number:'),
            'leave_message',
            lang,
        )

    if step == 'phone':
        try:
            validate_indian_phone(clean)
        except ValidationError:
            return _response(
                _t(lang, 'Kripya sahi 10-digit mobile number dein (6–9 se shuru):', 'Please enter a valid 10-digit Indian mobile number (starting with 6–9):'),
                'leave_message',
                lang,
            )
        data['phone'] = normalize_indian_phone(clean)
        state['step'] = 'message'
        _save_state(session, state)
        return _response(
            _t(lang, 'Aapka sawal ya trip requirement likhein:', 'Write your question or trip requirement:'),
            'leave_message',
            lang,
        )

    if step == 'message':
        if len(clean) < 3:
            return _response(_t(lang, 'Kripya apna message thoda detail mein likhein.', 'Please write a short message.'), 'leave_message', lang)
        enquiry = Enquiry.objects.create(
            name=data['name'],
            phone=data['phone'],
            message=clean,
            source='chatbot',
        )
        _reset_flow(session, state)
        msg = _t(
            lang,
            f'✅ Shukriya {enquiry.name}! Aapka message save ho gaya hai. Hamari Samastipur team jald hi +91 {enquiry.phone} par call karegi.',
            f'✅ Thank you {enquiry.name}! Your message has been saved. Our Samastipur team will call you shortly at +91 {enquiry.phone}.',
        )
        return _response(
            msg,
            'enquiry_saved',
            lang,
            quick_replies=[{'label': '🚗 Book a Cab', 'value': 'Book a Cab'}, {'label': '🔄 Start Over', 'value': 'Start over'}],
        )

    _reset_flow(session, state)
    return _welcome_response(lang)


def _reply_popular_routes(lang):
    routes = list(Route.objects.filter(is_active=True)[:8])
    lines = [f'• {r.from_city} → {r.to_city} (~{r.distance_km} km)' for r in routes]
    header = _t(lang, '🛣️ Samastipur se Popular Routes:', '🛣️ Popular Routes from Samastipur:')
    footer = _t(lang, 'Kisi bhi route ka exact fare janne ke liye "Get Fare Estimate" dabayein.', 'Tap "Get Fare Estimate" to check the exact fare for any route.')
    return _response(
        f'{header}\n' + '\n'.join(lines) + f'\n\n{footer}',
        'popular_routes',
        lang,
        quick_replies=[
            {'label': '💰 Get Fare Estimate', 'value': 'Get Fare Estimate'},
            {'label': '🚗 Book a Cab', 'value': 'Book a Cab'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ],
    )


def _reply_fleet(lang):
    vehicles = list(Vehicle.objects.all())
    lines = []
    for v in vehicles:
        status = 'Available' if v.is_available else 'Coming Soon'
        lines.append(f'• {v.name}: {v.seats} Seats, {v.bags} Bags, AC, Medical Kit — {status}')
    header = _t(lang, '🚙 Hamara GharTak Fleet:', '🚙 Our GharTak Fleet:')
    return _response(
        f'{header}\n' + '\n'.join(lines),
        'our_fleet',
        lang,
        quick_replies=[
            {'label': '🚗 Book a Cab', 'value': 'Book a Cab'},
            {'label': '💰 Get Fare Estimate', 'value': 'Get Fare Estimate'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ],
    )


def _reply_airport(lang):
    airport_routes = list(Route.objects.filter(is_active=True, to_city__icontains='Airport'))
    lines = [f'• {r.from_city} → {r.to_city} (~{r.distance_km} km)' for r in airport_routes]
    intro = _t(
        lang,
        '✈️ 24×7 Airport Taxi Service (Patna PAT & Darbhanga DBR):\nFlight tracking, doorstep pickup aur fixed per-km rates — chahe 3 AM ki flight ho.',
        '✈️ 24×7 Airport Taxi Service (Patna PAT & Darbhanga DBR):\nFlight tracking, doorstep pickup, and transparent per-km fares — even for 3 AM departures.',
    )
    body = intro + ('\n' + '\n'.join(lines) if lines else '')
    return _response(
        body,
        'airport_taxi',
        lang,
        quick_replies=[
            {'label': '✈️ Book Airport Cab', 'value': 'Book Airport Cab'},
            {'label': '💰 Get Fare Estimate', 'value': 'Get Fare Estimate'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ],
    )


def _reply_special_assist(lang):
    msg = _t(
        lang,
        '❤️ Special Assistance Rides (Elders & Hospital Care):\n'
        '• Doorstep se seat & hospital gate tak driver help\n'
        '• Patna AIIMS, PMCH & Darbhanga DMCH ke liye OPD wait & return\n'
        '• Comfortable Ertiga AC MPV\n'
        '• Family ko live WhatsApp updates',
        '❤️ Special Assistance Rides (Seniors & Medical Care):\n'
        '• Polite driver support from doorstep to hospital gate\n'
        '• Flexible OPD waiting & return for Patna AIIMS, PMCH & DMCH\n'
        '• Spacious Ertiga AC MPV\n'
        '• Live pickup & drop updates on family WhatsApp',
    )
    return _response(
        msg,
        'special_assist',
        lang,
        quick_replies=[
            {'label': '❤️ Book Special Assist', 'value': 'Book Special Assist'},
            {'label': '💰 Get Fare Estimate', 'value': 'Get Fare Estimate'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ],
    )


def _reply_faqs_menu(lang):
    faqs = list(ChatFAQ.objects.filter(is_active=True)[:6])
    msg = _t(
        lang,
        '❓ Aap apna sawal seedha type kar sakte hain ya niche ke topic par tap karein:',
        '❓ Type any question directly or tap one of the popular FAQ topics below:',
    )
    replies = [{'label': f.question.split('(')[0].strip()[:36], 'value': f.question} for f in faqs]
    replies.append({'label': '🔄 Start Over', 'value': 'Start over'})
    return _response(msg, 'faqs_menu', lang, quick_replies=replies)


def _reply_talk_to_us(lang):
    msg = _t(
        lang,
        '📞 GharTak Samastipur 24×7 Desk:\nPhone: +91 98350 80380 / +91 70046 27592\nEmail: info@ghartakcab.com\nSeedha call karein, WhatsApp karein ya message chhodein:',
        '📞 GharTak Samastipur 24×7 Desk:\nPhone: +91 98350 80380 / +91 70046 27592\nEmail: info@ghartakcab.com\nCall us directly, message on WhatsApp, or leave a callback request:',
    )
    return _response(
        msg,
        'talk_to_us',
        lang,
        quick_replies=[{'label': '📝 Leave a message', 'value': 'Leave a message'}, {'label': '🔄 Start Over', 'value': 'Start over'}],
        actions=[
            {'label': '📞 Call Now', 'url': CALL_URL, 'style': 'call'},
            {'label': '💬 WhatsApp', 'url': WHATSAPP_URL, 'style': 'whatsapp'},
        ],
    )


def _reply_fallback(message, session, state):
    lang = state['lang']
    ai_reply = get_ai_fallback_reply(message, lang=lang)
    if ai_reply:
        return _response(
            ai_reply,
            'ai_fallback',
            lang,
            quick_replies=[
                {'label': '🚗 Book a Cab', 'value': 'Book a Cab'},
                {'label': '💰 Get Fare Estimate', 'value': 'Get Fare Estimate'},
                {'label': '🔄 Start Over', 'value': 'Start over'},
            ],
        )

    state['data']['last_unmatched_message'] = message
    _save_state(session, state)

    msg = _t(
        lang,
        'Maaf kijiye, main samajh nahi paya. Kripya niche diye options chunein:',
        'Maaf kijiye, main samajh nahi paya — I didn’t quite catch that. Please choose one of the options below:',
    )
    return _response(
        msg,
        'fallback',
        lang,
        quick_replies=[
            {'label': '📝 Leave a message', 'value': 'Leave a message'},
            {'label': '🔄 Start Over', 'value': 'Start over'},
        ],
        actions=[
            {'label': '📞 Call Now', 'url': CALL_URL, 'style': 'call'},
            {'label': '💬 WhatsApp', 'url': WHATSAPP_URL, 'style': 'whatsapp'},
        ],
    )


def get_reply(message, session):
    """Process a user message with Django session state and return a structured reply dict."""
    state = _get_state(session)
    raw = (message or '').strip()
    norm = _strip_emoji_prefix(raw).lower()

    # Language switch commands
    if raw == '__lang_english__' or norm in ('switch to english', 'english'):
        state['lang'] = 'english'
        _save_state(session, state)
        if not state['flow']:
            return _welcome_response('english', intent='language_switch')
        return _response('Language switched to English. Please continue:', 'language_switch', 'english')

    if raw == '__lang_hinglish__' or norm in ('switch to hinglish', 'hinglish'):
        state['lang'] = 'hinglish'
        _save_state(session, state)
        if not state['flow']:
            return _welcome_response('hinglish', intent='language_switch')
        return _response('Language Hinglish set ho gayi hai. Kripya aage batayein:', 'language_switch', 'hinglish')

    # Initial welcome / Start Over
    if raw in ('__init__', '__welcome__', '') or norm in ('start over', 'restart', 'reset', 'menu'):
        _reset_flow(session, state)
        return _welcome_response(state['lang'], intent='welcome')

    # Allow explicit "Leave a message" anytime
    if norm in ('leave a message', 'leave message'):
        return _start_leave_message_flow(session, state)

    # Continue active multi-step flow if one is in progress
    if state['flow'] == 'fare_estimate':
        return _handle_fare_flow(raw, session, state)
    if state['flow'] == 'book_cab':
        return _handle_booking_flow(raw, session, state)
    if state['flow'] == 'leave_message':
        return _handle_leave_message_flow(raw, session, state)

    # Top-level intent matching
    intent = _detect_intent(raw)
    if intent == 'welcome':
        _reset_flow(session, state)
        return _welcome_response(state['lang'], intent='welcome')
    if intent == 'fare_estimate':
        return _start_fare_flow(session, state)
    if intent == 'book_cab':
        if 'airport' in norm:
            return _start_booking_flow(session, state, preset_trip_type='airport')
        if 'special' in norm:
            return _start_booking_flow(session, state, preset_trip_type='special_assist')
        if 'book this cab' in norm:
            return _start_booking_flow(session, state, use_prefill=True)
        return _start_booking_flow(session, state)
    if intent == 'popular_routes':
        return _reply_popular_routes(state['lang'])
    if intent == 'our_fleet':
        return _reply_fleet(state['lang'])
    if intent == 'airport_taxi':
        return _reply_airport(state['lang'])
    if intent == 'special_assist':
        return _reply_special_assist(state['lang'])
    if intent == 'faqs_menu':
        return _reply_faqs_menu(state['lang'])
    if intent == 'talk_to_us':
        return _reply_talk_to_us(state['lang'])

    # Database FAQ keyword + fuzzy matching
    faq = _match_faq(raw)
    if faq:
        answer = faq.answer_english if state['lang'] == 'english' else faq.answer_hinglish
        return _response(
            answer,
            f'faq:{faq.id}',
            state['lang'],
            quick_replies=[
                {'label': '🚗 Book a Cab', 'value': 'Book a Cab'},
                {'label': '❓ FAQs', 'value': 'FAQs'},
                {'label': '🔄 Start Over', 'value': 'Start over'},
            ],
        )

    return _reply_fallback(raw, session, state)
