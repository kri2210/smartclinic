"""
MediCare - Django Admin Configuration
=======================================
Customized admin with:
  - Clickable document links (photo, certificate, NOC) for Doctor model
  - Doctor approval workflow
  - Dynamic appointment status display
  - Report management
"""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html
from .models import User, Patient, Doctor, Report, Appointment, SlotBlock, DayOff


# ═══════════════════════════════════════════════════════════════════════════════
# USER ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ['name', 'email', 'role', 'is_approved', 'is_active', 'created_at']
    list_filter = ['role', 'is_approved', 'is_active']
    search_fields = ['name', 'email']
    ordering = ['-created_at']
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('Personal', {'fields': ('name', 'phone', 'role')}),
        ('Status', {'fields': ('is_approved', 'is_active', 'is_staff', 'is_superuser')}),
        ('Permissions', {'fields': ('groups', 'user_permissions')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'name', 'role', 'password1', 'password2'),
        }),
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PATIENT ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ['user', 'get_email', 'created_at']
    search_fields = ['user__name', 'user__email']
    ordering = ['-created_at']

    @admin.display(description='Email')
    def get_email(self, obj):
        return obj.user.email


# ═══════════════════════════════════════════════════════════════════════════════
# DOCTOR ADMIN — with clickable document links & approval workflow
# ═══════════════════════════════════════════════════════════════════════════════

@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    """
    Admin configuration for Doctor model:
      - list_display shows user and is_approved status
      - Clickable links to view photo, certificate, NOC (Supabase URLs)
      - Admin can approve doctors by toggling is_approved
    """
    list_display = [
        'name', 'user', 'specialization', 'location', 'fee',
        'rating', 'is_approved', 'is_active',
        'photo_link', 'certificate_link', 'noc_link'
    ]
    list_filter = ['specialization', 'is_approved', 'is_active']
    search_fields = ['name', 'location', 'user__email']
    list_editable = ['is_approved', 'is_active']
    ordering = ['-created_at']
    readonly_fields = [
        'photo_preview', 'photo_link', 'certificate_link', 'noc_link',
        'created_at', 'updated_at'
    ]

    fieldsets = (
        ('Basic Info', {
            'fields': ('user', 'name', 'specialization', 'location', 'fee', 'rating')
        }),
        ('Documents (Supabase Storage)', {
            'description': 'Click the links below to view uploaded documents.',
            'fields': (
                'photo_url', 'photo_preview',
                'certificate_url', 'certificate_link',
                'noc_url', 'noc_link',
            )
        }),
        ('Schedule', {
            'fields': ('work_start', 'work_end', 'patients_per_hour')
        }),
        ('Approval Status', {
            'description': (
                'Set is_approved to True to allow this doctor to log in '
                'and accept patients.'
            ),
            'fields': ('is_approved', 'is_active')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    # ── Clickable document links (rendered as HTML in admin) ──────────────────

    @admin.display(description='📷 Photo')
    def photo_link(self, obj):
        """Render doctor photo URL as a clickable link in the admin list."""
        if obj.photo_url:
            return format_html(
                '<a href="{}" target="_blank" rel="noopener" '
                'style="color: #007bff; text-decoration: underline;">View Photo</a>',
                obj.photo_url
            )
        return format_html('<span style="color: #999;">—</span>')

    @admin.display(description='📷 Photo Preview')
    def photo_preview(self, obj):
        """Render a thumbnail preview of the doctor's photo in detail view."""
        if obj.photo_url:
            return format_html(
                '<div>'
                '<a href="{url}" target="_blank" rel="noopener">'
                '<img src="{url}" style="max-width: 200px; max-height: 200px; '
                'border-radius: 8px; border: 1px solid #ddd;" />'
                '</a>'
                '<br/><a href="{url}" target="_blank" '
                'style="color: #007bff;">Open Full Size</a>'
                '</div>',
                url=obj.photo_url
            )
        return format_html('<span style="color: #999;">No photo uploaded</span>')

    @admin.display(description='📄 Certificate')
    def certificate_link(self, obj):
        """Render certificate URL as a clickable link."""
        if obj.certificate_url:
            return format_html(
                '<a href="{}" target="_blank" rel="noopener" '
                'style="color: #28a745; text-decoration: underline;">View Certificate</a>',
                obj.certificate_url
            )
        return format_html('<span style="color: #999;">—</span>')

    @admin.display(description='📋 NOC')
    def noc_link(self, obj):
        """Render NOC URL as a clickable link."""
        if obj.noc_url:
            return format_html(
                '<a href="{}" target="_blank" rel="noopener" '
                'style="color: #dc3545; text-decoration: underline;">View NOC</a>',
                obj.noc_url
            )
        return format_html('<span style="color: #999;">—</span>')

    # ── Custom action: bulk approve doctors ───────────────────────────────────

    actions = ['approve_doctors', 'reject_doctors']

    @admin.action(description='✅ Approve selected doctors')
    def approve_doctors(self, request, queryset):
        """Bulk approve selected doctors."""
        count = 0
        for doctor in queryset.filter(is_approved=False):
            doctor.is_approved = True
            doctor.save()
            if doctor.user:
                doctor.user.is_approved = True
                doctor.user.save()
            count += 1
        self.message_user(request, f'{count} doctor(s) approved successfully.')

    @admin.action(description='❌ Reject selected doctors')
    def reject_doctors(self, request, queryset):
        """Bulk reject (delete) selected doctors."""
        count = 0
        for doctor in queryset.filter(is_approved=False):
            user = doctor.user
            doctor.delete()
            if user:
                user.delete()
            count += 1
        self.message_user(request, f'{count} doctor(s) rejected and removed.')


# ═══════════════════════════════════════════════════════════════════════════════
# REPORT ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """Admin view for patient reports with clickable Supabase URLs."""
    list_display = [
        'patient', 'doctor', 'description', 'report_link', 'uploaded_at'
    ]
    list_filter = ['uploaded_at', 'doctor']
    search_fields = ['patient__name', 'doctor__name', 'description']
    ordering = ['-uploaded_at']
    readonly_fields = ['report_link', 'uploaded_at']

    fieldsets = (
        ('Report Details', {
            'fields': ('patient', 'doctor', 'description')
        }),
        ('File (Supabase Storage)', {
            'fields': ('file_url', 'report_link')
        }),
        ('Timestamps', {
            'fields': ('uploaded_at',),
            'classes': ('collapse',),
        }),
    )

    @admin.display(description='📎 Report File')
    def report_link(self, obj):
        """Render report file URL as a clickable link."""
        if obj.file_url:
            return format_html(
                '<a href="{}" target="_blank" rel="noopener" '
                'style="color: #007bff; text-decoration: underline;">'
                '📎 Open Report</a>',
                obj.file_url
            )
        return format_html('<span style="color: #999;">No file</span>')


# ═══════════════════════════════════════════════════════════════════════════════
# APPOINTMENT ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    """
    Appointment admin with dynamic status display.
    Shows computed_status alongside the stored status.
    """
    list_display = [
        'patient', 'doctor', 'appointment_date', 'appointment_time',
        'dynamic_status', 'payment_status', 'is_offline'
    ]
    list_filter = ['status', 'payment_status', 'is_offline', 'appointment_date']
    search_fields = ['patient__name', 'doctor__name']
    ordering = ['-appointment_date', '-appointment_time']
    date_hierarchy = 'appointment_date'
    list_editable = ['payment_status']
    readonly_fields = ['dynamic_status', 'created_at', 'updated_at']

    fieldsets = (
        ('Appointment', {
            'fields': (
                'patient', 'doctor',
                'appointment_date', 'appointment_time',
                'status', 'dynamic_status',
            )
        }),
        ('Payment', {
            'fields': ('payment_status', 'payment_id')
        }),
        ('Details', {
            'fields': ('medical_history', 'notes', 'is_offline')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',),
        }),
    )

    @admin.display(description='🔄 Live Status')
    def dynamic_status(self, obj):
        """
        Show the dynamically computed status based on current datetime.
        Color-coded for visual clarity.
        """
        computed = obj.computed_status
        colors = {
            'upcoming': '#28a745',   # green
            'completed': '#6c757d',  # grey
            'cancelled': '#dc3545',  # red
        }
        color = colors.get(computed, '#000')
        return format_html(
            '<span style="color: {}; font-weight: bold; '
            'padding: 3px 8px; border-radius: 4px; '
            'background-color: {}22;">{}</span>',
            color, color, computed.upper()
        )


# ═══════════════════════════════════════════════════════════════════════════════
# SLOT BLOCK & DAY OFF ADMIN
# ═══════════════════════════════════════════════════════════════════════════════

@admin.register(SlotBlock)
class SlotBlockAdmin(admin.ModelAdmin):
    list_display = ['doctor', 'date', 'time', 'reason', 'created_at']
    list_filter = ['date']
    search_fields = ['doctor__name']
    ordering = ['-date', '-time']


@admin.register(DayOff)
class DayOffAdmin(admin.ModelAdmin):
    list_display = ['doctor', 'date', 'reason', 'created_at']
    list_filter = ['date']
    search_fields = ['doctor__name']
    ordering = ['-date']
