from django.contrib import admin
from django.db.models import Case, IntegerField, Value, When
from django.utils import timezone
from django.utils.html import format_html

from .models import (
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


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'category',
        'seats',
        'bags',
        'ac',
        'fuel',
        'rate_per_km',
        'is_available',
        'is_featured',
        'display_order',
    )
    list_filter = ('category', 'ac', 'fuel', 'is_available', 'is_featured')
    search_fields = ('name', 'subtitle', 'slug')
    list_editable = ('rate_per_km', 'is_available', 'is_featured', 'display_order')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(FareSettings)
class FareSettingsAdmin(admin.ModelAdmin):
    list_display = (
        'min_km_one_way',
        'min_km_per_day_round_trip',
        'driver_allowance_per_day',
        'night_charge',
        'special_assist_fee',
        'updated_at',
    )


@admin.register(LocalPackage)
class LocalPackageAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'vehicle', 'hours', 'max_km', 'price', 'extra_km_rate', 'extra_hour_rate', 'is_active')
    list_filter = ('code', 'vehicle', 'is_active')
    search_fields = ('name', 'code', 'vehicle__name')
    list_editable = ('price', 'extra_km_rate', 'extra_hour_rate', 'is_active')


@admin.register(AirportFare)
class AirportFareAdmin(admin.ModelAdmin):
    list_display = ('airport_name', 'airport_code', 'vehicle', 'fixed_price', 'is_active')
    list_filter = ('airport_code', 'vehicle', 'is_active')
    search_fields = ('airport_name', 'airport_code', 'vehicle__name')
    list_editable = ('fixed_price', 'is_active')


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = (
        'from_city',
        'to_city',
        'distance_km',
        'duration_text',
        'is_active',
        'display_order',
    )
    list_filter = ('from_city', 'is_active')
    search_fields = ('from_city', 'to_city', 'tags')
    list_editable = ('distance_km', 'is_active', 'display_order')


@admin.register(DistanceCache)
class DistanceCacheAdmin(admin.ModelAdmin):
    list_display = ('origin_key', 'dest_key', 'distance_km', 'duration_minutes', 'updated_at')
    search_fields = ('origin_key', 'dest_key')
    readonly_fields = ('updated_at',)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'booking_code',
        'name',
        'phone',
        'route_summary',
        'distance_km',
        'date_time_display',
        'vehicle',
        'status',
        'created_time_display',
        'call_and_whatsapp',
        'map_link',
    )
    list_filter = ('status', 'date', 'trip_type', 'source', 'vehicle')
    search_fields = ('booking_code', 'phone', 'name', 'pickup', 'drop')
    list_editable = ('status',)
    date_hierarchy = 'date'
    readonly_fields = ('booking_code', 'created_at', 'fare_breakdown', 'map_link')
    actions = ('mark_called', 'mark_confirmed', 'mark_completed', 'mark_cancelled')

    fieldsets = (
        (
            'Booking Overview',
            {'fields': ('booking_code', 'status', 'source', 'trip_type', 'trip_mode', 'passengers', 'created_at')},
        ),
        (
            'Route & Schedule',
            {
                'fields': (
                    'pickup', 'pickup_address', 'pickup_lat', 'pickup_lng',
                    'drop', 'drop_address', 'drop_lat', 'drop_lng',
                    'distance_km', 'duration_text', 'date', 'return_date', 'time',
                    'local_package', 'airport_direction', 'map_link',
                )
            },
        ),
        (
            'Customer Details',
            {'fields': ('name', 'phone', 'alternate_phone', 'email', 'exact_address', 'special_assist_options', 'notes')},
        ),
        (
            'Call & Negotiation (Staff Only)',
            {
                'fields': (
                    'quoted_fare', 'final_fare', 'advance_received', 'payment_mode',
                    'call_notes', 'called_by', 'called_at', 'cancel_reason',
                )
            },
        ),
        (
            'Driver Assignment',
            {'fields': ('driver_name', 'driver_phone', 'vehicle_number')},
        ),
        (
            'Vehicle & System Snapshot',
            {'fields': ('vehicle', 'estimated_fare', 'fare_breakdown', 'payment_method', 'agreed_terms')},
        ),
    )

    class Media:
        js = ('js/admin_booking_highlight.js',)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        today = timezone.localdate()
        return qs.annotate(
            is_today_order=Case(
                When(date=today, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        ).order_by('is_today_order', '-created_at')

    @admin.display(description='Route')
    def route_summary(self, obj):
        if obj.drop:
            return f'{obj.pickup} → {obj.drop}'
        return f'{obj.pickup} (Local)'

    @admin.display(description='Date / Time', ordering='date')
    def date_time_display(self, obj):
        return f'{obj.date.strftime("%d %b")} · {obj.time.strftime("%I:%M %p")}'

    @admin.display(description='Created Time', ordering='created_at')
    def created_time_display(self, obj):
        local_dt = timezone.localtime(obj.created_at)
        label = local_dt.strftime('%d %b %I:%M %p')
        if obj.is_overdue_new_request():
            return format_html(
                '<span data-booking-overdue="1" style="color:#B91C1C;font-weight:700;">⚠ {} (15m+)</span>',
                label,
            )
        return label

    @admin.display(description='Call / WhatsApp')
    def call_and_whatsapp(self, obj):
        return format_html(
            '<a href="tel:+91{0}" style="font-weight:600;color:#0F2A4A;">Call</a> &middot; '
            '<a href="https://wa.me/91{0}" target="_blank" rel="noopener noreferrer" style="font-weight:600;color:#15803D;">WhatsApp</a>',
            obj.phone,
        )

    @admin.display(description='Map')
    def map_link(self, obj):
        url = obj.google_maps_route_url()
        if url:
            return format_html('<a href="{}" target="_blank" rel="noopener noreferrer">View route on map</a>', url)
        return '-'

    @admin.action(description='Mark selected bookings as Called')
    def mark_called(self, request, queryset):
        queryset.update(status='called', called_at=timezone.now(), called_by=request.user.get_username())

    @admin.action(description='Mark selected bookings as Confirmed')
    def mark_confirmed(self, request, queryset):
        queryset.update(status='confirmed')

    @admin.action(description='Mark selected bookings as Completed')
    def mark_completed(self, request, queryset):
        queryset.update(status='completed')

    @admin.action(description='Mark selected bookings as Cancelled')
    def mark_cancelled(self, request, queryset):
        queryset.update(status='cancelled')


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'service', 'rating', 'is_approved', 'display_order', 'created_at')
    list_filter = ('is_approved', 'rating', 'city')
    search_fields = ('name', 'city', 'service', 'text')
    list_editable = ('is_approved', 'display_order')


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'source', 'message', 'is_resolved', 'created_at')
    list_filter = ('source', 'is_resolved', 'created_at')
    search_fields = ('name', 'phone', 'message')
    list_editable = ('is_resolved',)
    readonly_fields = ('created_at',)


@admin.register(ChatFAQ)
class ChatFAQAdmin(admin.ModelAdmin):
    list_display = ('question', 'keywords', 'is_active', 'display_order', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('question', 'keywords', 'answer_hinglish', 'answer_english')
    list_editable = ('is_active', 'display_order')


@admin.register(ChatLog)
class ChatLogAdmin(admin.ModelAdmin):
    list_display = ('session_id', 'matched_intent', 'user_message', 'bot_reply', 'created_at')
    list_filter = ('matched_intent', 'created_at')
    search_fields = ('session_id', 'user_message', 'bot_reply', 'matched_intent')
    readonly_fields = ('session_id', 'user_message', 'bot_reply', 'matched_intent', 'created_at')
