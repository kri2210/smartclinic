# Generated migration: 0002_supabase_storage_refactor
# Migrates from local FileField storage to Supabase Storage URL fields.
# Changes:
#   - Doctor: removes photo/certificate/noc FileFields, adds *_url URLFields
#   - Appointment: removes medical_report FileField, renames date→appointment_date, time→appointment_time
#   - New: Patient model, Report model

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):

    dependencies = [
        ('clinic', '0001_initial'),
    ]

    operations = [

        # ── 1. Doctor: remove old FileFields ─────────────────────────────────
        migrations.RemoveField(
            model_name='doctor',
            name='photo',
        ),
        migrations.RemoveField(
            model_name='doctor',
            name='certificate',
        ),
        migrations.RemoveField(
            model_name='doctor',
            name='noc',
        ),

        # ── 2. Doctor: add Supabase URL fields ────────────────────────────────
        migrations.AlterField(
            model_name='doctor',
            name='photo_url',
            field=models.URLField(
                blank=True, null=True, max_length=1000,
                help_text="Supabase signed URL for doctor's profile photo"
            ),
        ),
        migrations.AddField(
            model_name='doctor',
            name='certificate_url',
            field=models.URLField(
                blank=True, null=True, max_length=1000,
                help_text='Supabase signed URL for medical certificate'
            ),
        ),
        migrations.AddField(
            model_name='doctor',
            name='noc_url',
            field=models.URLField(
                blank=True, null=True, max_length=1000,
                help_text='Supabase signed URL for NOC document'
            ),
        ),

        # ── 3. Appointment: remove old FileField ──────────────────────────────
        migrations.RemoveField(
            model_name='appointment',
            name='medical_report',
        ),

        # ── 4. Appointment: rename date → appointment_date ────────────────────
        migrations.RenameField(
            model_name='appointment',
            old_name='date',
            new_name='appointment_date',
        ),

        # ── 5. Appointment: rename time → appointment_time ────────────────────
        migrations.RenameField(
            model_name='appointment',
            old_name='time',
            new_name='appointment_time',
        ),

        # ── 6. Appointment: update unique_together constraint ─────────────────
        migrations.AlterUniqueTogether(
            name='appointment',
            unique_together={('doctor', 'appointment_date', 'appointment_time')},
        ),

        # ── 7. Appointment: update ordering meta ──────────────────────────────
        migrations.AlterModelOptions(
            name='appointment',
            options={
                'db_table': 'clinic_appointment',
                'ordering': ['-appointment_date', '-appointment_time'],
            },
        ),

        # ── 8. Create Patient model ───────────────────────────────────────────
        migrations.CreateModel(
            name='Patient',
            fields=[
                ('id', models.UUIDField(
                    default=uuid.uuid4, editable=False,
                    primary_key=True, serialize=False
                )),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('user', models.OneToOneField(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='patient_profile',
                    to=settings.AUTH_USER_MODEL
                )),
            ],
            options={
                'db_table': 'clinic_patient',
            },
        ),

        # ── 9. Create Report model ────────────────────────────────────────────
        migrations.CreateModel(
            name='Report',
            fields=[
                ('id', models.UUIDField(
                    default=uuid.uuid4, editable=False,
                    primary_key=True, serialize=False
                )),
                ('file_url', models.URLField(
                    max_length=1000,
                    help_text='Supabase signed URL for the uploaded report file'
                )),
                ('description', models.CharField(
                    blank=True, default='', max_length=500,
                    help_text='Optional description of the report'
                )),
                ('uploaded_at', models.DateTimeField(auto_now_add=True)),
                ('patient', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='patient_reports',
                    to=settings.AUTH_USER_MODEL,
                    help_text='The patient who this report belongs to'
                )),
                ('doctor', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='doctor_reports',
                    to='clinic.doctor',
                    help_text='The doctor this report is shared with'
                )),
            ],
            options={
                'db_table': 'clinic_report',
                'ordering': ['-uploaded_at'],
            },
        ),
    ]
