from django.urls import path  
from .import views 

urlpatterns = [
    path('', views.upload_excel_file, name='upload_excel_file'),
    path('clear-session/', views.clear_session, name='clear_session'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('all-clients/', views.all_clients_view, name='all_clients'),
    path('expired-clients/', views.expired_clients, name='expired_clients'),
    path('ok-clients/', views.ok_clients, name='ok_clients'),
    path('watchlist-clients/', views.watchlist_clients, name='watchlist_clients'),
    path('default-client/', views.default_clients, name='default_clients'),
    path('doubt-client/', views.doubt_clients, name='doubt_clients'),
    path('sub-client/', views.sub_clients, name='sub_clients'),
    path('badlist-client/', views.badlist_clients, name='badlist_clients'),
    path('calculate-npa/', views.calculate_npa, name = 'calculate_npa'),
    path('quarter-batch/', views.quarter_batch, name = 'quarter_batch'),
    path('quarter-batch/export/', views.export_quarter_batch, name='export_quarter_batch'),
    path('emi-view/', views.emi_view, name='emi_view'),
    path('calculate-npa/', views.calculate_npa, name = 'calculate_npa'),
    path('quarter-batch/', views.quarter_batch, name = 'quarter_batch'),
    path('quarter-batch/export/', views.export_quarter_batch, name='export_quarter_batch'),
    path('emi-view/', views.emi_view, name='emi_view'),
    path('clients/search/', views.client_search, name='client_search'),
    
]