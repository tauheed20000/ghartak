from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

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
        return f'{self.name} (₹{self.rate_per_km}/km)'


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
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]

    SOURCE_CHOICES = [
        ('website', 'Website'),
        ('chatbot', 'Chatbot'),
    ]

    booking_code = models.CharField(max_length=24, unique=True, editable=False)
    trip_type = models.CharField(max_length=20, choices=TRIP_TYPE_CHOICES, default='outstation')
    trip_mode = models.CharField(max_length=20, choices=TRIP_MODE_CHOICES, default='one_way')
    pickup = models.CharField(max_length=200)
    drop = models.CharField(max_length=200)
    date = models.DateField()
    time = models.TimeField()
    name = models.CharField(max_length=120)
    phone = models.CharField(max_length=15, validators=[validate_indian_phone])
    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name='bookings')
    estimated_fare = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='website')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.booking_code} — {self.name} ({self.pickup} -> {self.drop})'

    def save(self, *args, **kwargs):
        is_new = self.pk is None and not self.booking_code
        if is_new:
            # Temporary unique placeholder before we have the auto-increment PK
            self.booking_code = 'GT-TEMP'
        super().save(*args, **kwargs)
        if is_new:
            self.booking_code = f'GT-{self.date.year}-{1000 + self.pk}'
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
