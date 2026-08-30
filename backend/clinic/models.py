"""
MediCare - Clinic Models
========================
Models: User, Patient, Doctor, Report, Appointment, SlotBlock, DayOff

Key Design Decisions:
  - All file storage uses Supabase Storage (no Django media folder).
  - File URLs are stored as URLFields in the database.
  - Appointment status is dynamically computed based on current datetime.
  - Doctor registration requires admin approval (is_approved=False by default).
"""
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.utils import timezone
from datetime import datetime
import uuid


# ─── Custom User Manager ──────────────────────────────────────────────────────
class UserManager(BaseUserManager):
    """Custom manager for the User model (email-based auth)."""

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email is required')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('role', 'admin')
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_approved', True)
        return self.create_user(email, password, **extra_fields)


# ─── User Model ───────────────────────────────────────────────────────────────
class User(AbstractBaseUser, PermissionsMixin):
    """
    Custom User model supporting three roles: Admin, Doctor, Patient.
    Uses email as the login identifier.
    """
    ROLES = [
        ('admin', 'Admin'),
        ('doctor', 'Doctor'),
        ('patient', 'Patient'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=20, blank=True, null=True)
    role = models.CharField(max_length=20, choices=ROLES, default='patient')
    is_approved = models.BooleanField(default=True)   # doctors start with False
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    class Meta:
        db_table = 'clinic_user'

    def __str__(self):
        return f'{self.name} ({self.role})'


# ─── Patient Model ────────────────────────────────────────────────────────────
class Patient(models.Model):
    """
    Patient profile linked to a User with role='patient'.
    Currently lightweight — extend as needed for medical history, etc.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='patient_profile'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'clinic_patient'

    def __str__(self):
        return f'Patient: {self.user.name}'


# ─── Doctor Model ─────────────────────────────────────────────────────────────
class Doctor(models.Model):
    """
    Doctor profile with Supabase Storage URLs for documents.

    File storage strategy:
      - photo_url:       Doctor's profile photo (Supabase: doctor-docs/photos/)
      - certificate_url: Medical certificate   (Supabase: doctor-docs/certificates/)
      - noc_url:         NOC document           (Supabase: doctor-docs/noc/)
      - All URLs are signed URLs for private bucket access.

    Approval workflow:
      - is_approved defaults to False on registration.
      - Admin reviews documents via clickable links and approves.
    """
    SPECIALTIES = [
        ('Cardiologist', 'Cardiologist'),
        ('Dentist', 'Dentist'),
        ('General Physician', 'General Physician'),
        ('Pediatrician', 'Pediatrician'),
        ('Dermatologist', 'Dermatologist'),
        ('Neurologist', 'Neurologist'),
        ('Orthopedic', 'Orthopedic'),
        ('Psychiatrist', 'Psychiatrist'),
        ('Gynecologist', 'Gynecologist'),
        ('Ophthalmologist', 'Ophthalmologist'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name='doctor_profile',
        null=True, blank=True
    )
    name = models.CharField(max_length=200)
    specialization = models.CharField(max_length=100, choices=SPECIALTIES)
    location = models.CharField(max_length=300, blank=True)
    fee = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    rating = models.FloatField(default=4.5)

    # ── Legacy URL fields ─────────────────────────────────────────────────────
    photo_url = models.URLField(max_length=1000, blank=True, null=True)
    certificate_url = models.URLField(max_length=1000, blank=True, null=True)
    noc_url = models.URLField(max_length=1000, blank=True, null=True)

    # ── File Data (base64 stored in Supabase PostgreSQL) ─────────────────────
    photo_data = models.TextField(blank=True, null=True)
    photo_filename = models.CharField(max_length=255, blank=True, null=True)
    photo_content_type = models.CharField(max_length=100, blank=True, null=True)
    certificate_data = models.TextField(blank=True, null=True)
    certificate_filename = models.CharField(max_length=255, blank=True, null=True)
    certificate_content_type = models.CharField(max_length=100, blank=True, null=True)
    noc_data = models.TextField(blank=True, null=True)
    noc_filename = models.CharField(max_length=255, blank=True, null=True)
    noc_content_type = models.CharField(max_length=100, blank=True, null=True)

    # ── Schedule ──────────────────────────────────────────────────────────────
    work_start = models.TimeField(default='09:00')
    work_end = models.TimeField(default='17:00')
    patients_per_hour = models.IntegerField(default=4)

    # ── Status ────────────────────────────────────────────────────────────────
    is_approved = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'clinic_doctor'
        ordering = ['-rating']

    def __str__(self):
        return f'Dr. {self.name} ({self.specialization})'

    @property
    def photo_display(self):
        if self.photo_data:
            return f'/api/files/doctor/{self.id}/photo/'
        return self.photo_url or 'https://randomuser.me/api/portraits/lego/1.jpg'


# ─── Report Model ─────────────────────────────────────────────────────────────
class Report(models.Model):
    """Patient medical report stored as base64 in Supabase PostgreSQL."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='patient_reports')
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name='doctor_reports')
    file_url = models.URLField(max_length=1000, blank=True, null=True)
    file_data = models.TextField(blank=True, null=True)
    file_name = models.CharField(max_length=255, blank=True, null=True)
    file_content_type = models.CharField(max_length=100, blank=True, null=True)
    description = models.CharField(max_length=500, blank=True, default='')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'clinic_report'
        ordering = ['-uploaded_at']

    def __str__(self):
        return f'Report: {self.patient.name} → Dr. {self.doctor.name} ({self.uploaded_at.date()})'


# ─── Appointment Model ────────────────────────────────────────────────────────
class Appointment(models.Model):
    """
    Appointment model with dynamic status computation.

    Status Logic (IMPORTANT):
      - The `status` field in the DB is a stored value, but the *effective*
        status is computed dynamically:
          • If current datetime < appointment datetime → "upcoming"
          • If current datetime >= appointment datetime → "completed"
          • "cancelled" status is always manual and overrides the auto-logic.

      - The `computed_status` property handles this automatically.
      - Views auto-update stale records on read for consistency.
    """
    STATUS_CHOICES = [
        ('upcoming', 'Upcoming'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    PAYMENT_CHOICES = [
        ('pending', 'Pending'),
        ('paid', 'Paid'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='patient_appointments'
    )
    doctor = models.ForeignKey(
        Doctor, on_delete=models.CASCADE, related_name='doctor_appointments'
    )
    # Separate date and time fields for flexible querying
    appointment_date = models.DateField()
    appointment_time = models.TimeField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='upcoming')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='pending')
    payment_id = models.CharField(max_length=200, blank=True, null=True)
    medical_history = models.TextField(blank=True, null=True)
    notes = models.TextField(blank=True, null=True)
    is_offline = models.BooleanField(default=False)
    report = models.ForeignKey('Report', on_delete=models.SET_NULL, null=True, blank=True, related_name='appointments')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'clinic_appointment'
        ordering = ['-appointment_date', '-appointment_time']
        indexes = [
            models.Index(fields=['doctor', 'appointment_date', 'status']),
            models.Index(fields=['patient', 'status', '-appointment_date']),
            models.Index(fields=['status', 'appointment_date']),
        ]
        unique_together = ('doctor', 'appointment_date', 'appointment_time')

    def __str__(self):
        return (
            f'{self.patient.name} → Dr. {self.doctor.name} '
            f'on {self.appointment_date} {self.appointment_time}'
        )

    @property
    def appointment_datetime(self):
        """
        Combine date + time into a timezone-aware datetime object.
        Used for dynamic status comparison.
        """
        naive_dt = datetime.combine(self.appointment_date, self.appointment_time)
        return timezone.make_aware(naive_dt, timezone.get_current_timezone())

    @property
    def computed_status(self):
        """
        Dynamically compute the appointment status based on current time.

        Logic:
          1. If manually cancelled → return "cancelled" (no override)
          2. If current time >= appointment datetime → "completed"
          3. Otherwise → "upcoming"

        This ensures the frontend always shows the correct status
        without relying on cron jobs or manual updates.
        """
        if self.status == 'cancelled':
            return 'cancelled'

        now = timezone.now()
        if now >= self.appointment_datetime:
            return 'completed'
        return 'upcoming'

    def sync_status(self):
        """
        Persist the computed status to the database if it has changed.
        Called during view access to keep the DB consistent.
        """
        new_status = self.computed_status
        if self.status != new_status and self.status != 'cancelled':
            self.status = new_status
            self.save(update_fields=['status', 'updated_at'])

    # ── Queryset helpers (classmethod) ────────────────────────────────────────
    @classmethod
    def get_upcoming(cls, **filters):
        """
        Return appointments that are in the future (upcoming).
        Combines date + time for accurate timezone-aware comparison.
        """
        now = timezone.now()
        today = now.date()
        current_time = now.time()

        # Future dates OR today with future time, excluding cancelled
        return cls.objects.filter(
            **filters
        ).exclude(
            status='cancelled'
        ).filter(
            models.Q(appointment_date__gt=today) |
            models.Q(appointment_date=today, appointment_time__gt=current_time)
        ).order_by('appointment_date', 'appointment_time')

    @classmethod
    def get_completed(cls, **filters):
        """
        Return appointments that are in the past (completed).
        Combines date + time for accurate timezone-aware comparison.
        """
        now = timezone.now()
        today = now.date()
        current_time = now.time()

        # Past dates OR today with past/equal time, excluding cancelled
        return cls.objects.filter(
            **filters
        ).exclude(
            status='cancelled'
        ).filter(
            models.Q(appointment_date__lt=today) |
            models.Q(appointment_date=today, appointment_time__lte=current_time)
        ).order_by('-appointment_date', '-appointment_time')

    @classmethod
    def auto_update_statuses(cls, **filters):
        """
        Batch-update all stale "upcoming" appointments to "completed"
        where the appointment datetime has passed.
        Called on view access for consistency.
        """
        now = timezone.now()
        today = now.date()
        current_time = now.time()

        stale = cls.objects.filter(
            status='upcoming', **filters
        ).filter(
            models.Q(appointment_date__lt=today) |
            models.Q(appointment_date=today, appointment_time__lte=current_time)
        )
        count = stale.update(status='completed')
        return count


# ─── Slot Block Model (doctor blocks a slot manually) ─────────────────────────
class SlotBlock(models.Model):
    """Doctor manually blocks a specific date+time slot (offline walk-in)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(
        Doctor, on_delete=models.CASCADE, related_name='blocked_slots'
    )
    date = models.DateField()
    time = models.TimeField()
    reason = models.CharField(max_length=200, blank=True, default='Blocked by doctor')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'clinic_slotblock'
        unique_together = ('doctor', 'date', 'time')

    def __str__(self):
        return f'Blocked: Dr. {self.doctor.name} - {self.date} {self.time}'


# ─── Day Off Model ────────────────────────────────────────────────────────────
class DayOff(models.Model):
    """Doctor marks an entire day as unavailable."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(
        Doctor, on_delete=models.CASCADE, related_name='days_off'
    )
    date = models.DateField()
    reason = models.CharField(max_length=200, blank=True, default='Day off')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'clinic_dayoff'
        unique_together = ('doctor', 'date')

    def __str__(self):
        return f'Day Off: Dr. {self.doctor.name} - {self.date}'
