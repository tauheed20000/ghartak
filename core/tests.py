from datetime import date, timedelta
import json

from django.conf import settings
from django.contrib import admin
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from core.models import Booking, ChatFAQ, ChatLog, Enquiry, Route, Testimonial, Vehicle


class GharTakBookingFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')

    def setUp(self):
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()

    def test_homepage_uses_database_data_and_approved_testimonials_only(self):
        Testimonial.objects.create(
            name='Hidden Reviewer',
            city='Samastipur',
            text='Should not appear yet',
            rating=4,
            is_approved=False,
        )
        response = self.client.get(reverse('core:home'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('Ertiga / 7-Seater MPV', html)
        self.assertIn('Patna Airport', html)
        self.assertIn('Rajeshwar Prasad', html)
        self.assertNotIn('Hidden Reviewer', html)

    def test_search_calculates_one_way_and_round_trip_fares(self):
        # Known route: Samastipur/Maheshpati -> Patna Airport = 95 km; Ertiga = 14/km
        one_way = self.client.get(
            reverse('core:search'),
            {
                'trip_type': 'airport',
                'trip_mode': 'one_way',
                'pickup': 'Maheshpati, Ujiarpur',
                'drop': 'Patna Airport',
                'date': self.tomorrow,
                'time': '06:30',
            },
        )
        self.assertEqual(one_way.status_code, 200)
        one_way_html = one_way.content.decode('utf-8')
        self.assertIn('1330', one_way_html)  # 95 * 14
        self.assertNotIn('Tempo Traveller', one_way_html)  # unavailable excluded

        round_trip = self.client.get(
            reverse('core:search'),
            {
                'trip_type': 'airport',
                'trip_mode': 'round_trip',
                'pickup': 'Samastipur',
                'drop': 'Patna Airport',
                'date': self.tomorrow,
                'time': '06:30',
            },
        )
        self.assertEqual(round_trip.status_code, 200)
        self.assertIn('2660', round_trip.content.decode('utf-8'))  # 95 * 2 * 14

    def test_search_unknown_distance_shows_fare_on_call(self):
        response = self.client.get(
            reverse('core:search'),
            {
                'trip_type': 'outstation',
                'trip_mode': 'one_way',
                'pickup': 'Samastipur',
                'drop': 'Ranchi',
                'date': self.tomorrow,
                'time': '08:00',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('Fare on call', response.content.decode('utf-8'))

    def test_booking_validates_indian_phone_and_confirms_with_whatsapp(self):
        ertiga = Vehicle.objects.get(slug='ertiga-7-seater-mpv')
        book_url = reverse('core:book', args=[ertiga.slug])

        # Invalid phone should fail validation
        bad_resp = self.client.post(
            book_url,
            {
                'trip_type': 'outstation',
                'trip_mode': 'one_way',
                'pickup': 'Samastipur',
                'drop': 'Patna',
                'date': self.tomorrow,
                'time': '07:00',
                'name': 'Ramesh Kumar',
                'phone': '12345',
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertIn('10-digit Indian mobile number', bad_resp.content.decode('utf-8'))
        self.assertEqual(Booking.objects.count(), 0)

        # Valid 10-digit phone (+91 prefixed) normalizes and creates booking
        good_resp = self.client.post(
            book_url,
            {
                'trip_type': 'outstation',
                'trip_mode': 'round_trip',
                'pickup': 'Samastipur',
                'drop': 'Patna',
                'date': self.tomorrow,
                'time': '07:00',
                'name': 'Ramesh Kumar',
                'phone': '+91 98350 80380',
                'notes': 'Near railway station gate',
            },
        )
        self.assertEqual(good_resp.status_code, 302)
        booking = Booking.objects.get()
        self.assertEqual(booking.phone, '9835080380')
        self.assertEqual(booking.estimated_fare, 90 * 2 * 14)  # 2520
        self.assertEqual(booking.status, 'pending')

        confirm_resp = self.client.get(
            reverse('core:booking_confirmation', args=[booking.booking_code])
        )
        self.assertEqual(confirm_resp.status_code, 200)
        confirm_html = confirm_resp.content.decode('utf-8')
        self.assertIn(booking.booking_code, confirm_html)
        self.assertIn('Send to WhatsApp', confirm_html)
        self.assertIn('https://wa.me/919835080380?text=', confirm_html)

    def test_csrf_enforced_on_booking_post(self):
        csrf_client = Client(enforce_csrf_checks=True)
        ertiga = Vehicle.objects.get(slug='ertiga-7-seater-mpv')
        resp = csrf_client.post(
            reverse('core:book', args=[ertiga.slug]),
            {'name': 'Test User', 'phone': '9835080380'},
        )
        self.assertEqual(resp.status_code, 403)

    def test_enquiry_submission_and_validation(self):
        resp = self.client.post(
            reverse('core:enquiry'),
            {
                'name': 'Suman Verma',
                'phone': '9876543210',
                'message': 'Need an Ertiga for Darbhanga wedding pickup.',
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Enquiry.objects.filter(name='Suman Verma', phone='9876543210').exists())

    def test_admin_branding_and_models_registered(self):
        self.assertEqual(admin.site.site_header, 'GharTak Admin')
        for model in (Vehicle, Route, Booking, Testimonial, Enquiry, ChatFAQ, ChatLog):
            self.assertIn(model, admin.site._registry)
        self.assertIn('source', admin.site._registry[Booking].list_filter)
        self.assertIn('source', admin.site._registry[Enquiry].list_filter)


class GharTakSaathiChatbotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')

    def _chat(self, message):
        return self.client.post(
            reverse('core:chat_api'),
            data=json.dumps({'message': message}),
            content_type='application/json',
        )

    def test_welcome_message_and_eight_quick_replies(self):
        resp = self._chat('__init__')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn('Main GharTak Saathi hoon', data['reply'])
        self.assertEqual(len(data['quick_replies']), 8)
        self.assertEqual(ChatLog.objects.count(), 0)  # __init__ doesn't pollute ChatLog

    def test_fare_estimate_known_and_unknown_routes(self):
        self._chat('Get Fare Estimate')
        self._chat('Samastipur')
        self._chat('Patna Airport')
        self._chat('Round Trip')
        res = self._chat('Ertiga / 7-Seater MPV').json()
        self.assertIn('2660', res['reply'])  # 95 * 2 * 14
        self.assertEqual(res['intent'], 'fare_estimate_result')

        # Unknown route must never invent a fare
        self._chat('Get Fare Estimate')
        self._chat('Samastipur')
        self._chat('Mumbai')
        self._chat('One Way')
        unknown = self._chat('Sedan').json()
        self.assertIn('Is route ka fare hum call pe batayenge', unknown['reply'])
        self.assertEqual(unknown['intent'], 'fare_estimate_unknown')
        self.assertTrue(any('Call Now' in a['label'] for a in unknown['actions']))

    def test_chatbot_booking_flow_validates_phone_and_saves_chatbot_source(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self._chat('Book a Cab')
        self._chat('Airport Taxi')
        self._chat('One Way')
        self._chat('Maheshpati, Ujiarpur')
        self._chat('Patna Airport')
        self._chat(tomorrow)
        self._chat('06:30 AM')
        self._chat('Sedan')
        self._chat('Anjali Devi')

        bad_phone = self._chat('12345').json()
        self.assertEqual(Booking.objects.count(), 0)
        self.assertIn('10-digit', bad_phone['reply'])

        confirmed = self._chat('+91 98350 80380').json()
        self.assertEqual(confirmed['intent'], 'booking_confirmed')
        booking = Booking.objects.get()
        self.assertEqual(booking.source, 'chatbot')
        self.assertEqual(booking.status, 'pending')
        self.assertEqual(booking.estimated_fare, 95 * 11)  # 1045
        self.assertIn(booking.booking_code, confirmed['reply'])
        self.assertTrue(
            any(
                a['label'] == 'Confirm on WhatsApp'
                and a['url'].startswith('https://wa.me/919835080380?text=')
                for a in confirmed['actions']
            )
        )

    def test_faq_matching_language_toggle_and_info_intents(self):
        self.assertEqual(ChatFAQ.objects.count(), 15)
        self.assertFalse(settings.CHATBOT_AI_ENABLED)

        # Hinglish FAQ match (fuzzy + keyword)
        faq_hi = self._chat('upi ya cash payment kaise kare?').json()
        self.assertTrue(faq_hi['intent'].startswith('faq:'))
        self.assertIn('UPI', faq_hi['reply'])

        # Switch to English and ask cancellation FAQ
        self._chat('__lang_english__')
        faq_en = self._chat('cancelation policy').json()
        self.assertEqual(faq_en['lang'], 'english')
        self.assertIn('Free cancellation', faq_en['reply'])

        # Database-backed info replies
        self.assertIn('Patna Airport', self._chat('Popular Routes').json()['reply'])
        self.assertIn('Ertiga', self._chat('Our Fleet').json()['reply'])
        self.assertIn('24×7 Airport', self._chat('Airport Taxi').json()['reply'])
        self.assertIn('AIIMS', self._chat('Special Assist').json()['reply'])

    def test_fallback_leave_message_and_start_over(self):
        fb = self._chat('xyzzy random unknown query').json()
        self.assertEqual(fb['intent'], 'fallback')
        self.assertIn('Maaf kijiye, main samajh nahi paya', fb['reply'])
        self.assertTrue(any('Call Now' in a['label'] for a in fb['actions']))

        self._chat('Leave a message')
        self._chat('Manoj Thakur')
        self._chat('9876543210')
        saved = self._chat('Need cab for Darbhanga hospital tomorrow morning').json()
        self.assertEqual(saved['intent'], 'enquiry_saved')
        self.assertTrue(Enquiry.objects.filter(name='Manoj Thakur', source='chatbot').exists())

        # Start over resets active flow back to welcome
        self._chat('Book a Cab')
        reset = self._chat('Start over').json()
        self.assertEqual(reset['intent'], 'welcome')
        self.assertGreater(ChatLog.objects.count(), 3)

    def test_chat_api_enforces_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        resp = csrf_client.post(
            reverse('core:chat_api'),
            data=json.dumps({'message': 'hi'}),
            content_type='application/json',
        )
        self.assertEqual(resp.status_code, 403)
