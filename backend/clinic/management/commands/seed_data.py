"""
Seed command: python manage.py seed_data
Creates admin user + 10 sample doctors
"""
import sys
from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from clinic.models import Doctor
from datetime import time

User = get_user_model()

DOCTORS_DATA = [
    {'email': 'doctor1@medicare.com', 'name': 'Dr. Sarah Johnson', 'specialization': 'Cardiologist', 'location': 'New York, NY', 'fee': 150, 'rating': 4.8, 'photo_url': 'https://randomuser.me/api/portraits/women/44.jpg', 'work_start': time(9, 0), 'work_end': time(17, 0), 'patients_per_hour': 4},
    {'email': 'doctor2@medicare.com', 'name': 'Dr. Michael Chen', 'specialization': 'Dentist', 'location': 'Los Angeles, CA', 'fee': 120, 'rating': 4.6, 'photo_url': 'https://randomuser.me/api/portraits/men/32.jpg', 'work_start': time(10, 0), 'work_end': time(18, 0), 'patients_per_hour': 3},
    {'email': 'doctor3@medicare.com', 'name': 'Dr. Emily Martinez', 'specialization': 'General Physician', 'location': 'Chicago, IL', 'fee': 100, 'rating': 4.9, 'photo_url': 'https://randomuser.me/api/portraits/women/65.jpg', 'work_start': time(8, 0), 'work_end': time(16, 0), 'patients_per_hour': 5},
    {'email': 'doctor4@medicare.com', 'name': 'Dr. James Wilson', 'specialization': 'Pediatrician', 'location': 'Houston, TX', 'fee': 130, 'rating': 4.7, 'photo_url': 'https://randomuser.me/api/portraits/men/46.jpg', 'work_start': time(9, 0), 'work_end': time(17, 0), 'patients_per_hour': 4},
    {'email': 'doctor5@medicare.com', 'name': 'Dr. Lisa Anderson', 'specialization': 'Dermatologist', 'location': 'Miami, FL', 'fee': 140, 'rating': 4.5, 'photo_url': 'https://randomuser.me/api/portraits/women/28.jpg', 'work_start': time(10, 0), 'work_end': time(18, 0), 'patients_per_hour': 3},
    {'email': 'doctor6@medicare.com', 'name': 'Dr. David Brown', 'specialization': 'Cardiologist', 'location': 'Boston, MA', 'fee': 160, 'rating': 4.8, 'photo_url': 'https://randomuser.me/api/portraits/men/52.jpg', 'work_start': time(8, 0), 'work_end': time(16, 0), 'patients_per_hour': 4},
    {'email': 'doctor7@medicare.com', 'name': 'Dr. Jennifer Lee', 'specialization': 'Dentist', 'location': 'Seattle, WA', 'fee': 125, 'rating': 4.7, 'photo_url': 'https://randomuser.me/api/portraits/women/72.jpg', 'work_start': time(9, 0), 'work_end': time(17, 0), 'patients_per_hour': 3},
    {'email': 'doctor8@medicare.com', 'name': 'Dr. Robert Taylor', 'specialization': 'General Physician', 'location': 'Denver, CO', 'fee': 110, 'rating': 4.6, 'photo_url': 'https://randomuser.me/api/portraits/men/67.jpg', 'work_start': time(8, 0), 'work_end': time(16, 0), 'patients_per_hour': 5},
    {'email': 'doctor9@medicare.com', 'name': 'Dr. Maria Garcia', 'specialization': 'Pediatrician', 'location': 'Phoenix, AZ', 'fee': 135, 'rating': 4.9, 'photo_url': 'https://randomuser.me/api/portraits/women/55.jpg', 'work_start': time(9, 0), 'work_end': time(17, 0), 'patients_per_hour': 4},
    {'email': 'doctor10@medicare.com', 'name': 'Dr. Kevin White', 'specialization': 'Dermatologist', 'location': 'San Diego, CA', 'fee': 145, 'rating': 4.4, 'photo_url': 'https://randomuser.me/api/portraits/men/79.jpg', 'work_start': time(10, 0), 'work_end': time(18, 0), 'patients_per_hour': 3},
]


class Command(BaseCommand):
    help = 'Seed database with sample doctors and admin user'

    def handle(self, *args, **options):
        # Create admin
        if not User.objects.filter(email='admin@medicare.com').exists():
            User.objects.create_superuser(
                email='admin@medicare.com',
                password='admin123',
                name='Administrator',
                role='admin'
            )
            print('Admin created: admin@medicare.com / admin123')
        else:
            print('Admin already exists')

        # Create doctors
        created = 0
        for d in DOCTORS_DATA:
            if not User.objects.filter(email=d['email']).exists():
                user = User.objects.create_user(
                    email=d['email'], password='password123',
                    name=d['name'], role='doctor', is_approved=True
                )
                Doctor.objects.create(
                    user=user, name=d['name'], specialization=d['specialization'],
                    location=d['location'], fee=d['fee'], rating=d['rating'],
                    photo_url=d['photo_url'], work_start=d['work_start'],
                    work_end=d['work_end'], patients_per_hour=d['patients_per_hour'],
                    is_approved=True, is_active=True
                )
                created += 1

        print(f'{created} doctors seeded (password: password123)')
        print('Seed complete!')
