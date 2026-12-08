from datetime import date

from django import forms

from .models import Booking, Enquiry
from .validators import normalize_indian_phone, validate_indian_phone


class CabSearchForm(forms.Form):
    """Validates search query parameters from the Hero widget and Search page."""

    trip_type = forms.ChoiceField(choices=Booking.TRIP_TYPE_CHOICES, initial='outstation')
    trip_mode = forms.ChoiceField(choices=Booking.TRIP_MODE_CHOICES, initial='one_way')
    pickup = forms.CharField(
        max_length=200,
        error_messages={'required': 'Please enter a pickup location.'},
    )
    drop = forms.CharField(
        max_length=200,
        error_messages={'required': 'Please enter a drop destination.'},
    )
    date = forms.DateField(
        error_messages={
            'required': 'Please choose a pickup date.',
            'invalid': 'Please enter a valid pickup date.',
        }
    )
    time = forms.TimeField(
        error_messages={
            'required': 'Please choose a pickup time.',
            'invalid': 'Please enter a valid pickup time.',
        }
    )

    def clean_pickup(self):
        val = self.cleaned_data['pickup'].strip()
        if len(val) < 2:
            raise forms.ValidationError('Pickup location is too short.')
        return val

    def clean_drop(self):
        val = self.cleaned_data['drop'].strip()
        if len(val) < 2:
            raise forms.ValidationError('Drop destination is too short.')
        return val

    def clean_date(self):
        selected_date = self.cleaned_data['date']
        if selected_date < date.today():
            raise forms.ValidationError('Pickup date cannot be in the past.')
        return selected_date


class BookingForm(forms.ModelForm):
    """Form for capturing customer contact and trip details to confirm a cab booking."""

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
        error_messages = {
            'name': {'required': 'Please enter the passenger or contact name.'},
            'phone': {'required': 'Please enter a 10-digit Indian mobile number.'},
            'pickup': {'required': 'Please enter your pickup address.'},
            'drop': {'required': 'Please enter your drop destination.'},
            'date': {'required': 'Please select a pickup date.'},
            'time': {'required': 'Please select a pickup time.'},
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
        error_messages = {
            'name': {'required': 'Please enter your name.'},
            'phone': {'required': 'Please enter your 10-digit mobile number.'},
            'message': {'required': 'Please write a short message about your trip.'},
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
