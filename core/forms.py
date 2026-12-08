from datetime import date, datetime, timedelta

from django import forms
from django.utils import timezone

from .models import Booking, Enquiry
from .validators import normalize_indian_phone, validate_indian_phone

AIRPORT_CHOICES = [
    ('PAT', 'Patna Airport (PAT)'),
    ('DBR', 'Darbhanga Airport (DBR)'),
]

AIRPORT_COORDS = {
    'PAT': {'name': 'Patna Airport (Jay Prakash Narayan International Airport)', 'address': 'Patna, Bihar', 'lat': 25.5913, 'lng': 85.0880},
    'DBR': {'name': 'Darbhanga Airport (DBR)', 'address': 'Darbhanga, Bihar', 'lat': 26.1924, 'lng': 85.9182},
}

LOCAL_PACKAGE_CHOICES = [
    ('4hr-40km', '4 hr / 40 km'),
    ('8hr-80km', '8 hr / 80 km'),
    ('12hr-120km', '12 hr / 120 km'),
]

SPECIAL_ASSIST_CHOICES = [
    ('Wheelchair user', 'Wheelchair user'),
    ('Elderly passenger', 'Elderly passenger'),
    ('Hospital visit (wait & return)', 'Hospital visit (wait & return)'),
    ('Extra luggage / medical equipment', 'Extra luggage / medical equipment'),
]


class CabSearchForm(forms.Form):
    """Lightweight validator for direct /search/ route queries."""

    trip_type = forms.ChoiceField(choices=Booking.TRIP_TYPE_CHOICES, initial='outstation')
    trip_mode = forms.ChoiceField(choices=Booking.TRIP_MODE_CHOICES, initial='one_way')
    pickup = forms.CharField(max_length=200, error_messages={'required': 'Please enter a pickup location.'})
    drop = forms.CharField(max_length=200, error_messages={'required': 'Please enter a drop destination.'})
    date = forms.DateField(error_messages={'required': 'Please choose a pickup date.'})
    time = forms.TimeField(error_messages={'required': 'Please choose a pickup time.'})

    def clean_date(self):
        selected_date = self.cleaned_data['date']
        if selected_date < date.today():
            raise forms.ValidationError('Pickup date cannot be in the past.')
        return selected_date


class BookingSearchFlowForm(forms.Form):
    """Validates the hero booking card before proceeding to /booking/select/."""

    trip_type = forms.ChoiceField(choices=Booking.TRIP_TYPE_CHOICES, initial='outstation')
    trip_mode = forms.ChoiceField(choices=Booking.TRIP_MODE_CHOICES, required=False, initial='one_way')
    airport_direction = forms.ChoiceField(
        choices=[('to_airport', 'To Airport'), ('from_airport', 'From Airport')],
        required=False,
        initial='to_airport',
    )
    airport_code = forms.ChoiceField(choices=AIRPORT_CHOICES, required=False, initial='PAT')
    local_package = forms.ChoiceField(choices=LOCAL_PACKAGE_CHOICES, required=False, initial='4hr-40km')

    pickup = forms.CharField(max_length=255, required=False)
    pickup_address = forms.CharField(max_length=300, required=False)
    pickup_lat = forms.FloatField(required=False)
    pickup_lng = forms.FloatField(required=False)

    drop = forms.CharField(max_length=255, required=False)
    drop_address = forms.CharField(max_length=300, required=False)
    drop_lat = forms.FloatField(required=False)
    drop_lng = forms.FloatField(required=False)

    date = forms.DateField(error_messages={'required': 'Please select a pickup date.'})
    return_date = forms.DateField(required=False)
    time = forms.TimeField(error_messages={'required': 'Please select a pickup time.'})
    passengers = forms.IntegerField(min_value=1, max_value=14, initial=4)
    special_assist_options = forms.MultipleChoiceField(
        choices=SPECIAL_ASSIST_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    notes = forms.CharField(required=False, max_length=500)

    def clean(self):
        cleaned = super().clean()
        trip_type = cleaned.get('trip_type') or 'outstation'
        trip_mode = cleaned.get('trip_mode') or 'one_way'
        cleaned['trip_mode'] = trip_mode

        # Validate date & same-day 2-hour buffer
        pickup_date = cleaned.get('date')
        pickup_time = cleaned.get('time')
        now = timezone.localtime()
        if pickup_date:
            if pickup_date < now.date():
                self.add_error('date', 'Pickup date cannot be in the past.')
            elif pickup_date == now.date() and pickup_time:
                pickup_dt = timezone.make_aware(
                    datetime.combine(pickup_date, pickup_time),
                    now.tzinfo,
                )
                if pickup_dt < now + timedelta(hours=1, minutes=55):
                    self.add_error(
                        'time',
                        'For same-day bookings, please select a time at least 2 hours from now (or call +91 98350 80380).',
                    )

        # Round trip return_date check
        if trip_type != 'local' and trip_mode == 'round_trip':
            return_date = cleaned.get('return_date')
            if not return_date:
                self.add_error('return_date', 'Please select a return date for Round Trip.')
            elif pickup_date and return_date < pickup_date:
                self.add_error('return_date', 'Return date cannot be earlier than pickup date.')
        else:
            cleaned['return_date'] = None

        # Airport autofill based on direction
        if trip_type == 'airport':
            direction = cleaned.get('airport_direction') or 'to_airport'
            ap_code = cleaned.get('airport_code') or 'PAT'
            ap_info = AIRPORT_COORDS.get(ap_code, AIRPORT_COORDS['PAT'])
            if direction == 'from_airport':
                cleaned['pickup'] = ap_info['name']
                cleaned['pickup_address'] = ap_info['address']
                cleaned['pickup_lat'] = ap_info['lat']
                cleaned['pickup_lng'] = ap_info['lng']
            else:
                cleaned['drop'] = ap_info['name']
                cleaned['drop_address'] = ap_info['address']
                cleaned['drop_lat'] = ap_info['lat']
                cleaned['drop_lng'] = ap_info['lng']

        # Validate Pickup selected from suggestions/map
        pickup = (cleaned.get('pickup') or '').strip()
        p_lat = cleaned.get('pickup_lat')
        p_lng = cleaned.get('pickup_lng')
        if not pickup or p_lat is None or p_lng is None:
            self.add_error('pickup', 'Please select a valid pickup location from suggestions, GPS, or "Pick on map".')

        # Validate Drop for non-local trips
        if trip_type == 'local':
            cleaned['drop'] = ''
            cleaned['drop_address'] = ''
            cleaned['drop_lat'] = None
            cleaned['drop_lng'] = None
            cleaned['trip_mode'] = 'one_way'
            if not cleaned.get('local_package'):
                self.add_error('local_package', 'Please select a local rental package.')
        else:
            drop = (cleaned.get('drop') or '').strip()
            d_lat = cleaned.get('drop_lat')
            d_lng = cleaned.get('drop_lng')
            if not drop or d_lat is None or d_lng is None:
                self.add_error('drop', 'Please select a valid drop location from suggestions or "Pick on map".')
            elif (
                p_lat is not None
                and p_lng is not None
                and abs(p_lat - d_lat) < 1e-4
                and abs(p_lng - d_lng) < 1e-4
            ):
                self.add_error('drop', 'Pickup and Drop locations cannot be the same.')

        return cleaned


class PassengerDetailsForm(forms.Form):
    """Part 4 passenger contact, address, payment & terms validation."""

    name = forms.CharField(
        max_length=120,
        error_messages={'required': 'Please enter your full name.'},
    )
    phone = forms.CharField(
        max_length=16,
        error_messages={'required': 'Please enter your 10-digit Indian mobile number.'},
    )
    alternate_phone = forms.CharField(max_length=16, required=False)
    email = forms.EmailField(
        required=False,
        error_messages={'invalid': 'Please enter a valid email address.'},
    )
    exact_address = forms.CharField(
        widget=forms.Textarea(attrs={'rows': 2}),
        error_messages={'required': 'Please enter your exact pickup address / landmark (house no., gali, nearby temple/school).'},
    )
    notes = forms.CharField(required=False, max_length=500)
    payment_method = forms.ChoiceField(
        choices=[('pay_to_driver', 'Pay to driver (Cash/UPI)')],
        initial='pay_to_driver',
    )
    agreed_terms = forms.BooleanField(
        required=True,
        error_messages={'required': 'Please agree to the Terms & Cancellation Policy to continue.'},
    )

    def clean_name(self):
        val = self.cleaned_data['name'].strip()
        if len(val) < 2:
            raise forms.ValidationError('Please enter your full name (at least 2 characters).')
        return val

    def clean_phone(self):
        raw = self.cleaned_data['phone']
        validate_indian_phone(raw)
        return normalize_indian_phone(raw)

    def clean_alternate_phone(self):
        raw = (self.cleaned_data.get('alternate_phone') or '').strip()
        if not raw:
            return ''
        validate_indian_phone(raw)
        return normalize_indian_phone(raw)

    def clean_exact_address(self):
        val = self.cleaned_data['exact_address'].strip()
        if len(val) < 5:
            raise forms.ValidationError('Please enter a clear pickup landmark or house address.')
        return val


class TrackBookingForm(forms.Form):
    """Lookup form for /booking/track/."""

    booking_code = forms.CharField(
        max_length=24,
        error_messages={'required': 'Please enter your Booking ID (e.g. GT-261209-0001).'},
    )
    phone = forms.CharField(
        max_length=16,
        error_messages={'required': 'Please enter your 10-digit mobile number.'},
    )

    def clean_booking_code(self):
        return self.cleaned_data['booking_code'].strip().upper()

    def clean_phone(self):
        raw = self.cleaned_data['phone']
        validate_indian_phone(raw)
        return normalize_indian_phone(raw)


class BookingForm(forms.ModelForm):
    """Legacy/direct cab booking form for /book/<slug>/."""

    class Meta:
        model = Booking
        fields = [
            'trip_type',
            'trip_mode',
            'pickup',
            'drop',
            'date',
            'time',
            'name',
            'phone',
            'notes',
        ]
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'time': forms.TimeInput(attrs={'type': 'time'}),
            'notes': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Landmark, elder assistance, or flight number (optional)'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if len(name) < 2:
            raise forms.ValidationError('Please enter your full name (at least 2 characters).')
        return name

    def clean_phone(self):
        raw_phone = self.cleaned_data['phone']
        validate_indian_phone(raw_phone)
        return normalize_indian_phone(raw_phone)

    def clean_date(self):
        selected_date = self.cleaned_data['date']
        if selected_date < date.today():
            raise forms.ValidationError('Pickup date cannot be in the past.')
        return selected_date


class EnquiryForm(forms.ModelForm):
    """Validates callback and custom trip enquiries."""

    class Meta:
        model = Enquiry
        fields = ['name', 'phone', 'message']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Your full name'}),
            'phone': forms.TextInput(attrs={'placeholder': '10-digit mobile number', 'inputmode': 'numeric'}),
            'message': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Tell us your route, date, or special assistance need...'}),
        }

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        if len(name) < 2:
            raise forms.ValidationError('Please enter your full name.')
        return name

    def clean_phone(self):
        raw_phone = self.cleaned_data['phone']
        validate_indian_phone(raw_phone)
        return normalize_indian_phone(raw_phone)

    def clean_message(self):
        msg = self.cleaned_data['message'].strip()
        if len(msg) < 5:
            raise forms.ValidationError('Please share a few more details in your message.')
        return msg
