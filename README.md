# MediCare — Smart Clinic Appointment System

MediCare is a comprehensive, full-stack clinic management and appointment booking platform. It features a modern, responsive vanilla HTML/CSS/JS frontend and a robust Django REST Framework backend. The system is designed to streamline the healthcare experience for patients, provide powerful scheduling tools for doctors, and offer centralized control for administrators.

---

## 🌟 Key Features

### 👤 For Patients
- **Discover & Filter Specialists:** Browse verified doctors by specialty, location, rating, and consultation fee.
- **Instant Booking:** Select preferred dates and time slots with real-time availability checking.
- **Multiple Payment Options:** Support for seamless online payments via Razorpay, manual UPI QR code payments, and "Cash at Clinic" options.
- **Appointment Management:** View upcoming schedules, past appointments, and track booking statuses.
- **Profile Management:** Secure account handling, including an option for complete account deletion.

### 🩺 For Doctors
- **Dynamic Scheduling:** Set working hours, patients per hour, and configure specific dates as days off.
- **Slot Management:** Block out specific time slots for walk-in patients or personal reasons.
- **Fee Configuration:** Easily update consultation charges through a dedicated settings panel.
- **Secure Onboarding:** Upload necessary medical certificates and NOC documents during registration (subject to admin approval).
- **Appointment Tracking:** Manage upcoming and past patient consultations.

### 🛡️ For Administrators
- **Doctor Approvals:** Review and approve pending doctor applications to ensure only verified professionals are listed.
- **Centralized Dashboard:** View all appointments happening across the platform in one place.
- **Account Management:** Manually create and register new doctor accounts directly from the admin panel.

---

## 🛠️ Technology Stack

- **Frontend:** HTML5, CSS3 (Vanilla, custom styling), JavaScript (ES6+)
- **Backend:** Python, Django, Django REST Framework
- **Database:** PostgreSQL
- **Authentication:** JWT (JSON Web Tokens)
- **Payment Gateway:** Razorpay Checkout SDK

---

## 📂 Project Structure

```text
📦 smartclinic
 ┣ 📂 backend          # Django API Backend
 ┃ ┣ 📂 clinic         # Main app (models, views, serializers, urls)
 ┃ ┣ 📂 backend        # Project configuration (settings, wsgi, asgi)
 ┃ ┗ 📜 manage.py      # Django management script
 ┣ 📜 index.html       # Main Single Page Application interface
 ┣ 📜 style.css        # Stylesheet containing design system and responsive layouts
 ┣ 📜 script.js        # Frontend logic, API integration, and state management
 ┗ 📜 README.md        # Project documentation
```

---

## 🚀 Getting Started

Follow these steps to run the MediCare application locally.

### 1. Setup the Backend (Django)

1. Open a terminal and navigate to the `backend` directory:
   ```bash
   cd backend
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   
   # On Windows:
   venv\Scripts\activate
   
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install the required dependencies:
   ```bash
   pip install django djangorestframework django-cors-headers
   # Add any other required packages found in the environment
   ```
4. Apply database migrations:
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```

   ```
6. Start the development server:
   ```bash
   python manage.py runserver
   ```
   *The API will run at `http://127.0.0.1:8000/`.*

### 2. Run the Frontend

The frontend is built with vanilla web technologies, so no complex build tools are required.
1. Simply open the `index.html` file in your preferred modern web browser.
2. Alternatively, for a better development experience, use the **Live Server** extension in VS Code.

---



---

## 💳 Payment Gateway Configuration

To fully utilize the Razorpay online payment flow, ensure you configure the appropriate API keys in your Django backend environment settings (`RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`). The frontend automatically utilizes the key returned from the backend during the payment initialization phase.

---


