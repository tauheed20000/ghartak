from django.urls import path

from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),

    # Automatic Maps & Distance APIs
    path('api/places/autocomplete/', views.api_places_autocomplete, name='api_places_autocomplete'),
    path('api/places/details/', views.api_places_details, name='api_places_details'),
    path('api/places/reverse/', views.api_places_reverse, name='api_places_reverse'),
    path('api/distance/', views.api_distance, name='api_distance'),

    # Multi-step Automatic Booking Flow
    path('booking/select/', views.booking_select, name='booking_select'),
    path('booking/details/', views.booking_details, name='booking_details'),
    path('booking/confirmed/<str:booking_id>/', views.booking_confirmed, name='booking_confirmed'),
    path('booking/slip/<str:booking_id>/', views.booking_slip, name='booking_slip'),
    path('booking/track/', views.booking_track, name='booking_track'),

    # Policies
    path('policies/<slug:slug>/', views.policy_page, name='policy'),

    # Legacy/Direct Booking, Enquiry, and Chatbot API
    path('search/', views.search_cabs, name='search'),
    path('book/<slug:slug>/', views.book_cab, name='book'),
    path('booking/<str:booking_code>/', views.booking_confirmation, name='booking_confirmation'),
    path('enquiry/', views.submit_enquiry, name='enquiry'),
    path('api/chat/', views.chat_api, name='chat_api'),
]
