import json
from datetime import date, datetime, time, timedelta
from io import BytesIO
from unittest.mock import patch

from django.conf import settings
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from core.maps.providers import GoogleMapsProvider
from core.models import (
    AirportFare,
    Booking,
    ChatFAQ,
    ChatLog,
    DistanceCache,
    Enquiry,
    FareSettings,
    LocalPackage,
    Route,
    Testimonial,
    Vehicle,
)
from core.pricing import calculate_booking_fare, recommend_vehicle


def _enable_sample_rates():
    """Helper for tests verifying numeric fare calculations."""
    Vehicle.objects.filter(slug='ertiga-7-seater-mpv').update(rate_per_km=14)
    Vehicle.objects.filter(slug='sedan').update(rate_per_km=11)
    Vehicle.objects.filter(slug='hatchback').update(rate_per_km=10)
    fs = FareSettings.get_solo()
    fs.min_km_one_way = 50
    fs.min_km_per_day_round_trip = 200
    fs.driver_allowance_per_day = 300
    fs.night_charge = 250
    fs.special_assist_fee = 200
    fs.save()
    LocalPackage.objects.filter(code='4hr-40km', vehicle__slug='sedan').update(price=999)
    AirportFare.objects.filter(airport_code='PAT', vehicle__slug='sedan').update(fixed_price=1599)


class FareCalculationAndRecommendationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')

    def test_zero_rates_always_return_fare_on_call(self):
        ertiga = Vehicle.objects.get(slug='ertiga-7-seater-mpv')
        self.assertEqual(ertiga.rate_per_km, 0)
        fare = calculate_booking_fare(
            trip_type='outstation',
            trip_mode='one_way',
            vehicle=ertiga,
            distance_km=95,
            pickup_date=date.today() + timedelta(days=1),
            pickup_time=time(10, 0),
        )
        self.assertIsNone(fare['estimated_fare'])
        self.assertTrue(fare['fare_on_call'])

    def test_one_way_round_trip_local_airport_night_and_special_assist_fares(self):
        _enable_sample_rates()
        sedan = Vehicle.objects.get(slug='sedan')
        ertiga = Vehicle.objects.get(slug='ertiga-7-seater-mpv')
        fs = FareSettings.get_solo()

        # One way below min_km (30 km -> billed 50 km) + night charge (23:00)
        one_way = calculate_booking_fare(
            trip_type='outstation',
            trip_mode='one_way',
            vehicle=sedan,
            distance_km=30,
            pickup_date=date.today() + timedelta(days=1),
            pickup_time=time(23, 0),
            fare_settings=fs,
        )
        self.assertEqual(one_way['estimated_fare'], 50 * 11 + 250)  # 800

        # Round trip 2 days (distance 90*2=180 < min 200*2=400) + driver allowance 300*2 + special assist 200
        d1 = date.today() + timedelta(days=1)
        d2 = d1 + timedelta(days=1)
        rt = calculate_booking_fare(
            trip_type='special_assist',
            trip_mode='round_trip',
            vehicle=ertiga,
            distance_km=90,
            pickup_date=d1,
            return_date=d2,
            pickup_time=time(9, 0),
            fare_settings=fs,
        )
        self.assertEqual(rt['estimated_fare'], 400 * 14 + 300 * 2 + 200)  # 6400

        # Local package
        local_fare = calculate_booking_fare(
            trip_type='local',
            trip_mode='one_way',
            vehicle=sedan,
            pickup_date=d1,
            pickup_time=time(10, 0),
            local_package_code='4hr-40km',
            fare_settings=fs,
        )
        self.assertEqual(local_fare['estimated_fare'], 999)

        # Airport fixed fare
        ap_fare = calculate_booking_fare(
            trip_type='airport',
            trip_mode='one_way',
            vehicle=sedan,
            distance_km=95,
            pickup_date=d1,
            pickup_time=time(10, 0),
            airport_code='PAT',
            fare_settings=fs,
        )
        self.assertEqual(ap_fare['estimated_fare'], 1599)

    def test_recommend_vehicle_by_passenger_count(self):
        vehicles = list(Vehicle.objects.all())
        # Hatchback is Coming Soon (is_available=False), so <=4 passengers recommends available Skoda Sedan
        self.assertEqual(recommend_vehicle(vehicles, 3).category, 'sedan')
        self.assertEqual(recommend_vehicle(vehicles, 6).category, 'mpv')
        # Tempo is coming soon (is_available=False), so 8 passengers returns None (no vehicle has seats >= 8 available)
        self.assertIsNone(recommend_vehicle(vehicles, 8))


class AutomaticBookingFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')
        _enable_sample_rates()

    def setUp(self):
        cache.clear()
        self.tomorrow = (date.today() + timedelta(days=1)).isoformat()
        # Seed 30-day distance cache for Samastipur -> Patna Airport so OSRM network isn't required in unit tests
        DistanceCache.objects.create(
            origin_key='25.8600,85.7800',
            dest_key='25.5913,85.0880',
            origin_lat=25.8600,
            origin_lng=85.7800,
            dest_lat=25.5913,
            dest_lng=85.0880,
            distance_km=95.0,
            duration_minutes=150,
        )

    def test_hero_validation_requires_selected_coords_and_distinct_points(self):
        resp = self.client.post(
            reverse('core:booking_select'),
            {
                'trip_type': 'outstation',
                'trip_mode': 'one_way',
                'pickup': 'Typed without selecting',
                'drop': 'Patna',
                'date': self.tomorrow,
                'time': '10:00',
                'passengers': '4',
            },
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Please select a valid pickup location', resp.content.decode('utf-8'))

        # Same coordinates rejected
        same_resp = self.client.post(
            reverse('core:booking_select'),
            {
                'trip_type': 'outstation',
                'trip_mode': 'one_way',
                'pickup': 'Samastipur',
                'pickup_lat': '25.8600',
                'pickup_lng': '85.7800',
                'drop': 'Samastipur Town',
                'drop_lat': '25.8600',
                'drop_lng': '85.7800',
                'date': self.tomorrow,
                'time': '10:00',
                'passengers': '4',
            },
        )
        self.assertEqual(same_resp.status_code, 400)
        self.assertIn('cannot be the same', same_resp.content.decode('utf-8'))

    def test_full_automatic_booking_flow_confirmation_email_slip_and_track(self):
        # Step 1: Submit Hero card -> /booking/select/
        select_resp = self.client.post(
            reverse('core:booking_select'),
            {
                'trip_type': 'airport',
                'trip_mode': 'one_way',
                'airport_direction': 'to_airport',
                'airport_code': 'PAT',
                'pickup': 'Samastipur Station',
                'pickup_address': 'Samastipur, Bihar',
                'pickup_lat': '25.8600',
                'pickup_lng': '85.7800',
                'date': self.tomorrow,
                'time': '10:00',
                'passengers': '6',
            },
        )
        self.assertEqual(select_resp.status_code, 200)
        select_html = select_resp.content.decode('utf-8')
        self.assertIn('Ertiga', select_html)
        self.assertIn('Recommended', select_html)
        # 6 passengers -> Skoda (4 seats) filtered out
        self.assertNotIn('Select Skoda', select_html)

        # Step 2: /booking/details/?vehicle=ertiga-7-seater-mpv (GET then POST)
        details_url = reverse('core:booking_details') + '?vehicle=ertiga-7-seater-mpv'
        self.assertEqual(self.client.get(details_url).status_code, 200)

        post_data = {
            'vehicle_slug': 'ertiga-7-seater-mpv',
            'name': 'Rajeshwar Prasad',
            'phone': '+91 98350 80380',
            'alternate_phone': '9876543210',
            'email': 'rajesh@example.com',
            'exact_address': 'Ward 12, near Hanuman Mandir, Maheshpati',
            'notes': 'Elderly passenger travelling',
            'payment_method': 'pay_to_driver',
            'agreed_terms': 'on',
        }
        confirm_redirect = self.client.post(reverse('core:booking_details'), post_data)
        self.assertEqual(confirm_redirect.status_code, 302)

        booking = Booking.objects.get()
        self.assertTrue(booking.booking_code.startswith('GT-'))
        self.assertEqual(len(booking.booking_code), 14)  # GT-YYMMDD-0001
        self.assertEqual(booking.source, 'website')
        self.assertEqual(booking.status, 'new_request')
        self.assertEqual(float(booking.distance_km), 95.0)
        self.assertEqual(booking.estimated_fare, 95 * 14)  # 1330
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(booking.booking_code, mail.outbox[0].subject)

        # Before Confirmed, /booking/track/ must NOT reveal final_fare even if quoted/final set
        booking.quoted_fare = 1500
        booking.final_fare = 1400
        booking.status = 'fare_quoted'
        booking.save()
        pre_track = self.client.post(
            reverse('core:booking_track'),
            {'booking_code': booking.booking_code, 'phone': '9835080380'},
        )
        self.assertNotIn('1400', pre_track.content.decode('utf-8'))
        self.assertIn('Fare discussed on call', pre_track.content.decode('utf-8'))

        # Duplicate check within 2 minutes if user re-posts on /booking/details/
        session = self.client.session
        session['booking_flow'] = {
            'trip_type': 'airport',
            'trip_mode': 'one_way',
            'airport_direction': 'to_airport',
            'airport_code': 'PAT',
            'pickup': 'Samastipur Station',
            'pickup_lat': 25.86,
            'pickup_lng': 85.78,
            'drop': 'Patna Airport (Jay Prakash Narayan International Airport)',
            'drop_lat': 25.5913,
            'drop_lng': 85.0880,
            'date': self.tomorrow,
            'time': '10:00',
            'passengers': 6,
            'vehicle_slug': 'ertiga-7-seater-mpv',
        }
        session.save()
        dup_resp = self.client.post(reverse('core:booking_details'), post_data)
        self.assertEqual(dup_resp.status_code, 302)
        self.assertEqual(Booking.objects.count(), 1)

        # Step 3: Confirmation & Slip pages
        confirmed_resp = self.client.get(reverse('core:booking_confirmed', args=[booking.booking_code]))
        self.assertEqual(confirmed_resp.status_code, 200)
        confirmed_html = confirmed_resp.content.decode('utf-8')
        self.assertIn('Confirm on WhatsApp', confirmed_html)
        self.assertIn('https://www.google.com/maps/dir/', confirmed_html)
        self.assertEqual(self.client.get(reverse('core:booking_slip', args=[booking.booking_code])).status_code, 200)

        # Step 4: Admin assigns driver -> /booking/track/ shows driver info
        booking.status = 'driver_assigned'
        booking.driver_name = 'Suresh Yadav'
        booking.driver_phone = '9123456789'
        booking.vehicle_number = 'BR-33-AB-1234'
        booking.save()

        track_resp = self.client.post(
            reverse('core:booking_track'),
            {'booking_code': booking.booking_code, 'phone': '9835080380'},
        )
        self.assertEqual(track_resp.status_code, 200)
        track_html = track_resp.content.decode('utf-8')
        self.assertIn('Suresh Yadav', track_html)
        self.assertIn('BR-33-AB-1234', track_html)
        self.assertIn('1400', track_html)  # final_fare shown once Confirmed / Driver Assigned

    def test_distance_api_osrm_lng_lat_fallback_and_rate_limit(self):
        # Cached distance succeeds without external call
        ok = self.client.get(
            reverse('core:api_distance'),
            {
                'origin_lat': '25.8600',
                'origin_lng': '85.7800',
                'dest_lat': '25.5913',
                'dest_lng': '85.0880',
            },
        )
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()['available'])
        self.assertEqual(ok.json()['distance_km'], 95.0)

        # Primary router.project-osrm.org fails -> fallback to routing.openstreetmap.de with {lng},{lat}
        called_urls = []

        class FakeResp:
            def __init__(self, payload):
                self._buf = BytesIO(json.dumps(payload).encode('utf-8'))

            def read(self):
                return self._buf.read()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_urlopen(req, timeout=15):
            called_urls.append((req.full_url, timeout))
            if 'router.project-osrm.org' in req.full_url:
                raise TimeoutError('primary down')
            return FakeResp({'code': 'Ok', 'routes': [{'distance': 104200, 'duration': 9000}]})

        with patch('core.maps.osm.urllib.request.urlopen', side_effect=fake_urlopen):
            fb = self.client.get(
                reverse('core:api_distance'),
                {
                    'origin_lat': '25.8610',
                    'origin_lng': '85.7810',
                    'dest_lat': '25.5913',
                    'dest_lng': '85.0880',
                },
            )
            self.assertEqual(fb.status_code, 200)
            fb_json = fb.json()
            self.assertTrue(fb_json['available'])
            self.assertEqual(fb_json['distance_km'], 104.2)
            self.assertEqual(fb_json['duration_text'], '2 hr 30 min')
            self.assertIn('85.781000,25.861000;85.088000,25.591300', called_urls[0][0])
            self.assertIn('routing.openstreetmap.de', called_urls[1][0])
            self.assertEqual(called_urls[0][1], 5)

        # When OSRM endpoints fail, fallback to road-adjusted Haversine estimate (never blocks user)
        with patch('core.maps.osm.urllib.request.urlopen', side_effect=TimeoutError('timed out')):
            fb_est = self.client.get(
                reverse('core:api_distance'),
                {
                    'origin_lat': '25.8597',
                    'origin_lng': '85.7839',
                    'dest_lat': '25.5913',
                    'dest_lng': '85.0880',
                },
            )
            self.assertEqual(fb_est.status_code, 200)
            est_json = fb_est.json()
            self.assertTrue(est_json['available'])
            self.assertTrue(est_json.get('approx'))
            self.assertAlmostEqual(est_json['distance_km'], 100.1, delta=1.5)

        # Identical coordinates return unavailable with "Fare discussed on call"
        same = self.client.get(
            reverse('core:api_distance'),
            {
                'origin_lat': '25.8600',
                'origin_lng': '85.7800',
                'dest_lat': '25.8600',
                'dest_lng': '85.7800',
            },
        )
        self.assertEqual(same.status_code, 200)
        self.assertFalse(same.json()['available'])
        self.assertEqual(same.json()['message'], 'Fare discussed on call')

        # Rate limiting check (limit=30 on api_distance)
        cache.set('rl:distance:127.0.0.1', 30, timeout=60)
        limited = self.client.get(reverse('core:api_distance'))
        self.assertEqual(limited.status_code, 429)

    def test_staff_admin_dashboard_and_overdue_highlight(self):
        # Anonymous user redirected to admin login
        anon_resp = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(anon_resp.status_code, 302)

        User = get_user_model()
        staff_user = User.objects.create_user(
            username='staffadmin',
            password='password123',
            is_staff=True,
        )
        self.client.force_login(staff_user)

        ertiga = Vehicle.objects.get(slug='ertiga-7-seater-mpv')
        overdue_booking = Booking.objects.create(
            trip_type='outstation',
            trip_mode='one_way',
            pickup='Samastipur',
            drop='Patna',
            date=date.today(),
            time=time(12, 0),
            name='Overdue Caller',
            phone='9835080380',
            vehicle=ertiga,
            status='new_request',
        )
        Booking.objects.filter(pk=overdue_booking.pk).update(
            created_at=timezone.now() - timedelta(minutes=25)
        )
        overdue_booking.refresh_from_db()
        self.assertTrue(overdue_booking.is_overdue_new_request())

        Booking.objects.create(
            trip_type='outstation',
            trip_mode='one_way',
            pickup='Samastipur',
            drop='Darbhanga',
            date=date.today(),
            time=time(14, 0),
            name='Completed Rider',
            phone='9876543210',
            vehicle=ertiga,
            status='completed',
            final_fare=1200,
        )

        dash_resp = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        dash_html = dash_resp.content.decode('utf-8')
        self.assertIn('Overdue Caller', dash_html)
        self.assertIn('15m+', dash_html)
        self.assertIn('1200', dash_html)

    def test_autocomplete_dedup_defaults_cache_and_reverse_fallback(self):
        # Empty query returns curated popular places for pickup/drop
        empty_p = self.client.get(reverse('core:api_places_autocomplete'), {'q': '', 'side': 'pickup'})
        self.assertEqual(empty_p.status_code, 200)
        self.assertGreaterEqual(len(empty_p.json()['results']), 3)

        # 2-char / prefix query works, deduplicates macrons/duplicates, and caches 24h
        photon_payload = {
            'features': [
                {'properties': {'name': 'Samastipur', 'state': 'Bihar', 'countrycode': 'IN'}, 'geometry': {'coordinates': [85.78, 25.86]}},
                {'properties': {'name': 'Samastīpur', 'state': 'Bihar', 'countrycode': 'IN'}, 'geometry': {'coordinates': [85.79, 25.85]}},
                {'properties': {'name': 'Samastipur Junction', 'street': 'Samastipur-Rosera Road', 'county': 'Ujiarpur', 'state': 'Bihar', 'countrycode': 'IN'}, 'geometry': {'coordinates': [85.786, 25.859]}},
            ]
        }

        class FakeResp:
            def __init__(self, payload):
                self._buf = BytesIO(json.dumps(payload).encode('utf-8'))

            def read(self):
                return self._buf.read()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch('core.maps.osm.urllib.request.urlopen', return_value=FakeResp(photon_payload)) as m_open:
            r1 = self.client.get(reverse('core:api_places_autocomplete'), {'q': 'Samast'})
            self.assertEqual(r1.status_code, 200)
            names = [item['name'] for item in r1.json()['results']]
            self.assertEqual(names.count('Samastipur'), 1)
            self.assertEqual(m_open.call_count, 1)

            # Second identical call hits 24h cache
            r2 = self.client.get(reverse('core:api_places_autocomplete'), {'q': 'samast'})
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(m_open.call_count, 1)

        # Reverse geocode timeout falls back cleanly to nearest Bihar town instead of 503
        with patch('core.maps.osm.urllib.request.urlopen', side_effect=TimeoutError('offline')):
            rev = self.client.get(reverse('core:api_places_reverse'), {'lat': '25.86', 'lng': '85.78'})
            self.assertEqual(rev.status_code, 200)
            self.assertIn('Samastipur', rev.json()['result']['name'])

    def test_google_maps_provider_places_and_distance(self):
        gp = GoogleMapsProvider(api_key='test-key')
        called_urls = []

        class FakeResp:
            def __init__(self, payload):
                self._buf = BytesIO(json.dumps(payload).encode('utf-8'))

            def read(self):
                return self._buf.read()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def fake_google(url, timeout=8):
            called_urls.append(url)
            if 'place/autocomplete' in url:
                return FakeResp({
                    'status': 'OK',
                    'predictions': [{
                        'place_id': 'pid1',
                        'description': 'Samastipur, Bihar, India',
                        'structured_formatting': {'main_text': 'Samastipur', 'secondary_text': 'Bihar, India'},
                    }]
                })
            if 'place/details' in url:
                return FakeResp({
                    'status': 'OK',
                    'result': {
                        'name': 'Samastipur',
                        'formatted_address': 'Samastipur, Bihar, India',
                        'geometry': {'location': {'lat': 25.8597, 'lng': 85.7839}},
                    },
                })
            return FakeResp({
                'status': 'OK',
                'rows': [{'elements': [{'status': 'OK', 'distance': {'value': 104200}, 'duration': {'value': 9000}}]}],
            })

        with patch('core.maps.providers.urllib.request.urlopen', side_effect=fake_google):
            ac = gp.autocomplete('Samast', session_token='tok-123')
            self.assertEqual(len(ac), 1)
            self.assertEqual(ac[0]['name'], 'Samastipur')
            self.assertEqual(ac[0]['place_id'], 'pid1')
            self.assertIsNone(ac[0]['lat'])
            self.assertIn('sessiontoken=tok-123', called_urls[0])
            # Autocomplete must NOT call place/details eagerly
            self.assertEqual(len(called_urls), 1)

            detail = gp.place_details('pid1', session_token='tok-123')
            self.assertEqual(detail['lat'], 25.8597)
            self.assertEqual(detail['lng'], 85.7839)
            self.assertIn('place/details', called_urls[1])
            self.assertIn('sessiontoken=tok-123', called_urls[1])

            dist = gp.distance(25.8597, 85.7839, 25.5913, 85.0880)
            self.assertEqual(dist['distance_km'], 104.2)
            self.assertEqual(dist['duration_text'], '2 hr 30 min')
            self.assertFalse(dist['cached'])

            # Second identical call hits DistanceCache with zero extra Google HTTP requests
            calls_before = len(called_urls)
            dist_cached = gp.distance(25.8597, 85.7839, 25.5913, 85.0880)
            self.assertTrue(dist_cached['cached'])
            self.assertEqual(dist_cached['distance_km'], 104.2)
            self.assertEqual(len(called_urls), calls_before)

        # HTTP endpoint /api/places/details/ resolves Google place_id once on selection
        with self.settings(MAPS_PROVIDER='google', MAPS_API_KEY='test-key'):
            with patch('core.maps.providers.urllib.request.urlopen', side_effect=fake_google):
                det_resp = self.client.get(
                    reverse('core:api_places_details'),
                    {'place_id': 'pid1', 'sessiontoken': 'tok-xyz'},
                )
                self.assertEqual(det_resp.status_code, 200)
                self.assertEqual(det_resp.json()['result']['lat'], 25.8597)


class GharTakLegacyAndAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')
        _enable_sample_rates()

    def setUp(self):
        cache.clear()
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
        self.assertIn('Ertiga', html)
        self.assertNotIn('Ertiga / 7-Seater MPV', html)
        self.assertIn('Skoda', html)
        self.assertNotIn('Skoda Sedan', html)
        self.assertIn('Swift Dzire', html)
        self.assertIn('Hatchback', html)
        self.assertIn('images/vehicles/ertiga.png', html)
        self.assertIn('images/vehicles/skoda.png', html)
        self.assertIn('images/vehicles/swift_dzire.png', html)
        self.assertIn('images/vehicles/wagonr.png', html)
        self.assertFalse(Vehicle.objects.get(slug='swift-dzire').is_available)
        self.assertFalse(Vehicle.objects.get(slug='hatchback').is_available)
        self.assertLess(
            Vehicle.objects.get(slug='swift-dzire').display_order,
            Vehicle.objects.get(slug='hatchback').display_order,
        )
        self.assertIn('Patna Airport', html)
        self.assertIn('Rajeshwar Prasad', html)
        self.assertNotIn('Hidden Reviewer', html)

    def test_launch_greeting_fixed_window_and_preview_param(self):
        # Outside launch day (31 Dec 2026) -> hidden on normal visit
        with patch('core.views.timezone.now', return_value=datetime.fromisoformat('2026-12-31T20:00:00+05:30')):
            normal_before = self.client.get(reverse('core:home')).content.decode('utf-8')
            self.assertNotIn('id="ghartak-launch-overlay"', normal_before)

            # Preview/stage mode (?launch=1) plays on demand
            preview_resp = self.client.get(reverse('core:home'), {'launch': '1'}).content.decode('utf-8')
            self.assertIn('id="ghartak-launch-overlay"', preview_resp)
            self.assertIn('Shubh Aarambh!', preview_resp)

        # Inside launch day (01 Jan 2027) -> shows automatically
        with patch('core.views.timezone.now', return_value=datetime.fromisoformat('2027-01-01T10:30:00+05:30')):
            launch_day = self.client.get(reverse('core:home')).content.decode('utf-8')
            self.assertIn('id="ghartak-launch-overlay"', launch_day)

        # After launch day (02 Jan 2027) -> stops automatically
        with patch('core.views.timezone.now', return_value=datetime.fromisoformat('2027-01-02T00:05:00+05:30')):
            after_launch = self.client.get(reverse('core:home')).content.decode('utf-8')
            self.assertNotIn('id="ghartak-launch-overlay"', after_launch)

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

    def test_admin_branding_and_all_models_registered(self):
        self.assertEqual(admin.site.site_header, 'GharTak Admin')
        for model in (
            Vehicle, FareSettings, LocalPackage, AirportFare,
            Route, DistanceCache, Booking, Testimonial, Enquiry, ChatFAQ, ChatLog,
        ):
            self.assertIn(model, admin.site._registry)
        self.assertIn('source', admin.site._registry[Booking].list_filter)
        self.assertIn('trip_type', admin.site._registry[Booking].list_filter)
        self.assertIn('status', admin.site._registry[Booking].list_filter)


class GharTakSaathiChatbotTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')
        _enable_sample_rates()

    def setUp(self):
        cache.clear()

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
        self.assertEqual(ChatLog.objects.count(), 0)

    def test_fare_estimate_known_and_unknown_routes(self):
        self._chat('Get Fare Estimate')
        self._chat('Samastipur')
        self._chat('Patna Airport')
        self._chat('Round Trip')
        res = self._chat('Ertiga').json()
        self.assertIn('2660', res['reply'])
        self.assertEqual(res['intent'], 'fare_estimate_result')

        self._chat('Get Fare Estimate')
        self._chat('Samastipur')
        self._chat('Mumbai')
        self._chat('One Way')
        unknown = self._chat('Sedan').json()
        self.assertIn('Is route ka fare hum call pe batayenge', unknown['reply'])
        self.assertEqual(unknown['intent'], 'fare_estimate_unknown')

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
        self.assertEqual(booking.status, 'new_request')
        self.assertEqual(booking.estimated_fare, 95 * 11)
        self.assertIn(booking.booking_code, confirmed['reply'])

    def test_faq_matching_language_toggle_and_info_intents(self):
        self.assertEqual(ChatFAQ.objects.count(), 15)
        self.assertFalse(settings.CHATBOT_AI_ENABLED)

        faq_hi = self._chat('upi ya cash payment kaise kare?').json()
        self.assertTrue(faq_hi['intent'].startswith('faq:'))
        self.assertIn('UPI', faq_hi['reply'])

        self._chat('__lang_english__')
        faq_en = self._chat('cancelation policy').json()
        self.assertEqual(faq_en['lang'], 'english')
        self.assertIn('Free cancellation', faq_en['reply'])

    def test_fallback_leave_message_and_start_over(self):
        fb = self._chat('xyzzy random unknown query').json()
        self.assertEqual(fb['intent'], 'fallback')
        self.assertIn('Maaf kijiye, main samajh nahi paya', fb['reply'])

        self._chat('Leave a message')
        self._chat('Manoj Thakur')
        self._chat('9876543210')
        saved = self._chat('Need cab for Darbhanga hospital tomorrow morning').json()
        self.assertEqual(saved['intent'], 'enquiry_saved')
        self.assertTrue(Enquiry.objects.filter(name='Manoj Thakur', source='chatbot').exists())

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
