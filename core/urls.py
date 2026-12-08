from django.urls import path

from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('search/', views.search_cabs, name='search'),
    path('book/<slug:slug>/', views.book_cab, name='book'),
    path('booking/<str:booking_code>/', views.booking_confirmation, name='booking_confirmation'),
    path('enquiry/', views.submit_enquiry, name='enquiry'),
    path('api/chat/', views.chat_api, name='chat_api'),
]
