from django.contrib import admin

from .models import Booking, Enquiry, Route, Testimonial, Vehicle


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


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = (
        'booking_code',
        'name',
        'phone',
        'trip_type',
        'trip_mode',
        'pickup',
        'drop',
        'date',
        'time',
        'vehicle',
        'estimated_fare',
        'status',
        'created_at',
    )
    list_filter = ('status', 'date', 'trip_type', 'trip_mode', 'vehicle')
    search_fields = ('booking_code', 'name', 'phone', 'pickup', 'drop')
    list_editable = ('status',)
    date_hierarchy = 'date'
    readonly_fields = ('booking_code', 'created_at')


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = (
        'name',
        'city',
        'service',
        'rating',
        'is_approved',
        'display_order',
        'created_at',
    )
    list_filter = ('is_approved', 'rating', 'city')
    search_fields = ('name', 'city', 'service', 'text')
    list_editable = ('is_approved', 'display_order')


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'message', 'is_resolved', 'created_at')
    list_filter = ('is_resolved', 'created_at')
    search_fields = ('name', 'phone', 'message')
    list_editable = ('is_resolved',)
    readonly_fields = ('created_at',)
