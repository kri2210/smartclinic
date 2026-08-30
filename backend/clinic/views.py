"""
MediCare - Views
=================
Files are stored as base64 in Supabase PostgreSQL (no Supabase Storage SDK).
File serving endpoints decode base64 and return binary responses.
"""
from rest_framework import status, generics, permissions
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth import authenticate, get_user_model
from django.http import HttpResponse
from django.db import IntegrityError
from django.db.models import Count, Q
from django.conf import settings
from django.utils import timezone
from datetime import date, datetime, timedelta
import random
import string
import base64
import hmac
import hashlib
import razorpay
import time


from .models import Doctor, Patient, Report, Appointment, SlotBlock, DayOff
from .serializers import (
    UserSerializer, RegisterSerializer, DoctorListSerializer,
    DoctorDetailSerializer, DoctorCreateSerializer, DoctorScheduleSerializer,
    AppointmentSerializer, ReportSerializer, SlotBlockSerializer,
    DayOffSerializer, MockPaymentSerializer
)

User = get_user_model()

# In-memory cache for decoded file bytes (avoids repeated base64 decode)
_FILE_CACHE = {}
_FILE_CACHE_MAX = 200


def _cache_get(key):
    return _FILE_CACHE.get(key)


def _cache_set(key, value):
    if len(_FILE_CACHE) >= _FILE_CACHE_MAX:
        _FILE_CACHE.pop(next(iter(_FILE_CACHE)))
    _FILE_CACHE[key] = value


def encode_file(file_obj):
    """Read an uploaded file and return (base64_data, filename, content_type)."""
    data = base64.b64encode(file_obj.read()).decode('utf-8')
    return data, file_obj.name, getattr(file_obj, 'content_type', 'application/octet-stream')


def get_tokens_for_user(user):
    """Generate JWT access + refresh tokens for a user."""
    refresh = RefreshToken.for_user(user)
    return {
        'refresh': str(refresh),
        'access': str(refresh.access_token),
    }


# ═══════════════════════════════════════════════════════════════════════════════
# FILE SERVING VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

class ServeDoctorFileView(APIView):
    """Decode base64 doctor file from DB and return as binary response."""
    permission_classes = [AllowAny]

    def get(self, request, doctor_id, file_type):
        try:
            doctor = Doctor.objects.get(id=doctor_id)
        except Doctor.DoesNotExist:
            return HttpResponse(status=404)

        if file_type == 'photo':
            data, filename, ct = doctor.photo_data, doctor.photo_filename or 'photo.jpg', doctor.photo_content_type or 'image/jpeg'
        elif file_type == 'certificate':
            data, filename, ct = doctor.certificate_data, doctor.certificate_filename or 'certificate.pdf', doctor.certificate_content_type or 'application/pdf'
        elif file_type == 'noc':
            data, filename, ct = doctor.noc_data, doctor.noc_filename or 'noc.pdf', doctor.noc_content_type or 'application/pdf'
        else:
            return HttpResponse(status=400)

        if not data:
            return HttpResponse(status=404)

        cache_key = f'doctor:{doctor_id}:{file_type}'
        cached = _cache_get(cache_key)
        if cached:
            binary, ct, filename = cached
        else:
            binary = base64.b64decode(data)
            _cache_set(cache_key, (binary, ct, filename))

        resp = HttpResponse(binary, content_type=ct)
        resp['Content-Disposition'] = f'inline; filename="{filename}"'
        resp['Access-Control-Allow-Origin'] = '*'
        resp['Cache-Control'] = 'public, max-age=86400'
        return resp


class ServeReportFileView(APIView):
    """Decode base64 report file from DB and return as binary response."""
    permission_classes = [AllowAny]

    def get(self, request, report_id):
        try:
            report = Report.objects.get(id=report_id)
        except Report.DoesNotExist:
            return HttpResponse(status=404)

        if not report.file_data:
            return HttpResponse(status=404)

        ct = report.file_content_type or 'application/octet-stream'
        filename = report.file_name or 'report'

        cache_key = f'report:{report_id}'
        cached = _cache_get(cache_key)
        if cached:
            binary, ct, filename = cached
        else:
            binary = base64.b64decode(report.file_data)
            _cache_set(cache_key, (binary, ct, filename))

        resp = HttpResponse(binary, content_type=ct)
        resp['Content-Disposition'] = f'inline; filename="{filename}"'
        resp['Access-Control-Allow-Origin'] = '*'
        resp['Cache-Control'] = 'public, max-age=3600'
        return resp


# ═══════════════════════════════════════════════════════════════════════════════
# AUTH VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

class RegisterView(APIView):
    """
    Register a new user (Patient or Doctor).
    Doctor files (photo, certificate, noc) are stored as base64 in the DB.
    All three documents are mandatory for doctors.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()

            if user.role == 'doctor':
                photo = request.FILES.get('photo')
                certificate = request.FILES.get('certificate')
                noc = request.FILES.get('noc')

                if not photo:
                    user.delete()
                    return Response({'error': 'Doctor profile photo is required.'}, status=400)
                if not certificate:
                    user.delete()
                    return Response({'error': 'Medical certificate is required.'}, status=400)
                if not noc:
                    user.delete()
                    return Response({'error': 'NOC document is required.'}, status=400)

                try:
                    pd, pfn, pct = encode_file(photo)
                    cd, cfn, cct = encode_file(certificate)
                    nd, nfn, nct = encode_file(noc)

                    Doctor.objects.create(
                        user=user,
                        name=user.name,
                        specialization=request.data.get('specialty', 'General Physician'),
                        location=request.data.get('location', ''),
                        fee=request.data.get('fee', 0),
                        photo_data=pd, photo_filename=pfn, photo_content_type=pct,
                        certificate_data=cd, certificate_filename=cfn, certificate_content_type=cct,
                        noc_data=nd, noc_filename=nfn, noc_content_type=nct,
                        is_approved=False, is_active=True
                    )
                except Exception as e:
                    user.delete()
                    return Response({'error': f'Registration failed: {str(e)}'}, status=500)

            elif user.role == 'patient':
                Patient.objects.create(user=user)

            tokens = get_tokens_for_user(user)
            return Response({
                'message': 'Account created successfully.',
                'user': UserSerializer(user).data,
                'tokens': tokens
            }, status=status.HTTP_201_CREATED)

        return Response({'errors': serializer.errors}, status=status.HTTP_400_BAD_REQUEST)


class LoginView(APIView):
    """
    Login with email + password.
    Doctors with is_approved=False are blocked from logging in.
    """
    permission_classes = [AllowAny]

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        password = request.data.get('password', '')

        if not email or not password:
            return Response({'error': 'Email and password are required.'}, status=400)

        user = authenticate(request, email=email, password=password)
        if not user:
            return Response({'error': 'Invalid credentials.'}, status=401)

        if not user.is_active:
            return Response({'error': 'Account is deactivated.'}, status=403)

        # Block unapproved doctors
        if user.role == 'doctor':
            try:
                doctor = user.doctor_profile
                if not doctor.is_approved:
                    return Response(
                        {'error': 'Your doctor account is pending admin approval.'},
                        status=403
                    )
            except Doctor.DoesNotExist:
                return Response({'error': 'Doctor profile not found.'}, status=404)

        tokens = get_tokens_for_user(user)
        user_data = UserSerializer(user).data

        # Attach doctor_id if applicable
        if user.role == 'doctor':
            try:
                doctor = user.doctor_profile
                user_data['doctor_id'] = str(doctor.id)
            except Doctor.DoesNotExist:
                pass

        return Response({
            'message': f'Welcome, {user.name}!',
            'user': user_data,
            'tokens': tokens
        })


class MeView(APIView):
    """Return the currently authenticated user's profile."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user_data = UserSerializer(request.user).data
        if request.user.role == 'doctor':
            try:
                doctor = request.user.doctor_profile
                user_data['doctor_id'] = str(doctor.id)
                user_data['doctor_photo'] = doctor.photo_display
            except Doctor.DoesNotExist:
                pass
        return Response(user_data)


class ChangePasswordView(APIView):
    """Change the current user's password."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        current = request.data.get('current_password')
        new_pw = request.data.get('new_password')
        confirm = request.data.get('confirm_password')

        if not current or not new_pw or not confirm:
            return Response({'error': 'All fields required.'}, status=400)

        if not request.user.check_password(current):
            return Response({'error': 'Current password is incorrect.'}, status=400)

        if new_pw != confirm:
            return Response({'error': 'Passwords do not match.'}, status=400)

        if len(new_pw) < 6:
            return Response({'error': 'Password must be at least 6 characters.'}, status=400)

        request.user.set_password(new_pw)
        request.user.save()
        return Response({'message': 'Password changed successfully.'})


class DeleteAccountView(APIView):
    """Permanently delete the current user's account and all associated data."""
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        user = request.user
        try:
            if user.role == 'doctor':
                try:
                    doctor = user.doctor_profile
                    # Delete related appointments, slot blocks, day offs
                    Appointment.objects.filter(doctor=doctor).delete()
                    SlotBlock.objects.filter(doctor=doctor).delete()
                    DayOff.objects.filter(doctor=doctor).delete()
                    Report.objects.filter(doctor=doctor).delete()
                    doctor.delete()
                except Doctor.DoesNotExist:
                    pass
            elif user.role == 'patient':
                # Delete patient's appointments and reports
                Appointment.objects.filter(patient=user).delete()
                Report.objects.filter(patient=user).delete()
                try:
                    user.patient_profile.delete()
                except Exception:
                    pass
            # Finally delete the user
            user.delete()
            return Response({'message': 'Account deleted successfully.'}, status=200)
        except Exception as e:
            return Response({'error': f'Account deletion failed: {str(e)}'}, status=500)


# ═══════════════════════════════════════════════════════════════════════════════
# DOCTOR VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

class DoctorListView(generics.ListAPIView):
    """Public: List all approved, active doctors."""
    serializer_class = DoctorListSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        today = date.today()
        qs = Doctor.objects.filter(is_approved=True, is_active=True).annotate(
            booked_count=Count(
                'doctor_appointments',
                filter=Q(
                    doctor_appointments__appointment_date__gte=today,
                    doctor_appointments__status='upcoming',
                ),
            )
        ).defer(
            'photo_data', 'certificate_data', 'noc_data',
            'photo_filename', 'certificate_filename', 'noc_filename',
            'photo_content_type', 'certificate_content_type', 'noc_content_type',
        )
        specialty = self.request.query_params.get('specialty')
        location = self.request.query_params.get('location')
        sort = self.request.query_params.get('sort', 'rating')

        if specialty:
            qs = qs.filter(specialization=specialty)
        if location:
            qs = qs.filter(location__icontains=location)

        if sort == 'fee_low':
            qs = qs.order_by('fee')
        elif sort == 'fee_high':
            qs = qs.order_by('-fee')
        else:
            qs = qs.order_by('-rating')

        return qs


class DoctorDetailView(generics.RetrieveAPIView):
    """Public: Retrieve a single approved doctor's details."""
    queryset = Doctor.objects.filter(is_approved=True, is_active=True)
    serializer_class = DoctorDetailSerializer
    permission_classes = [AllowAny]


class DoctorSlotsView(APIView):
    """Return time slots for a doctor on a given date, with availability status."""
    permission_classes = [AllowAny]

    def get(self, request, doctor_id):
        try:
            doctor = Doctor.objects.get(id=doctor_id, is_approved=True)
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor not found.'}, status=404)

        date_str = request.query_params.get('date')
        if not date_str:
            return Response({'error': 'Date parameter required.'}, status=400)

        try:
            slot_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            return Response({'error': 'Invalid date format (YYYY-MM-DD).'}, status=400)

        # Check day off
        is_day_off = DayOff.objects.filter(doctor=doctor, date=slot_date).exists()
        if is_day_off:
            return Response({'is_day_off': True, 'slots': []})

        # Generate slots
        start = doctor.work_start
        end = doctor.work_end
        pph = doctor.patients_per_hour
        interval_mins = 60 // pph

        slots = []
        current = datetime.combine(slot_date, start)
        end_dt = datetime.combine(slot_date, end)
        now = timezone.localtime(timezone.now()).replace(tzinfo=None)

        # Get booked times
        booked_times = set(
            Appointment.objects.filter(
                doctor=doctor, appointment_date=slot_date
            ).exclude(status='cancelled').values_list('appointment_time', flat=True)
        )

        # Get blocked times
        blocked_times = set(
            SlotBlock.objects.filter(
                doctor=doctor, date=slot_date
            ).values_list('time', flat=True)
        )

        while current < end_dt:
            t = current.time()
            is_past = (current <= now and slot_date == now.date()) or slot_date < now.date()
            is_booked = t in booked_times
            is_blocked = t in blocked_times

            # Skip past slots entirely
            if not is_past:
                status_label = 'booked' if is_booked else ('blocked' if is_blocked else 'available')
                slots.append({
                    'time': t.strftime('%H:%M'),
                    'status': status_label,
                    'available': not is_booked and not is_blocked
                })

            current += timedelta(minutes=interval_mins)

        return Response({
            'is_day_off': False,
            'slots': slots,
            'doctor_name': doctor.name,
            'work_start': start.strftime('%H:%M'),
            'work_end': end.strftime('%H:%M'),
        })


# ═══════════════════════════════════════════════════════════════════════════════
# ADMIN DOCTOR MANAGEMENT
# ═══════════════════════════════════════════════════════════════════════════════

class AdminDoctorListView(APIView):
    """
    Admin: list pending + approved doctors.
    POST: Admin creates a doctor directly (files uploaded to Supabase).
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != 'admin':
            return Response({'error': 'Forbidden'}, status=403)

        pending = Doctor.objects.filter(is_approved=False)
        approved = Doctor.objects.filter(is_approved=True)
        return Response({
            'pending': DoctorListSerializer(pending, many=True).data,
            'approved': DoctorListSerializer(approved, many=True).data,
        })

    def post(self, request):
        """Admin creates a doctor directly with Supabase file uploads."""
        if request.user.role != 'admin':
            return Response({'error': 'Forbidden'}, status=403)

        name = request.data.get('name')
        email = request.data.get('email')
        password = request.data.get('password', 'password123')
        specialty = request.data.get('specialization', 'General Physician')
        location = request.data.get('location', '')
        fee = request.data.get('fee', 100)

        # File uploads
        photo = request.FILES.get('photo')
        certificate = request.FILES.get('certificate')
        noc = request.FILES.get('noc')

        if not name or not email:
            return Response({'error': 'Name and email required.'}, status=400)
        if not photo:
            return Response({'error': 'Doctor profile image is required.'}, status=400)

        email = email.lower()

        try:
            pd, pfn, pct = encode_file(photo)
            cd, cfn, cct = encode_file(certificate) if certificate else (None, None, None)
            nd, nfn, nct = encode_file(noc) if noc else (None, None, None)

            user = User.objects.create_user(
                email=email, password=password, name=name,
                role='doctor', is_approved=True
            )
            doctor = Doctor.objects.create(
                user=user, name=name, specialization=specialty,
                location=location, fee=fee,
                photo_data=pd, photo_filename=pfn, photo_content_type=pct,
                certificate_data=cd, certificate_filename=cfn, certificate_content_type=cct,
                noc_data=nd, noc_filename=nfn, noc_content_type=nct,
                is_approved=True, is_active=True, rating=4.5
            )
            return Response({
                'message': 'Doctor created.',
                'doctor': DoctorListSerializer(doctor, context={'request': request}).data
            }, status=201)
        except IntegrityError:
            return Response({'error': 'Email already exists.'}, status=400)
        except Exception as e:
            return Response({'error': f'Error: {str(e)}'}, status=500)


class AdminDoctorDetailView(APIView):
    """
    Admin: View full doctor details including document URLs.
    Returns clickable URLs for photo, certificate, and NOC.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, doctor_id):
        if request.user.role != 'admin':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = Doctor.objects.get(id=doctor_id)
            # Build file-serving URLs for documents stored as base64
            def file_url(ftype, has_data, legacy_url):
                if has_data:
                    return request.build_absolute_uri(f'/api/files/doctor/{doctor.id}/{ftype}/')
                return legacy_url

            return Response({
                'id': str(doctor.id),
                'name': doctor.name,
                'email': doctor.user.email if doctor.user else None,
                'specialization': doctor.specialization,
                'location': doctor.location,
                'fee': str(doctor.fee),
                'rating': doctor.rating,
                'photo_url': file_url('photo', doctor.photo_data, doctor.photo_url),
                'certificate_url': file_url('certificate', doctor.certificate_data, doctor.certificate_url),
                'noc_url': file_url('noc', doctor.noc_data, doctor.noc_url),
                'is_approved': doctor.is_approved,
                'is_active': doctor.is_active,
                'work_start': str(doctor.work_start),
                'work_end': str(doctor.work_end),
                'patients_per_hour': doctor.patients_per_hour,
                'created_at': doctor.created_at.isoformat(),
            })
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor not found.'}, status=404)


class AdminDoctorApproveView(APIView):
    """
    Admin: Approve or reject a doctor.

    POST: Approve (set is_approved=True on both Doctor and User)
    DELETE: Reject (delete doctor + user)
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, doctor_id):
        if request.user.role != 'admin':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = Doctor.objects.get(id=doctor_id)
            doctor.is_approved = True
            doctor.save()
            # Also approve the linked user account
            if doctor.user:
                doctor.user.is_approved = True
                doctor.user.save()
            return Response({'message': f'Dr. {doctor.name} approved!'})
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor not found.'}, status=404)

    def delete(self, request, doctor_id):
        """Reject doctor — removes both Doctor and User records."""
        if request.user.role != 'admin':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = Doctor.objects.get(id=doctor_id)
            user = doctor.user
            doctor.delete()
            if user:
                user.delete()
            return Response({'message': 'Doctor rejected and removed.'})
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor not found.'}, status=404)


# ═══════════════════════════════════════════════════════════════════════════════
# APPOINTMENT VIEWS (with dynamic status)
# ═══════════════════════════════════════════════════════════════════════════════

class BookAppointmentView(APIView):
    """
    Book an appointment for a patient.
    Validates: doctor exists, slot is free, date is not past/day-off.

    IMPORTANT: When a previously cancelled appointment exists for the same slot,
    we UPDATE it instead of creating a new one to avoid the unique_together
    (doctor, appointment_date, appointment_time) IntegrityError. This allows
    patients to re-book a slot after a failed/cancelled payment.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        doctor_id = request.data.get('doctor_id')
        date_str = request.data.get('date')
        time_str = request.data.get('time')
        medical_history = request.data.get('medical_history', '')

        if not all([doctor_id, date_str, time_str]):
            return Response({'error': 'doctor_id, date, and time are required.'}, status=400)

        try:
            doctor = Doctor.objects.select_related('user').get(
                id=doctor_id, is_approved=True, is_active=True
            )
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor not found.'}, status=404)

        try:
            apt_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            apt_time = datetime.strptime(time_str, '%H:%M').time()
        except ValueError:
            return Response({'error': 'Invalid date/time format.'}, status=400)

        # Validations
        if DayOff.objects.filter(doctor=doctor, date=apt_date).exists():
            return Response({'error': 'Doctor is on day off.'}, status=400)

        if Appointment.objects.filter(
            doctor=doctor, appointment_date=apt_date, appointment_time=apt_time
        ).exclude(status='cancelled').exists():
            return Response({'error': 'Slot already booked.'}, status=400)

        if SlotBlock.objects.filter(doctor=doctor, date=apt_date, time=apt_time).exists():
            return Response({'error': 'Slot is blocked by the doctor.'}, status=400)

        slot_dt = datetime.combine(apt_date, apt_time)
        if slot_dt < datetime.now():
            return Response({'error': 'Cannot book a past slot.'}, status=400)

        # Handle optional report file upload
        report = None
        report_file = request.FILES.get('medical_report')
        if report_file:
            try:
                fd, fn, fct = encode_file(report_file)
                report = Report.objects.create(
                    patient=request.user, doctor=doctor,
                    file_data=fd, file_name=fn, file_content_type=fct,
                    description='Uploaded during booking',
                )
            except Exception as e:
                return Response({'error': f'Report upload failed: {str(e)}'}, status=500)

        # ── Check for a previously cancelled appointment for this exact slot ──
        # Instead of creating a new record (which would violate the unique_together
        # constraint), we reuse/update the existing cancelled record. This is the
        # correct fix for the "slot conflict after payment cancellation" bug.
        cancelled_apt = Appointment.objects.filter(
            doctor=doctor,
            appointment_date=apt_date,
            appointment_time=apt_time,
            status='cancelled',
        ).first()

        if cancelled_apt:
            # Reuse the cancelled appointment record, resetting it for the new booking
            cancelled_apt.patient = request.user
            cancelled_apt.medical_history = medical_history
            cancelled_apt.status = 'upcoming'
            cancelled_apt.payment_status = 'pending'
            cancelled_apt.payment_id = None
            cancelled_apt.notes = None
            cancelled_apt.report = report
            cancelled_apt.save()
            appointment = cancelled_apt
        else:
            try:
                appointment = Appointment.objects.create(
                    patient=request.user,
                    doctor=doctor,
                    appointment_date=apt_date,
                    appointment_time=apt_time,
                    medical_history=medical_history,
                    status='upcoming',
                    payment_status='pending',
                    report=report,
                )
            except IntegrityError:
                # Race condition: another booking slipped in
                return Response({'error': 'Slot just got booked. Please pick another slot.'}, status=400)

        return Response({
            'message': 'Appointment created. Complete payment to confirm.',
            'appointment': AppointmentSerializer(appointment, context={'request': request}).data
        }, status=201)


class PatientAppointmentsView(APIView):
    """
    Patient: View all their appointments with dynamic status filtering.

    Returns two sections:
      - upcoming: appointments where datetime > now
      - completed: appointments where datetime <= now (auto-completed)
      - cancelled: manually cancelled appointments
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Auto-update stale "upcoming" appointments to "completed"
        Appointment.auto_update_statuses(patient=request.user)

        # Get filtered lists using classmethods (timezone-aware) with select_related for performance
        upcoming = Appointment.get_upcoming(patient=request.user).select_related('doctor', 'report')
        completed = Appointment.get_completed(patient=request.user).select_related('doctor', 'report')
        cancelled = Appointment.objects.filter(
            patient=request.user, status='cancelled'
        ).select_related('doctor', 'report').order_by('-appointment_date', '-appointment_time')

        ctx = {'request': request}
        return Response({
            'upcoming': AppointmentSerializer(upcoming, many=True, context=ctx).data,
            'completed': AppointmentSerializer(completed, many=True, context=ctx).data,
            'cancelled': AppointmentSerializer(cancelled, many=True, context=ctx).data,
        })


class DoctorAppointmentsView(APIView):
    """
    Doctor: View their appointments with dynamic status filtering.

    Returns two sections:
      - upcoming: future appointments
      - completed: past appointments (auto-completed)
    Security: Doctor sees ONLY their own appointments.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)

        try:
            doctor = request.user.doctor_profile
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor profile not found.'}, status=404)

        # Auto-update stale appointments
        Appointment.auto_update_statuses(doctor=doctor)

        # Get filtered lists (timezone-aware comparison) with select_related for performance
        upcoming = Appointment.get_upcoming(doctor=doctor).select_related('patient', 'report')
        completed = Appointment.get_completed(doctor=doctor).select_related('patient', 'report')

        ctx = {'request': request}
        return Response({
            'upcoming': AppointmentSerializer(upcoming, many=True, context=ctx).data,
            'completed': AppointmentSerializer(completed, many=True, context=ctx).data,
        })


class CancelAppointmentView(APIView):
    """Cancel an appointment (patient, doctor, or admin)."""
    permission_classes = [IsAuthenticated]

    def post(self, request, appointment_id):
        try:
            if request.user.role == 'patient':
                apt = Appointment.objects.get(id=appointment_id, patient=request.user)
            elif request.user.role == 'doctor':
                doctor = request.user.doctor_profile
                apt = Appointment.objects.get(id=appointment_id, doctor=doctor)
            else:  # admin
                apt = Appointment.objects.get(id=appointment_id)

            if apt.status == 'cancelled':
                return Response({'error': 'Already cancelled.'}, status=400)

            apt.status = 'cancelled'
            apt.save()
            return Response({'message': 'Appointment cancelled.'})
        except Appointment.DoesNotExist:
            return Response({'error': 'Appointment not found.'}, status=404)
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor profile not found.'}, status=404)


class AdminAllAppointmentsView(APIView):
    """Admin: View all appointments across all doctors/patients."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != 'admin':
            return Response({'error': 'Forbidden'}, status=403)

        # Auto-update all stale appointments
        Appointment.auto_update_statuses()

        upcoming_qs = Appointment.get_upcoming().select_related('patient', 'doctor', 'report')
        completed_qs = Appointment.get_completed().select_related('patient', 'doctor', 'report')
        cancelled_qs = Appointment.objects.filter(
            status='cancelled'
        ).select_related('patient', 'doctor', 'report').order_by('-appointment_date', '-appointment_time')

        ctx = {'request': request}
        upcoming_data = AppointmentSerializer(upcoming_qs, many=True, context=ctx).data
        completed_data = AppointmentSerializer(completed_qs, many=True, context=ctx).data
        cancelled_data = AppointmentSerializer(cancelled_qs, many=True, context=ctx).data

        all_data = sorted(
            upcoming_data + completed_data + cancelled_data,
            key=lambda a: (a.get('appointment_date', ''), a.get('appointment_time', '')),
            reverse=True,
        )

        return Response({
            'upcoming': upcoming_data,
            'completed': completed_data,
            'all': all_data,
        })


# ═══════════════════════════════════════════════════════════════════════════════
# PATIENT REPORT VIEWS (Supabase Storage)
# ═══════════════════════════════════════════════════════════════════════════════

class PatientReportUploadView(APIView):
    """
    Patient: Upload a medical report to Supabase Storage ("reports" bucket).

    - File is uploaded to Supabase with a UUID-based filename.
    - The signed URL is stored in the Report model.
    - Report is linked to both the patient and the selected doctor.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        doctor_id = request.data.get('doctor_id')
        report_file = request.FILES.get('report')
        description = request.data.get('description', '')

        if not doctor_id:
            return Response({'error': 'doctor_id is required.'}, status=400)
        if not report_file:
            return Response({'error': 'Report file is required.'}, status=400)

        try:
            doctor = Doctor.objects.get(id=doctor_id, is_approved=True)
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor not found.'}, status=404)

        try:
            fd, fn, fct = encode_file(report_file)
            report = Report.objects.create(
                patient=request.user, doctor=doctor,
                file_data=fd, file_name=fn, file_content_type=fct,
                description=description,
            )
            return Response({
                'message': 'Report uploaded successfully.',
                'report': ReportSerializer(report, context={'request': request}).data
            }, status=201)
        except Exception as e:
            return Response({'error': f'Upload failed: {str(e)}'}, status=500)

    def get(self, request):
        """Patient: View their own uploaded reports."""
        reports = Report.objects.filter(
            patient=request.user
        ).select_related('doctor').order_by('-uploaded_at')

        return Response(ReportSerializer(reports, many=True).data)


class DoctorReportsView(APIView):
    """
    Doctor: View reports shared with them.

    Security: Doctor sees ONLY reports assigned to them.
    Each report includes a clickable file_url to open/download.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)

        try:
            doctor = request.user.doctor_profile
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor profile not found.'}, status=404)

        # Only show reports assigned to this doctor
        reports = Report.objects.filter(
            doctor=doctor
        ).select_related('patient').order_by('-uploaded_at')

        return Response(ReportSerializer(reports, many=True).data)


# ═══════════════════════════════════════════════════════════════════════════════
# SLOT MANAGEMENT (DOCTOR)
# ═══════════════════════════════════════════════════════════════════════════════

class DoctorScheduleView(APIView):
    """Doctor updates working hours and patients per hour."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = request.user.doctor_profile
            return Response({
                'work_start': doctor.work_start.strftime('%H:%M'),
                'work_end': doctor.work_end.strftime('%H:%M'),
                'patients_per_hour': doctor.patients_per_hour,
                'fee': str(doctor.fee),
            })
        except Doctor.DoesNotExist:
            return Response({'error': 'Profile not found.'}, status=404)

    def post(self, request):
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = request.user.doctor_profile
            work_start = request.data.get('work_start')
            work_end = request.data.get('work_end')
            pph = request.data.get('patients_per_hour')

            if work_start:
                doctor.work_start = work_start
            if work_end:
                doctor.work_end = work_end
            if pph:
                doctor.patients_per_hour = int(pph)

            doctor.save()
            return Response({
                'message': 'Schedule updated.',
                'work_start': str(doctor.work_start),
                'work_end': str(doctor.work_end),
                'patients_per_hour': doctor.patients_per_hour
            })
        except Doctor.DoesNotExist:
            return Response({'error': 'Profile not found.'}, status=404)


class UpdateDoctorFeeView(APIView):
    """Doctor updates their consultation fee."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = request.user.doctor_profile
        except Doctor.DoesNotExist:
            return Response({'error': 'Doctor profile not found.'}, status=404)

        fee = request.data.get('fee')
        if fee is None:
            return Response({'error': 'fee is required.'}, status=400)
        try:
            fee = float(fee)
            if fee < 0:
                raise ValueError
        except (ValueError, TypeError):
            return Response({'error': 'Invalid fee value.'}, status=400)

        doctor.fee = fee
        doctor.save(update_fields=['fee'])
        return Response({
            'message': f'Consultation fee updated to \u20b9{fee:.0f}.',
            'fee': str(fee),
        })


class BlockSlotView(APIView):
    """Doctor blocks/unblocks a specific time slot."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = request.user.doctor_profile
        except Doctor.DoesNotExist:
            return Response({'error': 'Profile not found.'}, status=404)

        date_str = request.data.get('date')
        time_str = request.data.get('time')
        reason = request.data.get('reason', 'Blocked by doctor (offline booking)')

        try:
            slot_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            slot_time = datetime.strptime(time_str, '%H:%M').time()
        except (ValueError, TypeError):
            return Response({'error': 'Invalid date/time.'}, status=400)

        # Toggle: if exists delete, else create
        existing = SlotBlock.objects.filter(
            doctor=doctor, date=slot_date, time=slot_time
        ).first()
        if existing:
            existing.delete()
            return Response({'message': 'Slot unblocked.', 'action': 'unblocked'})

        # Check not already booked by patient
        if Appointment.objects.filter(
            doctor=doctor, appointment_date=slot_date, appointment_time=slot_time
        ).exclude(status='cancelled').exists():
            return Response(
                {'error': 'Slot is booked by a patient. Cancel appointment first.'},
                status=400
            )

        SlotBlock.objects.create(
            doctor=doctor, date=slot_date, time=slot_time, reason=reason
        )
        return Response({'message': 'Slot blocked successfully.', 'action': 'blocked'})


class DayOffView(APIView):
    """Doctor marks/unmarks a day off."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = request.user.doctor_profile
        except Doctor.DoesNotExist:
            return Response({'error': 'Profile not found.'}, status=404)

        days_off = DayOff.objects.filter(doctor=doctor, date__gte=date.today())
        return Response(DayOffSerializer(days_off, many=True).data)

    def post(self, request):
        """Toggle day off."""
        if request.user.role != 'doctor':
            return Response({'error': 'Forbidden'}, status=403)
        try:
            doctor = request.user.doctor_profile
        except Doctor.DoesNotExist:
            return Response({'error': 'Profile not found.'}, status=404)

        date_str = request.data.get('date')
        reason = request.data.get('reason', 'Day off')

        try:
            off_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            return Response({'error': 'Invalid date.'}, status=400)

        existing = DayOff.objects.filter(doctor=doctor, date=off_date).first()
        if existing:
            existing.delete()
            return Response({'message': 'Day off removed.', 'action': 'removed'})

        DayOff.objects.create(doctor=doctor, date=off_date, reason=reason)
        return Response({'message': f'{off_date} marked as day off.', 'action': 'marked'})


# ═══════════════════════════════════════════════════════════════════════════════
# MOCK PAYMENT VIEW
# ═══════════════════════════════════════════════════════════════════════════════

class MockPaymentView(APIView):
    """Simulate payment processing (mock gateway) with card, UPI, cash."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        appointment_id = request.data.get('appointment_id')
        method = request.data.get('method', 'card')

        if not appointment_id:
            return Response({'error': 'appointment_id required.'}, status=400)

        try:
            apt = Appointment.objects.get(id=appointment_id, patient=request.user)
        except Appointment.DoesNotExist:
            return Response({'error': 'Appointment not found.'}, status=404)

        if apt.payment_status == 'paid':
            return Response({'error': 'Already paid.'}, status=400)

        if method == 'cash':
            apt.payment_status = 'pending'
            apt.payment_id = 'pay_cash_' + ''.join(
                random.choices(string.ascii_letters + string.digits, k=16)
            )
            apt.status = 'upcoming'
            apt.save()
            return Response({
                'success': True,
                'payment_id': apt.payment_id,
                'message': 'Slot reserved! Please pay via cash at the clinic.',
                'appointment': AppointmentSerializer(apt).data
            })

        elif method == 'upi':
            upi_id = request.data.get('upi_id', '')
            if not upi_id:
                return Response({'error': 'UPI ID required.'}, status=400)
            apt.payment_status = 'paid'
            apt.payment_id = 'pay_upi_' + ''.join(
                random.choices(string.ascii_letters + string.digits, k=16)
            )
            apt.status = 'upcoming'
            apt.save()
            return Response({
                'success': True,
                'payment_id': apt.payment_id,
                'message': 'Payment successful via UPI.',
                'appointment': AppointmentSerializer(apt).data
            })

        else:
            # Card method (default mock)
            card_number = request.data.get('card_number', '').replace(' ', '')
            success = not card_number.startswith('5200')

            if success:
                payment_id = 'pay_' + ''.join(
                    random.choices(string.ascii_letters + string.digits, k=16)
                )
                apt.payment_status = 'paid'
                apt.payment_id = payment_id
                apt.status = 'upcoming'
                apt.save()
                return Response({
                    'success': True,
                    'payment_id': payment_id,
                    'message': 'Payment successful! Appointment confirmed.',
                    'appointment': AppointmentSerializer(apt).data
                })
            else:
                apt.payment_status = 'failed'
                apt.save()
                return Response({
                    'success': False,
                    'message': 'Payment declined. Please try a different card.',
                }, status=402)


# ═══════════════════════════════════════════════════════════════════════════════
# RAZORPAY PAYMENT VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

class CreateRazorpayOrderView(APIView):
    """
    Step 1 of Razorpay flow: Create a Razorpay order on the backend.
    Returns order_id and key_id so the frontend can open the checkout widget.
    The Razorpay order amount is taken directly from the doctor's fee (in paise).
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        appointment_id = request.data.get('appointment_id')
        if not appointment_id:
            return Response({'error': 'appointment_id required.'}, status=400)

        try:
            apt = Appointment.objects.get(id=appointment_id, patient=request.user)
        except Appointment.DoesNotExist:
            return Response({'error': 'Appointment not found.'}, status=404)

        if apt.payment_status == 'paid':
            return Response({'error': 'Appointment is already paid.'}, status=400)

        # Convert fee to paise (Razorpay works in lowest currency unit)
        amount_paise = int(float(apt.doctor.fee) * 100)

        try:
            client = razorpay.Client(
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
            )
            order = client.order.create({
                'amount': amount_paise,
                'currency': 'INR',
                'payment_capture': 1,
                'notes': {
                    'appointment_id': str(apt.id),
                    'patient': apt.patient.name,
                    'doctor': apt.doctor.name,
                }
            })
        except Exception as e:
            return Response({'error': f'Razorpay order creation failed: {str(e)}'}, status=500)

        # Store the order_id on the appointment for later verification
        apt.payment_id = order['id']
        apt.save()

        return Response({
            'order_id': order['id'],
            'amount': amount_paise,
            'currency': 'INR',
            'key_id': settings.RAZORPAY_KEY_ID,
            'appointment_id': str(apt.id),
            'doctor_name': apt.doctor.name,
            'patient_name': apt.patient.name,
            'patient_email': apt.patient.email,
            'patient_phone': getattr(apt.patient, 'phone', ''),
        })


class VerifyRazorpayPaymentView(APIView):
    """
    Step 2 of Razorpay flow: Verify signature and confirm payment.
    Called by the frontend after the Razorpay popup reports success.
    Uses HMAC-SHA256 to validate the payment is genuine (not spoofed).
    On success, marks the appointment payment_status = 'paid'.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        appointment_id      = request.data.get('appointment_id')
        razorpay_order_id   = request.data.get('razorpay_order_id')
        razorpay_payment_id = request.data.get('razorpay_payment_id')
        razorpay_signature  = request.data.get('razorpay_signature')

        if not all([appointment_id, razorpay_order_id, razorpay_payment_id, razorpay_signature]):
            return Response({'error': 'Missing required payment fields.'}, status=400)

        try:
            apt = Appointment.objects.get(id=appointment_id, patient=request.user)
        except Appointment.DoesNotExist:
            return Response({'error': 'Appointment not found.'}, status=404)

        # ── Signature verification (HMAC-SHA256) ─────────────────────────────────
        # Razorpay signature = HMAC(secret, order_id + '|' + payment_id)
        expected_signature = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode('utf-8'),
            (razorpay_order_id + '|' + razorpay_payment_id).encode('utf-8'),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(expected_signature, razorpay_signature):
            # Payment signature mismatch — possible tampering
            apt.payment_status = 'failed'
            apt.save()
            return Response({'error': 'Payment verification failed. Possible fraud attempt.'}, status=400)

        # ── Signature valid: confirm the appointment ─────────────────────────────────
        apt.payment_status = 'paid'
        apt.payment_id = razorpay_payment_id
        apt.status = 'upcoming'
        apt.save()

        return Response({
            'success': True,
            'message': 'Payment verified and appointment confirmed!',
            'appointment': AppointmentSerializer(apt).data,
        })


# ═══════════════════════════════════════════════════════════════════════════════
# RAZORPAY QR CODE PAYMENT VIEWS
# ═══════════════════════════════════════════════════════════════════════════════

class CreateRazorpayQRView(APIView):
    """
    Generate a Razorpay UPI QR Code for the appointment fee.

    - Creates a single-use, fixed-amount UPI QR via Razorpay's QR Codes API.
    - Returns the QR image URL so the frontend can display it inline.
    - The QR code expires in 1 hour.
    - qr_id is saved on the appointment so VerifyRazorpayQRPaymentView can poll it.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        appointment_id = request.data.get('appointment_id')
        if not appointment_id:
            return Response({'error': 'appointment_id required.'}, status=400)

        try:
            apt = Appointment.objects.get(id=appointment_id, patient=request.user)
        except Appointment.DoesNotExist:
            return Response({'error': 'Appointment not found.'}, status=404)

        if apt.payment_status == 'paid':
            return Response({'error': 'Appointment is already paid.'}, status=400)

        amount_paise = int(float(apt.doctor.fee) * 100)
        # QR expires in 1 hour from now
        close_by = int(time.time()) + 3600

        try:
            client = razorpay.Client(
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
            )
            qr = client.qrcode.create({
                'type': 'upi_qr',
                'name': f'MediCare – {apt.doctor.name}',
                'usage': 'single_use',
                'fixed_amount': True,
                'payment_amount': amount_paise,
                'description': f'Appointment with {apt.doctor.name} on {apt.appointment_date}',
                'close_by': close_by,
            })
        except Exception as e:
            return Response({'error': f'QR code creation failed: {str(e)}'}, status=500)

        # Store qr_id temporarily so we can poll for payment confirmation
        apt.payment_id = qr['id']
        apt.save()

        return Response({
            'qr_id':    qr['id'],
            'image_url': qr['image_url'],
            'amount':   amount_paise,
            'close_by': close_by,
            'appointment_id': str(apt.id),
        })


class VerifyRazorpayQRPaymentView(APIView):
    """
    Poll Razorpay to check if the UPI QR was paid.

    - Called by the frontend every ~3 seconds after displaying the QR.
    - Fetches all payments captured on the given qr_id.
    - If at least one payment is found and captured, marks the appointment as paid.
    - Returns { paid: true/false } so the frontend can stop polling.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        appointment_id = request.data.get('appointment_id')
        qr_id          = request.data.get('qr_id')

        if not appointment_id or not qr_id:
            return Response({'error': 'appointment_id and qr_id required.'}, status=400)

        try:
            apt = Appointment.objects.get(id=appointment_id, patient=request.user)
        except Appointment.DoesNotExist:
            return Response({'error': 'Appointment not found.'}, status=404)

        # Already confirmed
        if apt.payment_status == 'paid':
            return Response({
                'paid': True,
                'appointment': AppointmentSerializer(apt).data,
            })

        try:
            client = razorpay.Client(
                auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
            )
            payments = client.qrcode.fetchAllPayments(qr_id)
        except Exception as e:
            return Response({'error': f'Could not check QR status: {str(e)}'}, status=500)

        # payments is a dict like { "count": N, "items": [...] }
        items = payments.get('items', [])
        captured = [p for p in items if p.get('status') == 'captured']

        if captured:
            payment = captured[0]
            apt.payment_status = 'paid'
            apt.payment_id     = payment.get('id', qr_id)
            apt.status         = 'upcoming'
            apt.save()
            return Response({
                'paid': True,
                'payment_id': apt.payment_id,
                'appointment': AppointmentSerializer(apt).data,
            })

        return Response({'paid': False})

