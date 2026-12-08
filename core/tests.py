from datetime import date, timedelta

from django.contrib import admin
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from core.models import Booking, Enquiry, Route, Testimonial, Vehicle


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
        for model in (Vehicle, Route, Booking, Testimonial, Enquiry):
            self.assertIn(model, admin.site._registry)
