from django.core.management.base import BaseCommand

from core.models import (
    AirportFare,
    ChatFAQ,
    Enquiry,
    FareSettings,
    LocalPackage,
    Route,
    Testimonial,
    Vehicle,
)


class Command(BaseCommand):
    help = 'Seed initial GharTak fleet, popular routes, approved testimonials, and sample enquiry.'

    def handle(self, *args, **options):
        vehicles = [
            {
                'slug': 'ertiga-7-seater-mpv',
                'name': 'Ertiga',
                'subtitle': 'Maruti Ertiga, XL6 or Carens · 7-Seater MPV',
                'category': 'mpv',
                'seats': 7,
                'bags': 4,
                'ac': True,
                'fuel': 'CNG',
                'rate_per_km': 0,
                'is_available': True,
                'is_featured': True,
                'display_order': 1,
            },
            {
                'slug': 'sedan',
                'name': 'Skoda',
                'subtitle': 'Skoda Kylaq / Slavia AC',
                'category': 'sedan',
                'seats': 4,
                'bags': 3,
                'ac': True,
                'fuel': 'Petrol',
                'rate_per_km': 0,
                'is_available': True,
                'is_featured': False,
                'display_order': 2,
            },
            {
                'slug': 'swift-dzire',
                'name': 'Swift Dzire',
                'subtitle': 'Maruti Swift Dzire AC Sedan',
                'category': 'sedan',
                'seats': 4,
                'bags': 3,
                'ac': True,
                'fuel': 'CNG',
                'rate_per_km': 0,
                'is_available': False,
                'is_featured': False,
                'display_order': 3,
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
                'rate_per_km': 0,
                'is_available': False,
                'is_featured': False,
                'display_order': 4,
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
                'rate_per_km': 0,
                'is_available': False,
                'is_featured': False,
                'display_order': 5,
            },
        ]
        for data in vehicles:
            Vehicle.objects.update_or_create(slug=data['slug'], defaults=data)

        FareSettings.objects.get_or_create(
            pk=1,
            defaults={
                'min_km_one_way': 0,
                'min_km_per_day_round_trip': 0,
                'driver_allowance_per_day': 0,
                'night_charge': 0,
                'special_assist_fee': 0,
            },
        )

        package_defs = [
            ('4hr-40km', '4 hr / 40 km', 4, 40),
            ('8hr-80km', '8 hr / 80 km', 8, 80),
            ('12hr-120km', '12 hr / 120 km', 12, 120),
        ]
        airport_defs = [
            ('Patna Airport', 'PAT', 25.5913, 85.0880),
            ('Darbhanga Airport', 'DBR', 26.1924, 85.9182),
        ]
        for v in Vehicle.objects.all():
            for code, name, hours, max_km in package_defs:
                LocalPackage.objects.update_or_create(
                    code=code,
                    vehicle=v,
                    defaults={
                        'name': name,
                        'hours': hours,
                        'max_km': max_km,
                        'price': 0,
                        'extra_km_rate': 0,
                        'extra_hour_rate': 0,
                        'is_active': True,
                    },
                )
            for ap_name, ap_code, ap_lat, ap_lng in airport_defs:
                AirportFare.objects.update_or_create(
                    airport_code=ap_code,
                    vehicle=v,
                    defaults={
                        'airport_name': ap_name,
                        'airport_lat': ap_lat,
                        'airport_lng': ap_lng,
                        'fixed_price': 0,
                        'is_active': True,
                    },
                )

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

        faqs = [
            {
                'question': 'Payment kaise kar sakte hain? (Payment Methods)',
                'keywords': 'payment, pay, upi, gpay, phonepe, paytm, cash, online, card, paisa kaise de',
                'answer_hinglish': 'Aap trip ke baad Cash, UPI (PhonePe, Google Pay, Paytm) ya bank transfer se payment kar sakte hain. Koi online advance mandatory nahi hai!',
                'answer_english': 'You can pay via Cash, UPI (PhonePe, Google Pay, Paytm), or bank transfer upon trip completion. No mandatory online advance is required.',
                'display_order': 1,
            },
            {
                'question': 'Booking cancel ya reschedule karne ka rule kya hai? (Cancellation Policy)',
                'keywords': 'cancel, cancellation, reschedule, refund, change time, postpone, booking cancel',
                'answer_hinglish': 'Pickup se 3 ghante pehle tak cancellation ya time change bilkul FREE hai. Urgent badlav ke liye +91 98350 80380 par call karein.',
                'answer_english': 'Free cancellation or rescheduling is available up to 3 hours before pickup. For urgent changes, call +91 98350 80380 anytime.',
                'display_order': 2,
            },
            {
                'question': 'Kya raat mein extra night charge lagta hai? (Night Charges)',
                'keywords': 'night, raat, night charge, late night, 3 am, 2 am, midnight, subah jaldi',
                'answer_hinglish': 'Pre-booked airport ya outstation rides par koi hidden night charge nahi hai. Hum 24×7 service dete hain — 3 AM pickup ho ya late night return.',
                'answer_english': 'There are no hidden night charges on pre-booked airport or outstation trips. Our service operates 24×7 including early morning and late-night pickups.',
                'display_order': 3,
            },
            {
                'question': 'Kya toll, state tax aur parking fare mein shamil hai? (Toll & Parking)',
                'keywords': 'toll, parking, state tax, fastag, highway tax, airport parking, extra charge',
                'answer_hinglish': 'Per-km fare mein AC aur fuel shamil hai. Toll, state tax aur airport/hospital parking actual receipt ke hisaab se alag hota hai — koi hidden fee nahi.',
                'answer_english': 'AC and fuel are included in the per-km fare. Toll plaza charges, state tax, and parking fees are billed transparently as actuals with receipts.',
                'display_order': 4,
            },
            {
                'question': 'Driver allowance (batta) kab lagta hai? (Driver Allowance)',
                'keywords': 'driver allowance, batta, khana, stay, overnight, night halt, driver charge',
                'answer_hinglish': 'Same-day one-way ya round trip par extra driver batta nahi lagta. Multi-day outstation night stay trips par standard ₹300/night driver allowance lagta hai, jo pehle hi bataya jata hai.',
                'answer_english': 'No extra driver allowance applies on same-day trips. For multi-day overnight outstation tours, a standard ₹300/night allowance is disclosed upfront.',
                'display_order': 5,
            },
            {
                'question': 'Kitne din pehle advance booking kar sakte hain? (Advance Booking)',
                'keywords': 'advance, pehle book, prebook, advance booking, wedding booking, next week',
                'answer_hinglish': 'Aap 1 ghante se lekar 30 din pehle tak advance cab book kar sakte hain. Shaadi, flight ya hospital appointment ke liye pehle book karna best rehta hai.',
                'answer_english': 'You can book from 1 hour up to 30 days in advance. Advance booking is recommended for flights, weddings, and scheduled hospital appointments.',
                'display_order': 6,
            },
            {
                'question': 'Cab mein kitna luggage / bag aa sakta hai? (Luggage Capacity)',
                'keywords': 'luggage, bag, bags, saman, suitcase, trolley, carrier, boot space',
                'answer_hinglish': 'Hatchback mein 2 bade bags, Sedan mein 3 bags, aur Ertiga 7-Seater MPV mein 4 bags aaram se aa jate hain. Zyada saman ho toh Ertiga suggest karte hain.',
                'answer_english': 'Hatchbacks fit 2 large bags, Sedans fit 3 bags, and the Ertiga 7-Seater MPV fits 4 bags comfortably. We recommend Ertiga for heavy family luggage.',
                'display_order': 7,
            },
            {
                'question': 'Kya pet (dog/cat) ke saath travel kar sakte hain? (Pet Policy)',
                'keywords': 'pet, dog, cat, puppy, animal, kutta, billi, pet friendly',
                'answer_hinglish': 'Haan, chhote pets clean carrier/basket mein allowed hain. Booking ke waqt notes mein bata dein taaki pet-friendly cab assign ho sake.',
                'answer_english': 'Yes, small pets in a clean travel carrier are welcome. Please mention it while booking so we can assign a pet-friendly vehicle.',
                'display_order': 8,
            },
            {
                'question': 'Senior citizens aur akele elders ke liye kya madad milti hai? (Senior Help)',
                'keywords': 'senior, elder, budhe, baba, dadi, papa, mummy, wheelchair, elderly, akela',
                'answer_hinglish': 'Hamari Special Assistance service mein verified driver doorstep se gaadi mein baithane, luggage uthane aur manzil ke gate tak pahunchane mein poori madad karte hain, aur family ko WhatsApp updates dete hain.',
                'answer_english': 'With Special Assistance, our trained driver helps senior citizens from doorstep to seat, handles luggage, escorts them to the destination gate, and sends WhatsApp updates to family.',
                'display_order': 9,
            },
            {
                'question': 'Hospital visit mein driver kitni der wait karte hain? (Hospital Wait Time)',
                'keywords': 'hospital, aiims, pmch, dmch, checkup, opd, doctor, wait, waiting time',
                'answer_hinglish': 'Patna AIIMS, PMCH ya Darbhanga DMCH ke OPD checkup ke dauran driver hospital parking mein wait karte hain aur checkup ke baad aapko safely ghar wapas le aate hain.',
                'answer_english': 'For Patna AIIMS, PMCH, or Darbhanga DMCH visits, our driver waits at the hospital during your OPD checkup and brings you safely back home.',
                'display_order': 10,
            },
            {
                'question': 'Cab CNG hai ya Diesel? AC chalta hai kya? (CNG vs Diesel & AC)',
                'keywords': 'cng, diesel, petrol, ac, air conditioning, fuel, gaadi kaisi hai',
                'answer_hinglish': 'Hamari Ertiga, Sedan aur Hatchback clean CNG+Petrol AC cabs hain, aur Tempo Traveller Diesel AC hai. Sabhi rides mein AC standard included hai.',
                'answer_english': 'Our Ertiga, Sedan, and Hatchback cabs run on clean CNG/Petrol with AC included, while the Tempo Traveller is Diesel AC.',
                'display_order': 11,
            },
            {
                'question': 'Local rental packages kitne ghante ke hote hain? (Local Packages)',
                'keywords': 'local, rental, ghanta, hour, 4 hour, 8 hour, shopping, package, city ride',
                'answer_hinglish': 'Samastipur local travel ke liye 4 ghante / 40 km aur 8 ghante / 80 km ke flexible packages available hain — shopping, bank ya family visits ke liye best.',
                'answer_english': 'We offer flexible 4-hour/40 km and 8-hour/80 km local rental packages in Samastipur for shopping, errands, weddings, and city visits.',
                'display_order': 12,
            },
            {
                'question': 'Flight late ho jaye toh airport pickup ka kya hoga? (Airport Flight Delay)',
                'keywords': 'flight, delay, airport, patna airport, darbhanga airport, pat, dbr, landing',
                'answer_hinglish': 'Hum aapki flight status track karte hain. Flight thodi late ho tab bhi driver airport arrival gate par aapka wait karenge.',
                'answer_english': 'We track your flight status for Patna (PAT) and Darbhanga (DBR) pickups so our driver adjusts arrival timing if your flight is delayed.',
                'display_order': 13,
            },
            {
                'question': 'One-way aur Round-trip fare mein kya farq hai? (One Way vs Round Trip)',
                'keywords': 'one way, round trip, aana jana, return, double, calculation, fare formula',
                'answer_hinglish': 'One-way mein sirf ek taraf ka distance × rate lagta hai. Round-trip (aana + jana) mein total distance double calculate hota hai.',
                'answer_english': 'One-way fares are calculated as single distance × rate/km. Round-trip fares cover both ways (2 × distance × rate/km).',
                'display_order': 14,
            },
            {
                'question': 'Kya drivers verified aur local hote hain? (Safety & Driver Verification)',
                'keywords': 'safe, safety, verified, driver, license, police verification, trust, family safe',
                'answer_hinglish': 'Bilkul! GharTak ke sabhi drivers Samastipur ke local, ID-verified aur experienced family drivers hain. Booking ke baad driver ka naam aur number aapko share kiya jata hai.',
                'answer_english': 'Yes! All GharTak drivers are local Samastipur professionals with verified IDs and licenses. Driver details are shared with you prior to pickup.',
                'display_order': 15,
            },
        ]
        for faq in faqs:
            ChatFAQ.objects.update_or_create(
                question=faq['question'],
                defaults=faq,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Seeded {Vehicle.objects.count()} vehicles, '
                f'{LocalPackage.objects.count()} local packages, '
                f'{AirportFare.objects.count()} airport fares, '
                f'{Route.objects.count()} routes, '
                f'{Testimonial.objects.count()} testimonials, '
                f'{Enquiry.objects.count()} enquiry, and '
                f'{ChatFAQ.objects.count()} chat FAQs.'
            )
        )
