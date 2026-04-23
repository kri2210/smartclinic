"""
MediCare - URL Routes
======================
All API endpoints organized by feature area.

New routes added:
  - /api/admin/doctors/<id>/detail/  → Admin view doctor documents
  - /api/reports/upload/             → Patient upload report to Supabase
  - /api/reports/my/                 → Patient view their reports
  - /api/reports/doctor/             → Doctor view assigned reports
"""
from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from . import views

urlpatterns = [
    # ── Auth ──────────────────────────────────────────────────────────────────
    path('auth/register/', views.RegisterView.as_view(), name='register'),
    path('auth/login/', views.LoginView.as_view(), name='login'),
    path('auth/me/', views.MeView.as_view(), name='me'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('auth/change-password/', views.ChangePasswordView.as_view(), name='change_password'),
    path('auth/delete-account/', views.DeleteAccountView.as_view(), name='delete_account'),

    # ── Doctors (public) ──────────────────────────────────────────────────────
    path('doctors/', views.DoctorListView.as_view(), name='doctor_list'),
    path('doctors/<uuid:pk>/', views.DoctorDetailView.as_view(), name='doctor_detail'),
    path('doctors/<uuid:doctor_id>/slots/', views.DoctorSlotsView.as_view(), name='doctor_slots'),

    # ── Admin: doctor management ──────────────────────────────────────────────
    path('admin/doctors/', views.AdminDoctorListView.as_view(), name='admin_doctor_list'),
    path('admin/doctors/<uuid:doctor_id>/detail/', views.AdminDoctorDetailView.as_view(), name='admin_doctor_detail'),
    path('admin/doctors/<uuid:doctor_id>/approve/', views.AdminDoctorApproveView.as_view(), name='admin_approve'),

    # ── Appointments ──────────────────────────────────────────────────────────
    path('appointments/book/', views.BookAppointmentView.as_view(), name='book_appointment'),
    path('appointments/my/', views.PatientAppointmentsView.as_view(), name='patient_appointments'),
    path('appointments/doctor/', views.DoctorAppointmentsView.as_view(), name='doctor_appointments'),
    path('appointments/<uuid:appointment_id>/cancel/', views.CancelAppointmentView.as_view(), name='cancel_appointment'),
    path('admin/appointments/', views.AdminAllAppointmentsView.as_view(), name='admin_appointments'),

    # ── Patient Reports ───────────────────────────────────────────────────────
    path('reports/upload/', views.PatientReportUploadView.as_view(), name='report_upload'),
    path('reports/my/', views.PatientReportUploadView.as_view(), name='patient_reports'),
    path('reports/doctor/', views.DoctorReportsView.as_view(), name='doctor_reports'),

    # ── File Serving (base64 from DB → binary response) ───────────────────────
    path('files/doctor/<uuid:doctor_id>/<str:file_type>/', views.ServeDoctorFileView.as_view(), name='serve_doctor_file'),
    path('files/report/<uuid:report_id>/', views.ServeReportFileView.as_view(), name='serve_report_file'),

    # ── Doctor Availability ───────────────────────────────────────────────────
    path('doctor/schedule/', views.DoctorScheduleView.as_view(), name='doctor_schedule'),
    path('doctor/block-slot/', views.BlockSlotView.as_view(), name='block_slot'),
    path('doctor/day-off/', views.DayOffView.as_view(), name='day_off'),
    path('doctor/update-fee/', views.UpdateDoctorFeeView.as_view(), name='update_fee'),

    # ── Payment ───────────────────────────────────────────────────────────────
    path('payment/process/', views.MockPaymentView.as_view(), name='mock_payment'),
    # Razorpay real payment gateway
    path('payment/razorpay/create/', views.CreateRazorpayOrderView.as_view(), name='razorpay_create'),
    path('payment/razorpay/verify/', views.VerifyRazorpayPaymentView.as_view(), name='razorpay_verify'),
    # Razorpay UPI QR code
    path('payment/razorpay/qr/create/', views.CreateRazorpayQRView.as_view(), name='razorpay_qr_create'),
    path('payment/razorpay/qr/verify/', views.VerifyRazorpayQRPaymentView.as_view(), name='razorpay_qr_verify'),
]

