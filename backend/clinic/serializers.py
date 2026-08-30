"""
MediCare - Serializers
=======================
Serializers for User, Doctor, Patient, Report, Appointment, and related models.

Key changes:
  - Removed all FileField references (no Django media)
  - Added ReportSerializer for Supabase-stored reports
  - AppointmentSerializer uses computed_status for dynamic status display
  - Uses appointment_date / appointment_time field names
"""
from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Doctor, Patient, Report, Appointment, SlotBlock, DayOff
from datetime import date, time as time_type

User = get_user_model()


# ─── User Serializers ─────────────────────────────────────────────────────────

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'name', 'email', 'phone', 'role', 'is_approved', 'created_at']


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)
    confirm_password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ['name', 'email', 'phone', 'password', 'confirm_password', 'role']

    def validate(self, data):
        if 'email' in data:
            data['email'] = data['email'].lower()
        if data['password'] != data['confirm_password']:
            raise serializers.ValidationError({'confirm_password': 'Passwords do not match.'})
        return data

    def create(self, validated_data):
        validated_data.pop('confirm_password')
        role = validated_data.get('role', 'patient')
        password = validated_data.pop('password')
        # Doctors need admin approval; patients are auto-approved
        is_approved = role != 'doctor'
        user = User.objects.create_user(password=password, is_approved=is_approved, **validated_data)
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField()


# ─── Patient Serializer ──────────────────────────────────────────────────────

class PatientSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source='user.name', read_only=True)
    user_email = serializers.EmailField(source='user.email', read_only=True)

    class Meta:
        model = Patient
        fields = ['id', 'user', 'user_name', 'user_email', 'created_at']


# ─── Doctor Serializers ───────────────────────────────────────────────────────

class DoctorListSerializer(serializers.ModelSerializer):
    """Serializer for doctor listing — includes photo and slot count."""
    photo_display = serializers.SerializerMethodField()
    available_slots_count = serializers.SerializerMethodField()

    class Meta:
        model = Doctor
        fields = [
            'id', 'name', 'specialization', 'location', 'fee', 'rating',
            'photo_display', 'photo_url', 'certificate_url', 'noc_url',
            'work_start', 'work_end', 'patients_per_hour',
            'is_approved', 'available_slots_count'
        ]

    def get_photo_display(self, obj):
        if obj.photo_data:
            request = self.context.get('request')
            path = f'/api/files/doctor/{obj.id}/photo/'
            return request.build_absolute_uri(path) if request else path
        return obj.photo_url or 'https://randomuser.me/api/portraits/lego/1.jpg'

    def get_available_slots_count(self, doctor):
        booked = getattr(doctor, 'booked_count', None)
        if booked is None:
            today = date.today()
            booked = Appointment.objects.filter(
                doctor=doctor, appointment_date__gte=today, status='upcoming'
            ).count()
        from datetime import datetime
        today = date.today()
        start = doctor.work_start
        end = doctor.work_end
        hours = (datetime.combine(today, end) - datetime.combine(today, start)).seconds // 3600
        max_slots = doctor.patients_per_hour * hours * 30
        return max(0, max_slots - booked)


class DoctorDetailSerializer(serializers.ModelSerializer):
    """Full doctor details including all Supabase URLs."""
    photo_display = serializers.ReadOnlyField()

    class Meta:
        model = Doctor
        fields = '__all__'


class DoctorCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Doctor
        fields = [
            'name', 'specialization', 'location', 'fee',
            'work_start', 'work_end', 'patients_per_hour',
            'photo_url', 'certificate_url', 'noc_url', 'rating'
        ]


class DoctorScheduleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Doctor
        fields = ['work_start', 'work_end', 'patients_per_hour']


# ─── Report Serializer ────────────────────────────────────────────────────────

class ReportSerializer(serializers.ModelSerializer):
    """
    Serializer for patient reports - includes file-serving URL.
    """
    patient_name = serializers.CharField(source='patient.name', read_only=True)
    patient_email = serializers.EmailField(source='patient.email', read_only=True)
    doctor_name = serializers.CharField(source='doctor.name', read_only=True)
    doctor_specialization = serializers.CharField(source='doctor.specialization', read_only=True)
    file_serving_url = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = [
            'id', 'patient', 'patient_name', 'patient_email',
            'doctor', 'doctor_name', 'doctor_specialization',
            'file_url', 'file_serving_url', 'file_name',
            'description', 'uploaded_at'
        ]
        read_only_fields = ['id', 'patient', 'uploaded_at']

    def get_file_serving_url(self, obj):
        if obj.file_data:
            request = self.context.get('request')
            path = f'/api/files/report/{obj.id}/'
            return request.build_absolute_uri(path) if request else path
        return obj.file_url or None


# ─── Appointment Serializer ──────────────────────────────────────────────────

class AppointmentSerializer(serializers.ModelSerializer):
    """
    Appointment serializer with dynamic status.
    Uses computed_status to reflect real-time upcoming/completed state.
    """
    doctor_name = serializers.CharField(source='doctor.name', read_only=True)
    doctor_specialization = serializers.CharField(
        source='doctor.specialization', read_only=True
    )
    doctor_photo = serializers.SerializerMethodField()
    doctor_fee = serializers.DecimalField(
        source='doctor.fee', max_digits=10, decimal_places=2, read_only=True
    )
    patient_name = serializers.CharField(source='patient.name', read_only=True)
    patient_email = serializers.EmailField(source='patient.email', read_only=True)
    patient_phone = serializers.CharField(source='patient.phone', read_only=True)

    # Dynamic status field
    computed_status = serializers.ReadOnlyField()
    # Report file URL and name (from linked Report object)
    report_file_url = serializers.SerializerMethodField()
    report_file_name = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            'id', 'doctor', 'doctor_name', 'doctor_specialization',
            'doctor_photo', 'doctor_fee',
            'patient', 'patient_name', 'patient_email', 'patient_phone',
            'appointment_date', 'appointment_time',
            'status', 'computed_status',
            'payment_status', 'payment_id',
            'medical_history', 'notes', 'is_offline',
            'report', 'report_file_url', 'report_file_name',
            'created_at'
        ]
        read_only_fields = [
            'patient', 'status', 'computed_status',
            'payment_status', 'payment_id', 'id', 'created_at'
        ]

    def get_doctor_photo(self, obj):
        if obj.doctor.photo_data:
            request = self.context.get('request')
            path = f'/api/files/doctor/{obj.doctor.id}/photo/'
            return request.build_absolute_uri(path) if request else path
        return obj.doctor.photo_url or 'https://randomuser.me/api/portraits/lego/1.jpg'

    def get_report_file_url(self, obj):
        if obj.report and obj.report.file_data:
            request = self.context.get('request')
            path = f'/api/files/report/{obj.report.id}/'
            return request.build_absolute_uri(path) if request else path
        return None

    def get_report_file_name(self, obj):
        if obj.report:
            return obj.report.file_name
        return None

    def validate(self, data):
        doctor = data.get('doctor')
        apt_date = data.get('appointment_date')
        apt_time = data.get('appointment_time')

        if not doctor or not apt_date or not apt_time:
            return data

        # Check day off
        if DayOff.objects.filter(doctor=doctor, date=apt_date).exists():
            raise serializers.ValidationError(
                'Doctor is not available on this day (day off).'
            )

        # Check slot not already booked
        if Appointment.objects.filter(
            doctor=doctor, appointment_date=apt_date, appointment_time=apt_time
        ).exclude(status='cancelled').exists():
            raise serializers.ValidationError('This time slot is already booked.')

        # Check slot not manually blocked
        if SlotBlock.objects.filter(
            doctor=doctor, date=apt_date, time=apt_time
        ).exists():
            raise serializers.ValidationError('This slot is blocked by the doctor.')

        # Check date not in past
        from datetime import datetime as dt
        slot_dt = dt.combine(apt_date, apt_time)
        if slot_dt < dt.now():
            raise serializers.ValidationError('Cannot book a past time slot.')

        return data


class BookAppointmentSerializer(serializers.Serializer):
    doctor_id = serializers.UUIDField()
    date = serializers.DateField()
    time = serializers.TimeField()
    medical_history = serializers.CharField(required=False, allow_blank=True)


# ─── Slot Management Serializers ──────────────────────────────────────────────

class SlotBlockSerializer(serializers.ModelSerializer):
    class Meta:
        model = SlotBlock
        fields = ['id', 'doctor', 'date', 'time', 'reason', 'created_at']
        read_only_fields = ['doctor', 'id', 'created_at']


class DayOffSerializer(serializers.ModelSerializer):
    class Meta:
        model = DayOff
        fields = ['id', 'doctor', 'date', 'reason', 'created_at']
        read_only_fields = ['doctor', 'id', 'created_at']


# ─── Payment Serializer ──────────────────────────────────────────────────────

class MockPaymentSerializer(serializers.Serializer):
    appointment_id = serializers.UUIDField()
    card_number = serializers.CharField(min_length=16, max_length=19)
    expiry = serializers.CharField(max_length=5)
    cvv = serializers.CharField(min_length=3, max_length=4)
    card_holder = serializers.CharField()
