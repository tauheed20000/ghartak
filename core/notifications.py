import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def notify_owner_email(booking):
    """Send an email alert to info@ghartakcab.com whenever a new booking is created."""
    recipient = getattr(settings, 'OWNER_NOTIFICATION_EMAIL', 'info@ghartakcab.com')
    if not recipient:
        return False

    fare_str = f'₹{booking.estimated_fare}' if booking.estimated_fare else 'Fare on call'
    subject = f'[GharTak New Booking] {booking.booking_code} — {booking.name} ({booking.get_trip_type_display()})'
    body = (
        f'New cab booking received on GharTak ({booking.get_source_display()}):\n\n'
        f'Booking ID: {booking.booking_code}\n'
        f'Customer: {booking.name}\n'
        f'Mobile: +91 {booking.phone}\n'
        f'Service: {booking.get_trip_type_display()} ({booking.get_trip_mode_display()})\n'
        f'Vehicle: {booking.vehicle.name}\n'
        f'Pickup: {booking.pickup}\n'
        f'Drop: {booking.drop or "Local Rental"}\n'
        f'Date & Time: {booking.date.strftime("%d %b %Y")} at {booking.time.strftime("%I:%M %p")}\n'
        f'Passengers: {booking.passengers}\n'
        f'Distance: {booking.distance_km or "N/A"} km\n'
        f'Estimated Fare: {fare_str}\n'
        f'Exact Address: {booking.exact_address or "-"}\n'
        f'Special Notes: {booking.notes or "-"}\n'
    )
    try:
        send_mail(
            subject=subject,
            message=body,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@ghartakcab.com'),
            recipient_list=[recipient],
            fail_silently=False,
        )
        return True
    except Exception as exc:
        logger.warning('Owner booking email alert failed for %s: %s', booking.booking_code, exc)
        return False


def notify_owner_whatsapp(booking):
    """
    Placeholder for future WhatsApp Business API notification to the GharTak owner desk.
    When integrated, send a template message with booking.booking_code, pickup, drop, and phone.
    """
    logger.debug('WhatsApp API notification placeholder invoked for %s', booking.booking_code)
    return False
