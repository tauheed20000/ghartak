from django.core.management.base import BaseCommand

from core.models import Enquiry, Route, Testimonial, Vehicle


class Command(BaseCommand):
    help = 'Seed initial GharTak fleet, popular routes, approved testimonials, and sample enquiry.'

    def handle(self, *args, **options):
        vehicles = [
            {
                'slug': 'ertiga-7-seater-mpv',
                'name': 'Ertiga / 7-Seater MPV',
                'subtitle': 'Maruti Ertiga, XL6 or Carens',
                'category': 'mpv',
                'seats': 7,
                'bags': 4,
                'ac': True,
                'fuel': 'CNG',
                'rate_per_km': 14,
                'is_available': True,
                'is_featured': True,
                'display_order': 1,
            },
            {
                'slug': 'sedan',
                'name': 'Sedan',
                'subtitle': 'Swift Dzire, Aura or Amaze',
                'category': 'sedan',
                'seats': 4,
                'bags': 3,
                'ac': True,
                'fuel': 'CNG',
                'rate_per_km': 11,
                'is_available': True,
                'is_featured': False,
                'display_order': 2,
            },
            {
                'slug': 'hatchback',
                'name': 'Hatchback',
                'subtitle': 'WagonR, Swift or Celerio',
                'category': 'hatchback',
                'seats': 4,
                'bags': 2,
                'ac': True,
                'fuel': 'CNG',
                'rate_per_km': 10,
                'is_available': True,
                'is_featured': False,
                'display_order': 3,
            },
            {
                'slug': 'tempo-traveller',
                'name': 'Tempo Traveller',
                'subtitle': '14-Seater Family & Group AC',
                'category': 'tempo',
                'seats': 14,
                'bags': 10,
                'ac': True,
                'fuel': 'Diesel',
                'rate_per_km': 24,
                'is_available': False,
                'is_featured': False,
                'display_order': 4,
            },
        ]
        for data in vehicles:
            Vehicle.objects.update_or_create(slug=data['slug'], defaults=data)

        routes = [
            {
                'from_city': 'Samastipur',
                'to_city': 'Patna',
                'distance_km': 90,
                'duration_text': '~2.5 hrs',
                'tags': 'Sedan, 7-Seater MPV',
                'display_order': 1,
            },
            {
                'from_city': 'Samastipur',
                'to_city': 'Darbhanga',
                'distance_km': 45,
                'duration_text': '~1.2 hrs',
                'tags': 'One-Way, Round Trip',
                'display_order': 2,
            },
            {
                'from_city': 'Samastipur',
                'to_city': 'Muzaffarpur',
                'distance_km': 55,
                'duration_text': '~1.5 hrs',
                'tags': 'One-Way, Round Trip',
                'display_order': 3,
            },
            {
                'from_city': 'Samastipur',
                'to_city': 'Begusarai',
                'distance_km': 48,
                'duration_text': '~1.3 hrs',
                'tags': 'One-Way, Round Trip',
                'display_order': 4,
            },
            {
                'from_city': 'Samastipur',
                'to_city': 'Patna Airport',
                'distance_km': 95,
                'duration_text': '~2.5 hrs',
                'tags': '24×7 Pickup, Flight Tracked',
                'display_order': 5,
            },
            {
                'from_city': 'Samastipur',
                'to_city': 'Darbhanga Airport',
                'distance_km': 50,
                'duration_text': '~1.5 hrs',
                'tags': 'On-Time Drop, DBR',
                'display_order': 6,
            },
            {
                'from_city': 'Samastipur',
                'to_city': 'Deoghar',
                'distance_km': 215,
                'duration_text': '~5.5 hrs',
                'tags': 'Pilgrimage, Family MPV',
                'display_order': 7,
            },
            {
                'from_city': 'Samastipur',
                'to_city': 'Hajipur',
                'distance_km': 75,
                'duration_text': '~2 hrs',
                'tags': 'One-Way, Sedan',
                'display_order': 8,
            },
        ]
        for data in routes:
            Route.objects.update_or_create(
                from_city=data['from_city'],
                to_city=data['to_city'],
                defaults=data,
            )

        testimonials = [
            {
                'name': 'Rajeshwar Prasad',
                'city': 'Maheshpati, Samastipur',
                'service': 'Special Assist — Patna AIIMS',
                'text': (
                    'Booked an Ertiga for my father’s checkup at Patna AIIMS. '
                    'The driver arrived 10 minutes early, helped him walk inside, '
                    'and waited patiently until all reports were done.'
                ),
                'rating': 5,
                'avatar_color': '#0F2A4A',
                'is_approved': True,
                'display_order': 1,
            },
            {
                'name': 'Sunita Devi',
                'city': 'Kashipur, Samastipur',
                'service': 'Airport Transfer — PAT',
                'text': (
                    'Had a 5 AM flight from Patna Airport and was worried about '
                    'finding a safe cab at night. GharTak sent a clean Sedan right '
                    'to our gate with zero hidden charges.'
                ),
                'rating': 5,
                'avatar_color': '#6CC024',
                'is_approved': True,
                'display_order': 2,
            },
            {
                'name': 'Amit Kumar Jha',
                'city': 'Tajpur Road, Samastipur',
                'service': 'Family & Pilgrimage — Deoghar',
                'text': (
                    'Travelled with my entire family to Baba Baidyanath Dham. '
                    'Very courteous driver, smooth AC ride, and transparent billing '
                    'shared upfront on WhatsApp. Truly apno ke sath!'
                ),
                'rating': 5,
                'avatar_color': '#F5A623',
                'is_approved': True,
                'display_order': 3,
            },
        ]
        for data in testimonials:
            Testimonial.objects.update_or_create(
                name=data['name'],
                city=data['city'],
                defaults=data,
            )

        Enquiry.objects.get_or_create(
            name='Vikash Sharma',
            phone='9876543210',
            defaults={
                'message': 'Need 2 Ertiga cabs for a family wedding in Rosera next month.',
                'is_resolved': False,
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded {Vehicle.objects.count()} vehicles, '
                f'{Route.objects.count()} routes, '
                f'{Testimonial.objects.count()} testimonials, and '
                f'{Enquiry.objects.count()} enquiry.'
            )
        )
