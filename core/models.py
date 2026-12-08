from datetime import timedelta

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .validators import validate_indian_phone


class Vehicle(models.Model):
    """Represents a cab category in the GharTak fleet."""

    CATEGORY_CHOICES = [
        ('mpv', '7-Seater MPV'),
        ('sedan', 'Sedan'),
        ('hatchback', 'Hatchback'),
        ('tempo', 'Tempo Traveller'),
    ]

    name = models.CharField(max_length=100)
    subtitle = models.CharField(max_length=120, blank=True)
    slug = models.SlugField(unique=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='sedan')
    seats = models.PositiveSmallIntegerField()
    bags = models.PositiveSmallIntegerField()
    ac = models.BooleanField(default=True)
    fuel = models.CharField(max_length=20, default='CNG')
    rate_per_km = models.PositiveIntegerField()
    image = models.ImageField(upload_to='vehicles/', blank=True, null=True)
    is_available = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        fare_label = f'₹{self.rate_per_km}/km' if self.rate_per_km else 'Fare on call'
        return f'{self.name} ({fare_label})'


class FareSettings(models.Model):
    """Admin-editable global fare rules (minimum km, allowances, night & assist fees)."""

    min_km_one_way = models.PositiveIntegerField(default=0, help_text='Minimum billable km for One Way (0 = actual km)')
    min_km_per_day_round_trip = models.PositiveIntegerField(default=0, help_text='Minimum km/day for Round Trip (0 = actual km)')
    driver_allowance_per_day = models.PositiveIntegerField(default=0, help_text='Driver batta per day for Round Trip in ₹')
    night_charge = models.PositiveIntegerField(default=0, help_text='Flat night fee if pickup is between 10 PM and 6 AM in ₹')
    special_assist_fee = models.PositiveIntegerField(default=0, help_text='Extra care fee for Special Assist rides in ₹')
    gst_percent = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Fare Settings'
        verbose_name_plural = 'Fare Settings'

    def __str__(self):
        return 'Global Fare Settings'

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class LocalPackage(models.Model):
    """Hourly/distance local rental package priced per vehicle."""

    name = models.CharField(max_length=80)
    code = models.SlugField()
    hours = models.PositiveSmallIntegerField()
    max_km = models.PositiveIntegerField()
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='local_packages')
    price = models.PositiveIntegerField(default=0, help_text='Fixed package price in ₹ (0 = Fare on call)')
    extra_km_rate = models.PositiveIntegerField(default=0)
    extra_hour_rate = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['hours', 'vehicle__display_order']
        unique_together = [('code', 'vehicle')]

    def __str__(self):
        price_str = f'₹{self.price}' if self.price else 'Fare on call'
        return f'{self.name} — {self.vehicle.name} ({price_str})'


class AirportFare(models.Model):
    """Fixed airport transfer fare per vehicle (falls back to km × rate when 0)."""

    airport_name = models.CharField(max_length=120)
    airport_code = models.CharField(max_length=10)
    airport_lat = models.FloatField(default=25.5913)
    airport_lng = models.FloatField(default=85.0880)
    vehicle = models.ForeignKey(Vehicle, on_delete=models.CASCADE, related_name='airport_fares')
    fixed_price = models.PositiveIntegerField(default=0, help_text='Fixed transfer fare in ₹ (0 = use km × rate)')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['airport_name', 'vehicle__display_order']
        unique_together = [('airport_code', 'vehicle')]

    def __str__(self):
        price_str = f'₹{self.fixed_price}' if self.fixed_price else 'km × rate'
        return f'{self.airport_name} ({self.airport_code}) — {self.vehicle.name} ({price_str})'


class DistanceCache(models.Model):
    """30-day cache for OSRM driving distances and durations."""

    origin_key = models.CharField(max_length=40, db_index=True)
    dest_key = models.CharField(max_length=40, db_index=True)
    origin_lat = models.FloatField()
    origin_lng = models.FloatField()
    dest_lat = models.FloatField()
    dest_lng = models.FloatField()
    distance_km = models.DecimalField(max_digits=7, decimal_places=1)
    duration_minutes = models.PositiveIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [('origin_key', 'dest_key')]
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.origin_key} -> {self.dest_key}: {self.distance_km} km'


class Route(models.Model):
    """Represents a popular cab route with known distance for fare estimation."""

    from_city = models.CharField(max_length=80, default='Samastipur')
    to_city = models.CharField(max_length=100)
    distance_km = models.PositiveIntegerField()
    duration_text = models.CharField(max_length=40, blank=True)
    tags = models.CharField(
        max_length=150,
        blank=True,
        help_text='Comma-separated tags, e.g. "One-Way, Round Trip"',
    )
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        return f'{self.from_city} -> {self.to_city} ({self.distance_km} km)'

    def tag_list(self):
        """Return cleaned list of tags for template rendering."""
        return [tag.strip() for tag in self.tags.split(',') if tag.strip()]


class Booking(models.Model):
    """Represents a cab booking request created by a customer."""

    TRIP_TYPE_CHOICES = [
        ('outstation', 'Outstation'),
        ('local', 'Local Rental'),
        ('airport', 'Airport Transfer'),
        ('special_assist', 'Special Assist'),
    ]

    TRIP_MODE_CHOICES = [
        ('one_way', 'One Way'),
        ('round_trip', 'Round Trip'),
    ]

    STATUS_CHOICES = [
        ('new_request', 'New Request'),
        ('called', 'Called'),
        ('fare_quoted', 'Fare Quoted'),
        ('confirmed', 'Confirmed'),
        ('driver_assigned', 'Driver Assigned'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('not_interested', 'Not Interested'),
    ]

    PAYMENT_MODE_CHOICES = [
        ('cash', 'Cash'),
        ('upi', 'UPI'),
    ]

    SOURCE_CHOICES = [
        ('website', 'Website'),
        ('chatbot', 'Chatbot'),
    ]

    PAYMENT_CHOICES = [
        ('pay_to_driver', 'Pay to driver (Cash/UPI)'),
        ('razorpay', 'Online Payment (Razorpay)'),
    ]

    booking_code = models.CharField(max_length=24, unique=True, editable=False)
    trip_type = models.CharField(max_length=20, choices=TRIP_TYPE_CHOICES, default='outstation')
    trip_mode = models.CharField(max_length=20, choices=TRIP_MODE_CHOICES, default='one_way')
    airport_direction = models.CharField(max_length=20, blank=True)
    local_package = models.ForeignKey(LocalPackage, null=True, blank=True, on_delete=models.SET_NULL)
    pickup = models.CharField(max_length=255)
    pickup_address = models.CharField(max_length=300, blank=True)
    pickup_lat = models.FloatField(null=True, blank=True)
    pickup_lng = models.FloatField(null=True, blank=True)
    drop = models.CharField(max_length=255, blank=True)
    drop_address = models.CharField(max_length=300, blank=True)
    drop_lat = models.FloatField(null=True, blank=True)
    drop_lng = models.FloatField(null=True, blank=True)
    date = models.DateField()
    return_date = models.DateField(null=True, blank=True)
    time = models.TimeField()
    passengers = models.PositiveSmallIntegerField(default=4)
    distance_km = models.DecimalField(max_digits=7, decimal_places=1, null=True, blank=True)
    duration_text = models.CharField(max_length=60, blank=True)
    special_assist_options = models.JSONField(default=list, blank=True)

    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=15, validators=[validate_indian_phone])
    alternate_phone = models.CharField(max_length=15, blank=True)
    email = models.EmailField(blank=True)
    exact_address = models.TextField(blank=True)
    payment_method = models.CharField(max_length=30, choices=PAYMENT_CHOICES, default='pay_to_driver')
    agreed_terms = models.BooleanField(default=False)

    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name='bookings')
    estimated_fare = models.PositiveIntegerField(null=True, blank=True)
    fare_breakdown = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new_request')
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='website')
    notes = models.TextField(blank=True)

    # Staff-only Call & Negotiation Fields (never visible to customers before confirmation)
    quoted_fare = models.PositiveIntegerField(null=True, blank=True)
    final_fare = models.PositiveIntegerField(null=True, blank=True)
    advance_received = models.PositiveIntegerField(default=0)
    payment_mode = models.CharField(max_length=20, choices=PAYMENT_MODE_CHOICES, default='cash', blank=True)
    call_notes = models.TextField(blank=True)
    called_by = models.CharField(max_length=100, blank=True)
    called_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.TextField(blank=True)

    driver_name = models.CharField(max_length=100, blank=True)
    driver_phone = models.CharField(max_length=15, blank=True)
    vehicle_number = models.CharField(max_length=30, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.booking_code} — {self.name} ({self.pickup} -> {self.drop or "Local"})'

    def is_overdue_new_request(self):
        """Return True if New Request is older than 15 minutes."""
        return (
            self.status == 'new_request'
            and self.created_at is not None
            and self.created_at <= timezone.now() - timedelta(minutes=15)
        )

    def show_final_fare_to_customer(self):
        """Expose final_fare to customer only after status reaches Confirmed or beyond."""
        return (
            self.status in ('confirmed', 'driver_assigned', 'completed')
            and self.final_fare is not None
        )

    def google_maps_route_url(self):
        """Return Google Maps driving link when both coordinates are available."""
        if (
            self.pickup_lat is not None
            and self.pickup_lng is not None
            and self.drop_lat is not None
            and self.drop_lng is not None
        ):
            return (
                f'https://www.google.com/maps/dir/?api=1'
                f'&origin={self.pickup_lat},{self.pickup_lng}'
                f'&destination={self.drop_lat},{self.drop_lng}'
            )
        return ''

    def save(self, *args, **kwargs):
        is_new = self.pk is None and not self.booking_code
        if is_new:
            self.booking_code = 'GT-TEMP'
        super().save(*args, **kwargs)
        if is_new:
            date_tag = timezone.localtime().strftime('%y%m%d')
            self.booking_code = f'GT-{date_tag}-{self.pk:04d}'
            Booking.objects.filter(pk=self.pk).update(booking_code=self.booking_code)


class Testimonial(models.Model):
    """Customer review displayed on the homepage when approved."""

    AVATAR_COLOR_CHOICES = [
        ('#0F2A4A', 'Navy'),
        ('#6CC024', 'Green'),
        ('#F5A623', 'Sun Orange'),
    ]

    name = models.CharField(max_length=100)
    service = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, default='Samastipur')
    text = models.TextField()
    rating = models.PositiveSmallIntegerField(
        default=5,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    avatar_color = models.CharField(
        max_length=20,
        choices=AVATAR_COLOR_CHOICES,
        default='#0F2A4A',
    )
    is_approved = models.BooleanField(default=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', '-created_at']

    def __str__(self):
        return f'{self.name} ({self.city})'

    def initials(self):
        """Return uppercase initials for avatar circle."""
        parts = self.name.split()
        if len(parts) >= 2:
            return f'{parts[0][0]}{parts[1][0]}'.upper()
        return self.name[:2].upper()


class Enquiry(models.Model):
    """General callback or custom trip enquiry submitted by visitors."""

    SOURCE_CHOICES = [
        ('website', 'Website'),
        ('chatbot', 'Chatbot'),
    ]

    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=15, validators=[validate_indian_phone])
    message = models.TextField()
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='website')
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Enquiries'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} ({self.phone})'


class ChatFAQ(models.Model):
    """Editable FAQ entries matched by the GharTak Saathi chatbot."""

    question = models.CharField(max_length=255)
    keywords = models.CharField(
        max_length=400,
        help_text='Comma-separated keywords or phrases used for matching.',
    )
    answer_hinglish = models.TextField()
    answer_english = models.TextField()
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Chat FAQ'
        verbose_name_plural = 'Chat FAQs'
        ordering = ['display_order', 'id']

    def __str__(self):
        return self.question

    def keyword_list(self):
        return [kw.strip().lower() for kw in self.keywords.split(',') if kw.strip()]


class ChatLog(models.Model):
    """Stores chatbot conversations so the team can review questions and missing FAQs."""

    session_id = models.CharField(max_length=64, db_index=True)
    user_message = models.TextField()
    bot_reply = models.TextField()
    matched_intent = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.matched_intent or "chat"}] {self.user_message[:50]}'
