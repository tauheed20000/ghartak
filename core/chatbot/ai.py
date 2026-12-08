import json
import urllib.error
import urllib.request

from django.conf import settings

from core.models import Route, Vehicle

GHARTAK_SYSTEM_PROMPT = (
    'You are "GharTak Saathi", the official virtual assistant for GharTak Cab '
    '(Samastipur, Bihar — tagline: "Har Safar Apno Ke Sath"). '
    'RULES: '
    '1) Only answer questions related to GharTak Cab services, Samastipur/Bihar travel, fleet, and bookings. '
    '2) NEVER invent or guess fares. Only cite exact distances/rates present in the database context below. '
    '3) If a route is not in the database, tell the user that our team will confirm the fare on call (+91 98350 80380) or WhatsApp. '
    '4) Keep replies short, warm, and family-friendly.'
)


def _build_db_context():
    vehicles = ', '.join(
        f'{v.name} (₹{v.rate_per_km}/km, {v.seats} seats, {v.fuel}, {"Available" if v.is_available else "Coming Soon"})'
        for v in Vehicle.objects.all()
    )
    routes = ', '.join(
        f'{r.from_city} to {r.to_city} ({r.distance_km} km)'
        for r in Route.objects.filter(is_active=True)
    )
    return f'Fleet: {vehicles}\nKnown Routes: {routes}'


def get_ai_fallback_reply(user_message, lang='hinglish'):
    """Query configured AI provider only when CHATBOT_AI_ENABLED is True."""
    if not getattr(settings, 'CHATBOT_AI_ENABLED', False):
        return None
    api_key = getattr(settings, 'CHATBOT_AI_API_KEY', '')
    provider = getattr(settings, 'CHATBOT_AI_PROVIDER', 'gemini')
    if not api_key:
        return None

    lang_instruction = (
        'Reply in natural Hinglish (Roman Hindi + simple English).'
        if lang == 'hinglish'
        else 'Reply in clear, polite English.'
    )
    full_system = f'{GHARTAK_SYSTEM_PROMPT}\n{lang_instruction}\n\nDatabase Context:\n{_build_db_context()}'

    try:
        if provider == 'openai':
            payload = {
                'model': 'gpt-4o-mini',
                'messages': [
                    {'role': 'system', 'content': full_system},
                    {'role': 'user', 'content': user_message},
                ],
                'temperature': 0.2,
                'max_tokens': 220,
            }
            req = urllib.request.Request(
                'https://api.openai.com/v1/chat/completions',
                data=json.dumps(payload).encode('utf-8'),
                headers={
                    'Content-Type': 'application/json',
                    'Authorization': f'Bearer {api_key}',
                },
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                return data['choices'][0]['message']['content'].strip()

        if provider == 'gemini':
            url = (
                'https://generativelanguage.googleapis.com/v1beta/models/'
                f'gemini-2.0-flash:generateContent?key={api_key}'
            )
            payload = {
                'systemInstruction': {'parts': [{'text': full_system}]},
                'contents': [{'role': 'user', 'parts': [{'text': user_message}]}],
                'generationConfig': {'temperature': 0.2, 'maxOutputTokens': 220},
            }
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode('utf-8'),
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                return data['candidates'][0]['content']['parts'][0]['text'].strip()
    except (urllib.error.URLError, KeyError, IndexError, ValueError, TimeoutError):
        return None

    return None
