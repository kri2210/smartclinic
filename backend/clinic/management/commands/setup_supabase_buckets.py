"""
Management command: setup_supabase_buckets
==========================================
Creates the required Supabase Storage buckets if they don't exist.

Usage:
    python manage.py setup_supabase_buckets

Buckets created:
  - "reports"     → Private bucket for patient medical reports
  - "doctor-docs" → Private bucket for doctor photos, certificates, NOC

Run this ONCE after setting up your Supabase project and adding
SUPABASE_URL + SUPABASE_SERVICE_KEY to your .env file.
"""
from django.core.management.base import BaseCommand
from django.conf import settings


BUCKETS = [
    {
        'name': 'reports',
        'public': False,          # Private — access via signed URLs only
        'description': 'Patient medical reports',
        'allowed_mime_types': [   # Optional MIME type whitelist
            'application/pdf',
            'image/jpeg', 'image/png', 'image/webp',
            'application/msword',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        ],
    },
    {
        'name': 'doctor-docs',
        'public': False,          # Private — access via signed URLs only
        'description': 'Doctor profile photos, certificates, and NOC documents',
        'allowed_mime_types': [
            'image/jpeg', 'image/png', 'image/webp', 'image/gif',
            'application/pdf',
        ],
    },
]


class Command(BaseCommand):
    help = 'Create required Supabase Storage buckets for the clinic app'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Re-attempt creation even if bucket might exist',
        )

    def handle(self, *args, **options):
        self.stdout.write(self.style.HTTP_INFO(
            '\n🪣  Setting up Supabase Storage buckets...\n'
        ))

        # ── Validate credentials ──────────────────────────────────────────────
        url = getattr(settings, 'SUPABASE_URL', '')
        key = getattr(settings, 'SUPABASE_SERVICE_KEY', '')

        if not url or not key:
            self.stderr.write(self.style.ERROR(
                '❌  SUPABASE_URL and SUPABASE_SERVICE_KEY are not set in .env\n'
                '    Please add them and re-run this command.'
            ))
            return

        self.stdout.write(f'   Supabase URL: {url}')
        self.stdout.write(f'   Service Key:  {key[:12]}...  (hidden for security)\n')

        # ── Initialize client ─────────────────────────────────────────────────
        try:
            from supabase import create_client
            client = create_client(url, key)
        except Exception as e:
            self.stderr.write(self.style.ERROR(f'❌  Failed to connect to Supabase: {e}'))
            return

        # ── Create each bucket ────────────────────────────────────────────────
        for bucket_config in BUCKETS:
            bucket_name = bucket_config['name']
            is_public = bucket_config['public']
            description = bucket_config['description']

            self.stdout.write(f'   Creating bucket: "{bucket_name}" ({description})...')

            try:
                # Check if bucket already exists
                existing = client.storage.list_buckets()
                existing_names = [b.name for b in existing] if existing else []

                if bucket_name in existing_names and not options['force']:
                    self.stdout.write(self.style.WARNING(
                        f'   ⚠️  Bucket "{bucket_name}" already exists — skipping.'
                    ))
                    continue

                # Create the bucket
                client.storage.create_bucket(
                    id=bucket_name,
                    options={
                        'public': is_public,
                        'allowed_mime_types': bucket_config.get('allowed_mime_types', None),
                        'file_size_limit': 52428800,  # 50 MB limit
                    }
                )
                self.stdout.write(self.style.SUCCESS(
                    f'   ✅  Bucket "{bucket_name}" created successfully '
                    f'({"public" if is_public else "private"})'
                ))

            except Exception as e:
                error_str = str(e).lower()
                if 'already exists' in error_str or 'duplicate' in error_str:
                    self.stdout.write(self.style.WARNING(
                        f'   ⚠️  Bucket "{bucket_name}" already exists — skipping.'
                    ))
                else:
                    self.stderr.write(self.style.ERROR(
                        f'   ❌  Failed to create bucket "{bucket_name}": {e}'
                    ))

        # ── Set up bucket policies (Row Level Security) ───────────────────────
        self.stdout.write('\n')
        self.stdout.write(self.style.WARNING(
            '⚠️  IMPORTANT: Bucket Access Policies\n'
            '   Both buckets are set to PRIVATE.\n'
            '   Files are accessed via signed URLs (1-year expiry by default).\n\n'
            '   In Supabase Dashboard → Storage → Policies, optionally configure:\n'
            '   - "reports" bucket: Authenticated users can upload/read their own files\n'
            '   - "doctor-docs" bucket: Authenticated users can upload; admins can read all\n'
        ))

        self.stdout.write(self.style.SUCCESS(
            '🎉  Supabase Storage setup complete!\n'
            '    Buckets: "reports", "doctor-docs"\n'
        ))
