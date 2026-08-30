/* ═══════════════════════════════════════════════════════════════
   MediCare — Frontend JavaScript
   Full API Integration with Django Backend
   Features: Auth (JWT), Doctor Listing, Booking, Payment Mock,
             Doctor Availability, Slot Blocking, Day-Off
═══════════════════════════════════════════════════════════════ */

const API = `${window.location.origin}/api`;
const CACHE_TTL = 5 * 60 * 1000; // 5 minutes

// ─── State ────────────────────────────────────────────────────
let currentUser = null;
let accessToken = null;
let allDoctors = [];
let selectedDoctor = null;
let selectedTimeSlot = null;
let pendingAppointmentId = null;
let patientApptData = { upcoming: [], past: [] };
let doctorApptData = { upcoming: [], past: [] };
let isRefreshing = false;
let refreshPromise = null;
let filterDebounceTimer = null;

const doctorsCache = { key: null, data: null, ts: 0 };
const apptCache = { patient: null, doctor: null, ts: 0 };

// Calendar state
let calYear = new Date().getFullYear();
let calMonth = new Date().getMonth();
let selectedCalDate = null;
let blockingSlot = null;

// ─── API Helpers ──────────────────────────────────────────────
async function refreshAccessToken() {
    const refresh = localStorage.getItem('mc_refresh');
    if (!refresh) return false;

    if (isRefreshing && refreshPromise) return refreshPromise;

    isRefreshing = true;
    refreshPromise = (async () => {
        try {
            const res = await fetch(`${API}/auth/token/refresh/`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ refresh }),
            });
            const data = await res.json().catch(() => ({}));
            if (!res.ok) return false;
            accessToken = data.access;
            localStorage.setItem('mc_token', data.access);
            if (data.refresh) localStorage.setItem('mc_refresh', data.refresh);
            return true;
        } catch (err) {
            console.error('Token refresh failed:', err);
            return false;
        } finally {
            isRefreshing = false;
            refreshPromise = null;
        }
    })();

    return refreshPromise;
}

function handleSessionExpired() {
    clearSession();
    switchScreen('authScreen');
    showLogin();
    showToast('Session expired. Please log in again.', 'warning');
}

async function apiCall(endpoint, method = 'GET', body = null, auth = false, retried = false) {
    const headers = {};
    if (auth && accessToken) headers['Authorization'] = `Bearer ${accessToken}`;

    const opts = { method, headers };
    if (body) {
        if (body instanceof FormData) {
            opts.body = body;
        } else {
            headers['Content-Type'] = 'application/json';
            opts.body = JSON.stringify(body);
        }
    }

    const isAuthEndpoint = endpoint.includes('/auth/login') ||
        endpoint.includes('/auth/register') ||
        endpoint.includes('/auth/token/refresh');

    try {
        const res = await fetch(`${API}${endpoint}`, opts);
        const data = await res.json().catch(() => ({}));

        if (res.status === 401 && auth && !retried && !isAuthEndpoint) {
            const refreshed = await refreshAccessToken();
            if (refreshed) return apiCall(endpoint, method, body, auth, true);
            handleSessionExpired();
            return { ok: false, status: 401, data: { error: 'Session expired', code: 'token_expired' } };
        }

        return { ok: res.ok, status: res.status, data };
    } catch (err) {
        console.error('API Error:', err);
        return { ok: false, status: 0, data: { error: 'Network error. Is the server running?' } };
    }
}

function getError(data) {
    if (typeof data === 'string') return data;
    if (data.error) return data.error;
    if (data.detail) return data.detail;
    if (data.errors) {
        const errs = Object.values(data.errors).flat();
        return errs.join(' ');
    }
    return 'Something went wrong.';
}

// ─── Token Management ─────────────────────────────────────────
function saveSession(user, tokens) {
    currentUser = user;
    accessToken = tokens.access;
    localStorage.setItem('mc_user', JSON.stringify(user));
    localStorage.setItem('mc_token', tokens.access);
    localStorage.setItem('mc_refresh', tokens.refresh);
}

function clearSession() {
    currentUser = null; accessToken = null;
    localStorage.removeItem('mc_user');
    localStorage.removeItem('mc_token');
    localStorage.removeItem('mc_refresh');
}

function loadSession() {
    const u = localStorage.getItem('mc_user');
    const t = localStorage.getItem('mc_token');
    if (u && t) {
        currentUser = JSON.parse(u);
        accessToken = t;
        return true;
    }
    return false;
}

// ─── UI Helpers ───────────────────────────────────────────────
function showToast(msg, type = 'info') {
    const t = document.getElementById('toast');
    const icons = { success: 'fa-check-circle', error: 'fa-exclamation-circle', info: 'fa-info-circle', warning: 'fa-exclamation-triangle' };
    t.innerHTML = `<i class="fas ${icons[type] || icons.info}"></i> ${msg}`;
    t.className = `toast ${type} show`;
    clearTimeout(t._timer);
    t._timer = setTimeout(() => t.classList.remove('show'), 4000);
}

function showLoading(msg = 'Please wait...') {
    const el = document.getElementById('loading');
    const span = el.querySelector('span');
    if (span) span.textContent = msg;
    el.classList.remove('hidden');
}
function hideLoading() {
    document.getElementById('loading').classList.add('hidden');
}

function showSessionRestore(show) {
    const el = document.getElementById('sessionRestore');
    if (el) el.classList.toggle('hidden', !show);
}

function showDoctorSkeletons() {
    const grid = document.getElementById('doctorsGrid');
    grid.innerHTML = Array(6).fill(0).map((_, i) => `
        <div class="doctor-card skeleton-card" style="animation-delay:${i * 0.06}s">
            <div class="doctor-header">
                <div class="skeleton skeleton-photo"></div>
                <div style="flex:1">
                    <div class="skeleton skeleton-line lg"></div>
                    <div class="skeleton skeleton-line md"></div>
                    <div class="skeleton skeleton-line sm"></div>
                </div>
            </div>
            <div class="skeleton skeleton-line full"></div>
            <div class="skeleton skeleton-line full"></div>
            <div class="skeleton skeleton-btn"></div>
        </div>`).join('');
}

function showApptSkeletons(containerId) {
    const container = document.getElementById(containerId);
    container.innerHTML = Array(3).fill(0).map((_, i) => `
        <div class="appointment-card skeleton-card" style="animation-delay:${i * 0.08}s">
            <div class="skeleton skeleton-date"></div>
            <div style="flex:1">
                <div class="skeleton skeleton-line lg"></div>
                <div class="skeleton skeleton-line md"></div>
                <div class="skeleton skeleton-line sm"></div>
            </div>
        </div>`).join('');
}

function switchScreen(id) {
    document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
    document.getElementById(id).classList.add('active');
}

function togglePw(inputId, btn) {
    const inp = document.getElementById(inputId);
    const isPass = inp.type === 'password';
    inp.type = isPass ? 'text' : 'password';
    btn.innerHTML = `<i class="fas fa-eye${isPass ? '-slash' : ''}"></i>`;
}

function fillCred(email, pw) {
    document.getElementById('loginEmail').value = email;
    document.getElementById('loginPassword').value = pw;
}

function formatDate(d) {
    return new Date(d).toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' });
}

function getDateParts(d) {
    const dt = new Date(d);
    return { day: dt.getDate(), month: dt.toLocaleDateString('en-US', { month: 'short' }).toUpperCase() };
}

// ─── Auth Screen Switchers ────────────────────────────────────
function showLogin() {
    document.getElementById('loginForm').classList.add('active');
    document.getElementById('signupForm').classList.remove('active');
}

function showSignup() {
    document.getElementById('signupForm').classList.add('active');
    document.getElementById('loginForm').classList.remove('active');
}

function toggleSignupFields() {
    const roleEls = document.querySelectorAll('input[name="signupRole"]');
    let role = 'patient';
    roleEls.forEach(r => { if (r.checked) role = r.value; });
    document.getElementById('patientSignupFields').style.display = role === 'patient' ? 'block' : 'none';
    document.getElementById('doctorSignupFields').style.display = role === 'doctor' ? 'block' : 'none';

    // Update visual active state
    document.getElementById('rolePatientLabel').classList.toggle('active', role === 'patient');
    document.getElementById('roleDoctorLabel').classList.toggle('active', role === 'doctor');
}

// ─── Login ────────────────────────────────────────────────────
async function login() {
    const email = document.getElementById('loginEmail').value.trim();
    const password = document.getElementById('loginPassword').value;

    if (!email || !password) { showToast('Enter email and password', 'error'); return; }

    const btn = document.getElementById('loginBtn');
    btn.disabled = true; btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Signing in...';
    showLoading();

    const { ok, data } = await apiCall('/auth/login/', 'POST', { email, password });
    hideLoading(); btn.disabled = false; btn.innerHTML = '<i class="fas fa-sign-in-alt"></i> Sign In';

    if (!ok) { showToast(getError(data), 'error'); return; }

    saveSession(data.user, data.tokens);
    showToast(data.message, 'success');
    routeUser();
}

// ─── Signup ───────────────────────────────────────────────────
async function signup() {
    const roleEls = document.querySelectorAll('input[name="signupRole"]');
    let role = 'patient';
    roleEls.forEach(r => { if (r.checked) role = r.value; });

    let payload;
    if (role === 'patient') {
        const name = document.getElementById('signupName').value.trim();
        const email = document.getElementById('signupEmail').value.trim();
        const phone = document.getElementById('signupPhone').value.trim();
        const password = document.getElementById('signupPassword').value;
        const confirm_password = document.getElementById('signupConfirmPassword').value;

        if (!name || !email || !phone || !password || !confirm_password) {
            showToast('Please fill all fields', 'error'); return;
        }
        payload = { name, email, phone, password, confirm_password, role: 'patient' };
    } else {
        // Doctor registration
        const name = document.getElementById('signupDoctorName').value.trim();
        const email = document.getElementById('signupDoctorEmail').value.trim();
        const phone = document.getElementById('signupDoctorPhone').value.trim();
        const password = document.getElementById('signupDoctorPassword').value;
        const confirm_password = document.getElementById('signupDoctorConfirmPassword').value;
        const location = document.getElementById('signupDoctorLocation').value.trim();
        const specialty = document.getElementById('signupDoctorSpecialty').value;
        const fee = document.getElementById('signupDoctorFee').value;
        const photoFile = document.getElementById('signupDoctorPhoto').files[0];
        const certFile = document.getElementById('doctorCertificate') ? document.getElementById('doctorCertificate').files[0] : null;
        const nocFile = document.getElementById('doctorNOC') ? document.getElementById('doctorNOC').files[0] : null;

        if (!name || !email || !phone || !password || !confirm_password || !location || !fee) {
            showToast('Please fill all fields', 'error'); return;
        }
        if (!photoFile) { showToast('Profile image is required', 'error'); return; }
        if (!certFile) { showToast('Medical certificate is required', 'error'); return; }
        if (!nocFile) { showToast('NOC document is required', 'error'); return; }

        payload = new FormData();
        payload.append('name', name);
        payload.append('email', email);
        payload.append('phone', phone);
        payload.append('password', password);
        payload.append('confirm_password', confirm_password);
        payload.append('role', 'doctor');
        payload.append('location', location);
        payload.append('specialty', specialty);
        payload.append('fee', fee);
        payload.append('photo', photoFile);
        payload.append('certificate', certFile);
        payload.append('noc', nocFile);
    }

    showLoading();
    const { ok, data } = await apiCall('/auth/register/', 'POST', payload);
    hideLoading();

    if (!ok) { showToast(getError(data), 'error'); return; }

    // Clear the signup form fields so data isn't preserved after logout
    document.querySelectorAll('#signupForm input').forEach(input => {
        if (input.type !== 'radio') input.value = '';
    });

    if (role === 'patient') {
        // Auto login
        saveSession(data.user, data.tokens);
        showToast('Account created! Welcome!', 'success');
        routeUser();
    } else {
        showToast('Application submitted. Await admin approval.', 'success');
        showLogin();
    }
}

function logout() {
    clearSession();
    // Clear password field so it doesn't persist after logout
    document.getElementById('loginPassword').value = '';
    switchScreen('authScreen');
    showLogin();
    showToast('Logged out successfully', 'info');
}

// ─── Route After Login ────────────────────────────────────────
async function routeUser() {
    if (!currentUser) return;

    showSessionRestore(true);
    const { ok, data: meData, status } = await apiCall('/auth/me/', 'GET', null, true);
    showSessionRestore(false);

    if (!ok) {
        if (status !== 401) {
            showToast('Could not restore session. Please log in.', 'error');
            clearSession();
            switchScreen('authScreen');
            showLogin();
        }
        return;
    }

    currentUser = { ...currentUser, ...meData };
    localStorage.setItem('mc_user', JSON.stringify(currentUser));

    if (currentUser.role === 'admin') {
        switchScreen('adminScreen');
        showAdminView('doctors');
    } else if (currentUser.role === 'doctor') {
        const initials = currentUser.name.split(' ').map(n => n[0]).join('').slice(0, 2).toUpperCase();
        document.getElementById('doctorAvatar').textContent = initials;
        document.getElementById('doctorName').textContent = currentUser.name;
        const dAMenu = document.getElementById('doctorAvatarMenu');
        const dNMenu = document.getElementById('doctorNameMenu');
        if (dAMenu) dAMenu.textContent = initials;
        if (dNMenu) dNMenu.textContent = currentUser.name;
        switchScreen('doctorScreen');
        showDoctorView('appointments');
    } else {
        const initials = currentUser.name.split(' ').map(n => n[0]).join('').slice(0, 2).toUpperCase();
        document.getElementById('patientAvatar').textContent = initials;
        document.getElementById('patientName').textContent = currentUser.name;
        const pAMenu = document.getElementById('patientAvatarMenu');
        const pNMenu = document.getElementById('patientNameMenu');
        if (pAMenu) pAMenu.textContent = initials;
        if (pNMenu) pNMenu.textContent = currentUser.name;
        switchScreen('patientScreen');
        showPatientView('browse');
    }
}

// ══════════════════════════════════════════════════════════════
// PATIENT FUNCTIONS
// ══════════════════════════════════════════════════════════════

function showPatientView(view) {
    document.querySelectorAll('#patientScreen .content-view').forEach(v => v.classList.remove('active'));
    document.querySelectorAll('#patientScreen .nav-link').forEach(l => l.classList.remove('active'));

    if (view === 'browse') {
        document.getElementById('browseView').classList.add('active');
        document.getElementById('navBrowse').classList.add('active');
        loadDoctors();
    } else {
        document.getElementById('appointmentsView').classList.add('active');
        document.getElementById('navAppointments').classList.add('active');
        loadPatientAppointments();
    }
}

// ─── Load Doctors ─────────────────────────────────────────────
function getDoctorsCacheKey() {
    const specialty = document.getElementById('filterSpecialty')?.value || '';
    const location = document.getElementById('filterLocation')?.value || '';
    const sort = document.getElementById('sortBy')?.value || '';
    return `${specialty}|${location}|${sort}`;
}

async function loadDoctors(force = false) {
    const cacheKey = getDoctorsCacheKey();
    const now = Date.now();

    if (!force && doctorsCache.key === cacheKey && doctorsCache.data && (now - doctorsCache.ts) < CACHE_TTL) {
        allDoctors = doctorsCache.data;
        document.getElementById('doctorCount').textContent = allDoctors.length;
        displayDoctors(allDoctors);
        return;
    }

    showDoctorSkeletons();

    const specialty = document.getElementById('filterSpecialty').value;
    const location = document.getElementById('filterLocation').value;
    const sort = document.getElementById('sortBy').value;

    let qs = '?';
    if (specialty) qs += `specialty=${encodeURIComponent(specialty)}&`;
    if (location) qs += `location=${encodeURIComponent(location)}&`;
    if (sort) qs += `sort=${sort}`;

    const { ok, data } = await apiCall(`/doctors/${qs}`);
    if (!ok || !Array.isArray(data)) {
        document.getElementById('doctorsGrid').innerHTML = '<div class="empty-state"><i class="fas fa-exclamation-triangle"></i><h3>Could not load doctors</h3><p>Make sure the backend server is running.</p><button class="btn btn-primary btn-sm" onclick="loadDoctors(true)" style="margin-top:12px"><i class="fas fa-redo"></i> Retry</button></div>';
        return;
    }

    allDoctors = data;
    doctorsCache.key = cacheKey;
    doctorsCache.data = data;
    doctorsCache.ts = Date.now();
    document.getElementById('doctorCount').textContent = data.length;
    displayDoctors(data);
}

function filterDoctors() {
    clearTimeout(filterDebounceTimer);
    filterDebounceTimer = setTimeout(() => loadDoctors(), 300);
}

function displayDoctors(doctors) {
    const grid = document.getElementById('doctorsGrid');
    if (!doctors.length) {
        grid.innerHTML = '<div class="empty-state"><i class="fas fa-user-md"></i><h3>No doctors found</h3><p>Try adjusting your filters</p></div>';
        return;
    }

    grid.innerHTML = doctors.map((d, i) => {
        const slots = d.available_slots_count;
        const slotClass = slots > 10 ? 'badge-available' : slots > 0 ? 'badge-limited' : 'badge-full';
        const slotText = slots > 0 ? `${slots} slots` : 'Full';

        return `
        <div class="doctor-card fade-in-up" style="animation-delay:${i * 0.05}s" onclick="openBookingModal('${d.id}')">
            <div class="doctor-header">
                <img src="${d.photo_display}" class="doctor-photo" alt="${d.name}" loading="lazy" decoding="async" onerror="this.src='https://ui-avatars.com/api/?name=${encodeURIComponent(d.name)}&background=0d9488&color=fff'">
                <div class="doctor-info">
                    <h3>${d.name}</h3>
                    <div class="doctor-specialty">${d.specialization}</div>
                    <div class="doctor-rating" title="${d.rating}/5">★ ${d.rating}</div>
                </div>
            </div>
            <div class="doctor-details">
                <div class="detail-row">
                    <span class="detail-label"><i class="fas fa-map-marker-alt"></i> Location</span>
                    <span class="detail-value">${d.location || 'N/A'}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label"><i class="fas fa-rupee-sign"></i> Fee</span>
                    <span class="detail-value fee">₹${d.fee}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label"><i class="fas fa-clock"></i> Hours</span>
                    <span class="detail-value">${d.work_start?.slice(0,5)} – ${d.work_end?.slice(0,5)}</span>
                </div>
                <div class="detail-row">
                    <span class="detail-label"><i class="fas fa-calendar-check"></i> Availability</span>
                    <span class="badge ${slotClass}">${slotText}</span>
                </div>
            </div>
            <button class="btn btn-primary" style="margin-top:14px;" onclick="event.stopPropagation();openBookingModal('${d.id}')">
                <i class="fas fa-calendar-plus"></i> Book Now
            </button>
        </div>`;
    }).join('');
}

// ─── Booking Modal ────────────────────────────────────────────
function openBookingModal(doctorId) {
    if (!currentUser) { showToast('Please login to book', 'error'); return; }

    selectedDoctor = allDoctors.find(d => d.id === doctorId);
    if (!selectedDoctor) return;

    document.getElementById('doctorInfoModal').innerHTML = `
        <img src="${selectedDoctor.photo_display}" style="width:52px;height:52px;border-radius:12px;object-fit:cover;" onerror="this.src='https://ui-avatars.com/api/?name=${encodeURIComponent(selectedDoctor.name)}&background=2563eb&color=fff'">
        <div>
            <h3 style="font-size:16px;font-weight:700;color:var(--text-primary);">${selectedDoctor.name}</h3>
            <p style="font-size:13px;color:var(--text-muted);">${selectedDoctor.specialization} • ${selectedDoctor.location || ''} • ₹${selectedDoctor.fee}</p>
        </div>
    `;

    const today = new Date().toISOString().split('T')[0];
    const dateInput = document.getElementById('appointmentDate');
    dateInput.value = today;
    dateInput.min = today;

    selectedTimeSlot = null;
    document.getElementById('bookingModal').classList.add('show');
    loadTimeSlots();
}

async function loadTimeSlots() {
    if (!selectedDoctor) return;
    const date = document.getElementById('appointmentDate').value;
    if (!date) return;

    const slotsDiv = document.getElementById('timeSlots');
    slotsDiv.innerHTML = '<p style="color:var(--text-muted);font-size:13px;">Loading slots...</p>';

    const { ok, data } = await apiCall(`/doctors/${selectedDoctor.id}/slots/?date=${date}`);
    if (!ok) {
        slotsDiv.innerHTML = '<p style="color:var(--danger);">Failed to load slots.</p>';
        return;
    }

    if (data.is_day_off) {
        slotsDiv.innerHTML = '<div class="time-slot day-off" style="width:100%;text-align:center;padding:16px;"><i class="fas fa-calendar-times"></i> Doctor is UnAvailable on this day</div>';
        return;
    }

    if (!data.slots || !data.slots.length) {
        slotsDiv.innerHTML = '<p style="color:var(--text-muted);">No available slots for this date.</p>';
        return;
    }

    slotsDiv.innerHTML = data.slots.map(s => {
        let cls = '', title = '';
        if (s.status === 'booked') { cls = 'booked'; title = 'Booked by patient'; }
        else if (s.status === 'blocked') { cls = 'blocked'; title = 'Blocked by doctor'; }
        else if (selectedTimeSlot === s.time) cls = 'selected';
        const disabled = s.status !== 'available' ? 'disabled' : '';
        const onclick = s.status === 'available' ? `onclick="selectTimeSlot('${s.time}')"` : '';

        return `<div class="time-slot ${cls}" ${onclick} title="${title}">${s.time}${cls === 'blocked' ? '<br><span style="font-size:10px;">Blocked</span>' : ''}</div>`;
    }).join('');
}

function selectTimeSlot(time) {
    selectedTimeSlot = time;
    document.querySelectorAll('#timeSlots .time-slot').forEach(el => {
        el.classList.toggle('selected', el.textContent.trim().startsWith(time));
    });
}

function closeBookingModal() {
    document.getElementById('bookingModal').classList.remove('show');
    selectedDoctor = null; selectedTimeSlot = null;
    // Clear booking fields so they are fresh for the next appointment
    document.getElementById('medicalHistory').value = '';
    document.getElementById('medicalReport').value = '';
}

async function confirmBooking() {
    if (!selectedDoctor || !selectedTimeSlot) {
        showToast('Please select a time slot', 'error'); return;
    }

    const date = document.getElementById('appointmentDate').value;
    const medical_history = document.getElementById('medicalHistory').value;

    const medical_report = document.getElementById('medicalReport').files[0];

    const btn = document.getElementById('bookBtn');
    btn.disabled = true; btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Creating...';
    showLoading();

    const payload = new FormData();
    payload.append('doctor_id', selectedDoctor.id);
    payload.append('date', date);
    payload.append('time', selectedTimeSlot);
    payload.append('medical_history', medical_history);
    if (medical_report) payload.append('medical_report', medical_report);

    const { ok, data } = await apiCall('/appointments/book/', 'POST', payload, true);

    hideLoading(); btn.disabled = false; btn.innerHTML = '<i class="fas fa-calendar-check"></i> Confirm & Pay';

    if (!ok) { showToast(getError(data), 'error'); return; }

    pendingAppointmentId = data.appointment.id;
    closeBookingModal();
    openPaymentModal(data.appointment);
}

// ─── Payment Modal ────────────────────────────────────────────
let selectedPaymentOption = 'razorpay'; // default
let qrPollingInterval = null;           // interval id for QR polling
let activeQrId = null;                  // current qr_id being polled

function openPaymentModal(appointment) {
    document.getElementById('paymentAmount').textContent = `₹${appointment.doctor_fee}`;
    // Fill UPI amount hint
    const upiHint = document.getElementById('upiAmountHint');
    if (upiHint) upiHint.textContent = appointment.doctor_fee;
    document.getElementById('paymentModal').classList.add('show');
    // Default to Razorpay option
    selectedPaymentOption = 'razorpay';
    updatePaymentOptionUI();
    // Load doctor QR image if available
    loadDoctorQrForPayment();
}

function selectPaymentOption(option) {
    selectedPaymentOption = option;
    updatePaymentOptionUI();
}

function updatePaymentOptionUI() {
    const cards = {
        razorpay: { card: 'rzpOptionCard',  check: 'rzpCheckOnline' },
        upi:      { card: 'rzpOptionQR',    check: 'rzpCheckQR' },
        cash:     { card: 'rzpOptionCash',  check: 'rzpCheckCash' },
    };
    Object.entries(cards).forEach(([key, { card, check }]) => {
        const cardEl  = document.getElementById(card);
        const checkEl = document.getElementById(check);
        const active  = key === selectedPaymentOption;
        cardEl.classList.toggle('selected', active);
        checkEl.style.opacity = active ? '1' : '0';
    });

    // Show/hide UPI panel
    const upiPanel = document.getElementById('upiPanel');
    if (upiPanel) upiPanel.style.display = selectedPaymentOption === 'upi' ? 'block' : 'none';
}

async function loadDoctorQrForPayment() {
    if (!selectedDoctor) return;
    const imgEl = document.getElementById('staticQrImage');
    const placeholder = document.getElementById('qrPlaceholder');
    const upiDisplay = document.getElementById('doctorUpiIdDisplay');
    if (!imgEl) return;

    // Try to load doctor info with QR
    try {
        const { ok, data } = await apiCall(`/doctors/${selectedDoctor.id}/`, 'GET', null, false);
        if (ok && data.upi_qr_image) {
            imgEl.src = data.upi_qr_image;
            imgEl.style.display = 'block';
            if (placeholder) placeholder.style.display = 'none';
        } else if (ok && data.upi_id) {
            // No QR image but has UPI ID
            imgEl.style.display = 'none';
            if (placeholder) placeholder.style.display = 'flex';
            if (upiDisplay) upiDisplay.textContent = data.upi_id;
        } else {
            imgEl.style.display = 'none';
            if (placeholder) placeholder.style.display = 'flex';
        }
        if (ok && data.upi_id && upiDisplay) upiDisplay.textContent = data.upi_id;
    } catch(e) {
        if (imgEl) imgEl.style.display = 'none';
        if (placeholder) placeholder.style.display = 'flex';
    }
}

function closePaymentModal() {
    document.getElementById('paymentModal').classList.remove('show');
    // Reset any payment failure message
    const failMsg = document.getElementById('paymentFailMsg');
    if (failMsg) failMsg.style.display = 'none';
    stopQrPolling();
}

function stopQrPolling() {
    if (qrPollingInterval) { clearInterval(qrPollingInterval); qrPollingInterval = null; }
    activeQrId = null;
}

/** Called by the X button and Cancel button — cancels the pending appointment first */
async function cancelPaymentAndClose() {
    stopQrPolling();
    if (pendingAppointmentId) {
        const aptId = pendingAppointmentId;
        pendingAppointmentId = null; // Clear first to prevent double-cancel
        // Silently cancel the appointment (don't block UI on failure)
        await apiCall(`/appointments/${aptId}/cancel/`, 'POST', {}, true);
        // Show failure state INSIDE the modal before closing
        const failMsg = document.getElementById('paymentFailMsg');
        const bodyEl = document.getElementById('paymentBodyContent');
        const footerEl = document.getElementById('paymentFooterContent');
        if (failMsg) failMsg.style.display = 'flex';
        if (bodyEl) bodyEl.style.display = 'none';
        if (footerEl) footerEl.style.display = 'none';
        // Let user see the message briefly, then close
        setTimeout(() => {
            closePaymentModal();
            // Restore body/footer for next pay attempt
            if (bodyEl) bodyEl.style.display = '';
            if (footerEl) footerEl.style.display = '';
            showToast('Payment cancelled — slot released. You can re-book anytime.', 'info');
        }, 1800);
    } else {
        closePaymentModal();
    }
}

async function processPayment() {
    if (!pendingAppointmentId) { showToast('No appointment pending', 'error'); return; }

    const btn = document.getElementById('payBtn');

    // ── Cash at clinic ──────────────────────────────────────────────────────
    if (selectedPaymentOption === 'cash') {
        btn.disabled = true;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Reserving...';
        showLoading();

        const { ok, data } = await apiCall('/payment/process/', 'POST',
            { appointment_id: pendingAppointmentId, method: 'cash' }, true);

        hideLoading();
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-lock"></i> Proceed to Pay';

        if (!ok) { showToast(getError(data), 'error'); return; }
        closePaymentModal();
        showSuccessModal(data.appointment);
        return;
    }

    // ── Razorpay online payment ─────────────────────────────────────────────
    if (selectedPaymentOption === 'razorpay') {
    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Opening Razorpay...';
    showLoading();

    // Step 1: Create order on backend
    const { ok, data } = await apiCall('/payment/razorpay/create/', 'POST',
        { appointment_id: pendingAppointmentId }, true);

    hideLoading();
    btn.disabled = false;
    btn.innerHTML = '<i class="fas fa-lock"></i> Proceed to Pay';

    if (!ok) {
        showToast(getError(data), 'error');
        return;
    }

    // Step 2: Open the Razorpay checkout popup
    const options = {
        key:         data.key_id,
        amount:      data.amount,
        currency:    data.currency,
        name:        'MediCare',
        description: `Appointment with ${data.doctor_name}`,
        order_id:    data.order_id,
        prefill: {
            name:    data.patient_name,
            email:   data.patient_email,
            contact: data.patient_phone || '',
        },
        theme: { color: '#2563eb' },

        // ── Success: verify payment server-side then show confirmation ────────
        handler: async function(response) {
            showLoading();
            const { ok: vOk, data: vData } = await apiCall('/payment/razorpay/verify/', 'POST', {
                appointment_id:      data.appointment_id,
                razorpay_order_id:   response.razorpay_order_id,
                razorpay_payment_id: response.razorpay_payment_id,
                razorpay_signature:  response.razorpay_signature,
            }, true);
            hideLoading();

            if (!vOk) {
                showToast(getError(vData), 'error');
                return;
            }
            closePaymentModal();
            showSuccessModal(vData.appointment);
        },

        // ── Cancel / dismiss: auto-cancel the appointment ────────────────────
        modal: {
            ondismiss: async function() {
                const aptId = pendingAppointmentId;
                pendingAppointmentId = null; // Clear immediately to prevent double-calls
                if (aptId) {
                    await apiCall(`/appointments/${aptId}/cancel/`, 'POST', {}, true);
                }
                // Show failure overlay inside payment modal
                const failMsg = document.getElementById('paymentFailMsg');
                const bodyEl = document.getElementById('paymentBodyContent');
                const footerEl = document.getElementById('paymentFooterContent');
                if (failMsg) failMsg.style.display = 'flex';
                if (bodyEl) bodyEl.style.display = 'none';
                if (footerEl) footerEl.style.display = 'none';
                setTimeout(() => {
                    closePaymentModal();
                    if (bodyEl) bodyEl.style.display = '';
                    if (footerEl) footerEl.style.display = '';
                    showToast('Payment cancelled \u2014 slot released. You can re-book anytime.', 'info');
                }, 1800);
            }   // end ondismiss
        }       // end modal
    };

    const rzp = new Razorpay(options);
    rzp.open();
    return;
    } // end razorpay

    // ── UPI Manual payment ──────────────────────────────────────────────────────
    if (selectedPaymentOption === 'upi') {
        const upiId = document.getElementById('upiIdInput')?.value.trim();
        if (!upiId) {
            showToast('Please enter your UPI ID', 'error'); return;
        }
        // Basic UPI ID validation
        if (!/^[\w.+-]+@[\w]+$/.test(upiId) && !/^\d{10}@[\w]+$/.test(upiId)) {
            showToast('Please enter a valid UPI ID (e.g. name@ybl)', 'error'); return;
        }
        btn.disabled = true;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Confirming...';
        showLoading();

        const { ok, data } = await apiCall('/payment/process/', 'POST',
            { appointment_id: pendingAppointmentId, method: 'upi', upi_id: upiId }, true);

        hideLoading();
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-lock"></i> Proceed to Pay';

        if (!ok) { showToast(getError(data), 'error'); return; }
        closePaymentModal();
        // Show success with pending note
        showToast('Booking confirmed! Payment will be verified by the doctor.', 'success');
        showSuccessModal(data.appointment);
        return;
    }

} // ── end processPayment ─────────────────────────────────────────────────────

function showSuccessModal(apt) {

    document.getElementById('successMessage').textContent = 'Your appointment has been booked and payment confirmed!';
    document.getElementById('successDetails').innerHTML = `
        <strong>Doctor:</strong> ${apt.doctor_name}<br>
        <strong>Date:</strong> ${formatDate(apt.appointment_date)}<br>
        <strong>Time:</strong> ${(apt.appointment_time || '').slice(0,5)}<br>
        <strong>Payment ID:</strong> ${apt.payment_id || 'N/A'}
    `;
    document.getElementById('successModal').classList.add('show');
}

function closeSuccessModal() {
    document.getElementById('successModal').classList.remove('show');
    // Ensure booking fields are cleared after a successful booking
    document.getElementById('medicalHistory').value = '';
    document.getElementById('medicalReport').value = '';
    showPatientView('appointments');
}


// ─── Patient Appointments ─────────────────────────────────────
async function loadPatientAppointments(tab = 'upcoming', force = false) {
    const container = document.getElementById('patientAppointmentsList');
    const now = Date.now();

    if (!force && apptCache.patient && (now - apptCache.ts) < CACHE_TTL) {
        patientApptData = apptCache.patient;
        renderPatientAppts(tab);
        return;
    }

    showApptSkeletons('patientAppointmentsList');

    const { ok, data, status } = await apiCall('/appointments/my/', 'GET', null, true);
    if (!ok || !data) {
        const isExpired = status === 401 || data?.code === 'token_expired';
        container.innerHTML = `<div class="empty-state">
            <i class="fas fa-${isExpired ? 'lock' : 'exclamation-triangle'}"></i>
            <h3>${isExpired ? 'Session expired' : 'Failed to load appointments'}</h3>
            <p>${isExpired ? 'Please log in again to view your appointments.' : 'Check your connection and try again.'}</p>
            ${isExpired
                ? '<button class="btn btn-primary btn-sm" onclick="logout()" style="margin-top:12px"><i class="fas fa-sign-in-alt"></i> Log In</button>'
                : '<button class="btn btn-primary btn-sm" onclick="loadPatientAppointments(\'upcoming\', true)" style="margin-top:12px"><i class="fas fa-redo"></i> Retry</button>'}
        </div>`;
        return;
    }

    patientApptData.upcoming = data.upcoming || [];
    patientApptData.past = [...(data.completed || []), ...(data.cancelled || [])];
    apptCache.patient = { upcoming: patientApptData.upcoming, past: patientApptData.past };
    apptCache.ts = Date.now();

    renderPatientAppts(tab);
}

function switchApptTab(tab, btn) {
    document.querySelectorAll('#appointmentsView .tab-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    renderPatientAppts(tab);
}

function renderPatientAppts(tab) {
    const container = document.getElementById('patientAppointmentsList');
    const apts = tab === 'upcoming' ? patientApptData.upcoming : patientApptData.past;

    if (!apts.length) {
        container.innerHTML = `<div class="empty-state"><i class="fas fa-calendar-times"></i><h3>No ${tab} appointments</h3><p>${tab === 'upcoming' ? 'Book an appointment to get started' : 'Your past appointments will appear here'}</p></div>`;
        return;
    }

    container.innerHTML = apts.map(apt => {
        const s = apt.computed_status || apt.status;
        const dp = getDateParts(apt.appointment_date);
        return `
        <div class="appointment-card status-${s}">
            <div class="appt-date-box">
                <div class="day">${dp.day}</div>
                <div class="month">${dp.month}</div>
            </div>
            <div class="appt-info">
                <h3>${apt.doctor_name}</h3>
                <p><i class="fas fa-stethoscope"></i>${apt.doctor_specialization}</p>
                <p><i class="fas fa-clock"></i>${(apt.appointment_time||'').slice(0,5)} &nbsp;&nbsp; <i class="fas fa-calendar"></i>${formatDate(apt.appointment_date)}</p>
                <p><i class="fas fa-credit-card"></i>Payment: <strong>${apt.payment_status}</strong></p>
            </div>
            <div class="appt-actions">
                <span class="status-badge status-${s}">${s.toUpperCase()}</span>
                <button class="btn btn-secondary btn-sm" onclick="viewAppointmentDetails('${apt.id}')"><i class="fas fa-eye"></i> Details</button>
                ${s === 'upcoming' ? `<button class="btn btn-danger btn-sm" onclick="cancelAppointment('${apt.id}')"><i class="fas fa-times"></i> Cancel</button>` : ''}
            </div>
        </div>`;
    }).join('');
}

async function cancelAppointment(id) {
    if (!confirm('Cancel this appointment?')) return;
    showLoading();
    const { ok, data } = await apiCall(`/appointments/${id}/cancel/`, 'POST', {}, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast('Appointment cancelled', 'success');
    loadPatientAppointments();
}

function viewAppointmentDetails(id) {
    const allApts = [...(patientApptData.upcoming||[]), ...(patientApptData.past||[]),
                     ...(doctorApptData.upcoming||[]), ...(doctorApptData.past||[])];
    const apt = allApts.find(a => a.id === id);
    if (!apt) return;

    const s = apt.computed_status || apt.status;
    document.getElementById('appointmentDetails').innerHTML = `
        <h3>Appointment Information</h3>
        <p><strong>Doctor:</strong> ${apt.doctor_name}</p>
        <p><strong>Specialty:</strong> ${apt.doctor_specialization}</p>
        <p><strong>Date:</strong> ${formatDate(apt.appointment_date)}</p>
        <p><strong>Time:</strong> ${(apt.appointment_time||'').slice(0,5)}</p>
        <p><strong>Status:</strong> <span class="status-badge status-${s}">${s?.toUpperCase()}</span></p>
        <p><strong>Payment:</strong> ${apt.payment_status?.toUpperCase()}</p>
        ${apt.payment_id ? `<p><strong>Payment ID:</strong> ${apt.payment_id}</p>` : ''}
        <h3>Patient Information</h3>
        <p><strong>Name:</strong> ${apt.patient_name}</p>
        ${apt.patient_email ? `<p><strong>Email:</strong> ${apt.patient_email}</p>` : ''}
        ${apt.patient_phone ? `<p><strong>Phone:</strong> ${apt.patient_phone}</p>` : ''}
        ${apt.medical_history ? `<h3>Medical History</h3><p>${apt.medical_history}</p>` : ''}
        ${apt.report_file_url ? `<p><strong>Medical Report:</strong> <a href="${apt.report_file_url}" target="_blank" style="color:var(--primary);text-decoration:underline;"><i class="fas fa-file-medical"></i> ${apt.report_file_name || 'View Report'}</a></p>` : ''}
        ${apt.notes ? `<h3>Doctor Notes</h3><p>${apt.notes}</p>` : ''}
    `;
    document.getElementById('detailsModal').classList.add('show');
}

function closeDetailsModal() { document.getElementById('detailsModal').classList.remove('show'); }

// ══════════════════════════════════════════════════════════════
// DOCTOR FUNCTIONS
// ══════════════════════════════════════════════════════════════

function showDoctorView(view) {
    document.querySelectorAll('#doctorScreen .content-view').forEach(v => v.classList.remove('active'));
    document.querySelectorAll('.sidebar-link').forEach(l => l.classList.remove('active'));

    if (view === 'appointments') {
        document.getElementById('doctorAppointmentsView').classList.add('active');
        document.getElementById('sdAppt').classList.add('active');
        loadDoctorAppointments();
    } else if (view === 'availability') {
        document.getElementById('availabilityView').classList.add('active');
        document.getElementById('sdAvail').classList.add('active');
        loadDoctorAvailability();
    } else {
        document.getElementById('doctorSettingsView').classList.add('active');
        document.getElementById('sdSettings').classList.add('active');
        loadCurrentFee();
    }
}

async function loadCurrentFee() {
    const feeDisplay = document.getElementById('currentFeeDisplay');
    if (!feeDisplay) return;
    // Try to get current fee from the stored user data
    if (currentUser && currentUser.fee) {
        feeDisplay.innerHTML = `<i class="fas fa-info-circle" style="color:var(--primary);"></i> Current fee: <strong style="color:var(--success);">₹${currentUser.fee}</strong>`;
        document.getElementById('newConsultationFee').placeholder = currentUser.fee;
    }
    // Also fetch fresh from API
    const { ok, data } = await apiCall('/doctor/schedule/', 'GET', null, true);
    if (ok && data.fee !== undefined) {
        feeDisplay.innerHTML = `<i class="fas fa-info-circle" style="color:var(--primary);"></i> Current fee: <strong style="color:var(--success);">₹${data.fee}</strong>`;
        document.getElementById('newConsultationFee').placeholder = data.fee;
    }
}

async function updateConsultationFee() {
    const fee = document.getElementById('newConsultationFee').value.trim();
    if (!fee || isNaN(fee) || Number(fee) < 0) {
        showToast('Please enter a valid fee amount', 'error'); return;
    }
    showLoading();
    const { ok, data } = await apiCall('/doctor/update-fee/', 'POST', { fee: Number(fee) }, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast(`Consultation fee updated to ₹${fee}!`, 'success');
    // Update locally
    if (currentUser) {
        currentUser.fee = fee;
        localStorage.setItem('mc_user', JSON.stringify(currentUser));
    }
    document.getElementById('currentFeeDisplay').innerHTML =
        `<i class="fas fa-check-circle" style="color:var(--success);"></i> Fee updated to <strong style="color:var(--success);">₹${fee}</strong>`;
    document.getElementById('newConsultationFee').value = '';
    document.getElementById('newConsultationFee').placeholder = fee;
}

async function loadDoctorAppointments(tab = 'upcoming') {
    const container = document.getElementById('doctorAppointmentsList');
    container.innerHTML = '<div class="empty-state"><i class="fas fa-spinner fa-spin"></i><h3>Loading...</h3></div>';

    const { ok, data } = await apiCall('/appointments/doctor/', 'GET', null, true);
    if (!ok) {
        container.innerHTML = '<div class="empty-state"><i class="fas fa-exclamation-triangle"></i><h3>Failed to load</h3></div>';
        return;
    }

    doctorApptData.upcoming = data.upcoming || [];
    doctorApptData.past = (data.completed || []).slice(0, 50);

    renderDoctorAppts(tab);
}

function switchDoctorApptTab(tab, btn) {
    document.querySelectorAll('#doctorAppointmentsView .tab-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    renderDoctorAppts(tab);
}

function renderDoctorAppts(tab) {
    const container = document.getElementById('doctorAppointmentsList');
    const apts = tab === 'upcoming' ? doctorApptData.upcoming : doctorApptData.past;

    if (!apts.length) {
        container.innerHTML = `<div class="empty-state"><i class="fas fa-calendar-times"></i><h3>No ${tab} appointments</h3></div>`;
        return;
    }

    container.innerHTML = apts.map(apt => {
        const s = apt.computed_status || apt.status;
        const dp = getDateParts(apt.appointment_date);
        return `
        <div class="appointment-card status-${s}">
            <div class="appt-date-box">
                <div class="day">${dp.day}</div>
                <div class="month">${dp.month}</div>
            </div>
            <div class="appt-info">
                <h3>${apt.patient_name}</h3>
                <p><i class="fas fa-envelope"></i>${apt.patient_email || ''}</p>
                <p><i class="fas fa-clock"></i>${(apt.appointment_time||'').slice(0,5)} &nbsp;&nbsp; <i class="fas fa-calendar"></i>${formatDate(apt.appointment_date)}</p>
                <p><i class="fas fa-credit-card"></i>Payment: <strong>${apt.payment_status}</strong></p>
                ${apt.report_file_url ? `<p><i class="fas fa-file-medical"></i> <a href="${apt.report_file_url}" target="_blank" style="color:var(--primary);">View Report</a></p>` : ''}
            </div>
            <div class="appt-actions">
                <span class="status-badge status-${s}">${s.toUpperCase()}</span>
                <button class="btn btn-secondary btn-sm" onclick="viewAppointmentDetails('${apt.id}')">
                    <i class="fas fa-eye"></i> Details
                </button>
                ${s === 'upcoming' ? `
                    <button class="btn btn-danger btn-sm" onclick="doctorCancelAppointment('${apt.id}')">
                        <i class="fas fa-times"></i> Cancel
                    </button>
                ` : ''}
            </div>
        </div>`;
    }).join('');
}

async function doctorCancelAppointment(id) {
    if (!confirm('Cancel this appointment?')) return;
    showLoading();
    const { ok, data } = await apiCall(`/appointments/${id}/cancel/`, 'POST', {}, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast('Appointment cancelled', 'success');
    loadDoctorAppointments();
}

// ─── Doctor Availability ──────────────────────────────────────
async function loadDoctorAvailability() {
    // Populate time dropdowns
    populateTimeDropdowns();

    // Load schedule
    const { ok, data } = await apiCall('/doctor/schedule/', 'GET', null, true);
    if (ok) {
        const startSel = document.getElementById('startTime');
        const endSel = document.getElementById('endTime');
        const pphSel = document.getElementById('patientsPerHour');

        if (data.work_start) startSel.value = data.work_start.slice(0, 5);
        if (data.work_end) endSel.value = data.work_end.slice(0, 5);
        if (data.patients_per_hour) pphSel.value = data.patients_per_hour;
    }

    // Render calendar
    renderMiniCalendar();
}

function populateTimeDropdowns() {
    const times = [];
    for (let h = 6; h <= 22; h++) {
        times.push(`${String(h).padStart(2,'0')}:00`);
        times.push(`${String(h).padStart(2,'0')}:30`);
    }
    ['startTime', 'endTime'].forEach(id => {
        const sel = document.getElementById(id);
        if (sel.options.length > 0) return;
        times.forEach(t => {
            const opt = document.createElement('option');
            opt.value = t; opt.textContent = t;
            sel.appendChild(opt);
        });
    });
}

async function updateAvailability() {
    const work_start = document.getElementById('startTime').value;
    const work_end = document.getElementById('endTime').value;
    const patients_per_hour = document.getElementById('patientsPerHour').value;

    if (!work_start || !work_end || !patients_per_hour) {
        showToast('Fill all fields', 'error'); return;
    }
    if (work_start >= work_end) { showToast('End time must be after start time', 'error'); return; }

    showLoading();
    const { ok, data } = await apiCall('/doctor/schedule/', 'POST', { work_start, work_end, patients_per_hour }, true);
    hideLoading();

    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast('Schedule updated!', 'success');
}

// ─── Mini Calendar ────────────────────────────────────────────
async function renderMiniCalendar() {
    const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
    const DAYS = ['Su','Mo','Tu','We','Th','Fr','Sa'];

    // Get days off
    const { data: daysOffData } = await apiCall('/doctor/day-off/', 'GET', null, true);
    const daysOff = new Set((daysOffData || []).map(d => d.date));

    const cal = document.getElementById('miniCalendar');
    const firstDay = new Date(calYear, calMonth, 1).getDay();
    const daysInMonth = new Date(calYear, calMonth + 1, 0).getDate();
    const today = new Date().toISOString().split('T')[0];

    let html = `
        <div class="mc-header">
            <button class="mc-nav" onclick="changeCalMonth(-1)">&#8249;</button>
            <span class="mc-title">${MONTHS[calMonth]} ${calYear}</span>
            <button class="mc-nav" onclick="changeCalMonth(1)">&#8250;</button>
        </div>
        <div class="mc-days-header">${DAYS.map(d => `<div class="mc-day-label">${d}</div>`).join('')}</div>
        <div class="mc-grid">
    `;

    for (let i = 0; i < firstDay; i++) html += '<div class="mc-cell other-month"></div>';
    for (let d = 1; d <= daysInMonth; d++) {
        const dateStr = `${calYear}-${String(calMonth+1).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
        const isToday = dateStr === today;
        const isSelected = dateStr === selectedCalDate;
        const isDayOff = daysOff.has(dateStr);
        const isPast = dateStr < today;

        let cls = 'mc-cell';
        if (isPast) cls += ' past';
        if (isToday) cls += ' today';
        if (isSelected) cls += ' selected';
        if (isDayOff) cls += ' has-dayoff';

        html += `<div class="${cls}" onclick="selectCalDate('${dateStr}')">${d}</div>`;
    }
    html += '</div>';
    cal.innerHTML = html;
}

function changeCalMonth(dir) {
    calMonth += dir;
    if (calMonth > 11) { calMonth = 0; calYear++; }
    if (calMonth < 0) { calMonth = 11; calYear--; }
    renderMiniCalendar();
}

async function selectCalDate(dateStr) {
    selectedCalDate = dateStr;
    renderMiniCalendar();

    // Load slots for this date
    const header = document.getElementById('selectedDateHeader');
    header.textContent = formatDate(dateStr);

    if (!currentUser?.doctor_id) return; // need doctor id

    const doctorId = currentUser.doctor_id;
    const { ok, data } = await apiCall(`/doctors/${doctorId}/slots/?date=${dateStr}`);

    // Check day off status
    const { data: daysOffData } = await apiCall('/doctor/day-off/', 'GET', null, true);
    const isDayOff = (daysOffData || []).some(d => d.date === dateStr);

    const dayOffBtn = document.getElementById('dayOffBtn');
    if (isDayOff) {
        dayOffBtn.textContent = '✕ Remove Day Off';
        dayOffBtn.className = 'btn-day-off unmark';
    } else {
        dayOffBtn.innerHTML = '<i class="fas fa-ban"></i> Mark Day Off';
        dayOffBtn.className = 'btn-day-off mark';
    }
    dayOffBtn.dataset.date = dateStr;

    const slotsDiv = document.getElementById('dateSlots');
    if (!ok) { slotsDiv.innerHTML = '<p style="color:var(--danger)">Failed to load.</p>'; return; }

    if (isDayOff) {
        slotsDiv.innerHTML = '<p style="color:var(--text-muted);font-size:13px;">Day off — no slots available</p>';
        return;
    }

    if (!data.slots?.length) { slotsDiv.innerHTML = '<p style="color:var(--text-muted);">No slots configured.</p>'; return; }

    slotsDiv.innerHTML = data.slots.map(s => {
        let cls = 'date-slot-btn ';
        if (s.status === 'booked') cls += 'slot-booked';
        else if (s.status === 'blocked') cls += 'slot-blocked';
        else cls += 'slot-available';

        const canClick = s.status !== 'booked';
        const onclick = canClick ? `onclick="handleSlotClick('${dateStr}','${s.time}','${s.status}')"` : '';
        const label = s.status === 'booked' ? `${s.time} 🔵` : s.status === 'blocked' ? `${s.time} 🔴` : s.time;

        return `<button class="${cls}" ${onclick}>${label}</button>`;
    }).join('');
}

async function handleSlotClick(date, time, currentStatus) {
    // Block or unblock immediately — no modal/reason required
    showLoading();
    const { ok, data } = await apiCall('/doctor/block-slot/', 'POST', {
        date, time, reason: 'Walk-in / offline booking'
    }, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast(data.message, 'success');
    selectCalDate(date);
}

// Keep stub so existing HTML onclick references don't error
function closeBlockSlotModal() { document.getElementById('blockSlotModal').classList.remove('show'); }
function confirmBlockSlot() {}

async function toggleDayOff() {
    const date = document.getElementById('dayOffBtn').dataset.date;
    if (!date) return;
    showLoading();
    const { ok, data } = await apiCall('/doctor/day-off/', 'POST', { date, reason: 'Day off' }, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast(data.message, 'success');
    renderMiniCalendar();
    selectCalDate(date);
}

async function changePassword() {
    const current_password = document.getElementById('currentPassword').value;
    const new_password = document.getElementById('newPassword').value;
    const confirm_password = document.getElementById('confirmNewPassword').value;

    if (!current_password || !new_password || !confirm_password) {
        showToast('Fill all fields', 'error'); return;
    }
    showLoading();
    const { ok, data } = await apiCall('/auth/change-password/', 'POST', { current_password, new_password, confirm_password }, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast('Password changed!', 'success');
    ['currentPassword','newPassword','confirmNewPassword'].forEach(id => document.getElementById(id).value = '');
}

// ══════════════════════════════════════════════════════════════
// PROFILE DROPDOWN — Logout & Delete Account
// ══════════════════════════════════════════════════════════════

function toggleProfileMenu(menuId) {
    const menu = document.getElementById(menuId);
    if (!menu) return;
    const isVisible = menu.style.display !== 'none';
    // Close all other menus first
    document.querySelectorAll('.profile-dropdown').forEach(m => m.style.display = 'none');
    menu.style.display = isVisible ? 'none' : 'block';
}

function closeProfileMenu(menuId) {
    const menu = document.getElementById(menuId);
    if (menu) menu.style.display = 'none';
}

// Close dropdowns when clicking outside
document.addEventListener('click', function(e) {
    if (!e.target.closest('.nav-user') && !e.target.closest('.sidebar-footer')) {
        document.querySelectorAll('.profile-dropdown').forEach(m => m.style.display = 'none');
    }
});

function confirmDeleteAccount() {
    // Close any open profile menus
    document.querySelectorAll('.profile-dropdown').forEach(m => m.style.display = 'none');
    // Reset the input
    const inp = document.getElementById('deleteConfirmInput');
    if (inp) inp.value = '';
    const btn = document.getElementById('deleteAccountBtn');
    if (btn) btn.disabled = true;
    document.getElementById('deleteAccountModal').classList.add('show');
}

function closeDeleteAccountModal() {
    document.getElementById('deleteAccountModal').classList.remove('show');
}

function checkDeleteConfirm() {
    const val = document.getElementById('deleteConfirmInput').value;
    document.getElementById('deleteAccountBtn').disabled = val !== 'DELETE';
}

async function deleteAccount() {
    showLoading();
    const { ok, data } = await apiCall('/auth/delete-account/', 'DELETE', {}, true);
    hideLoading();
    if (!ok) {
        showToast(getError(data), 'error');
        return;
    }
    closeDeleteAccountModal();
    clearSession();
    document.getElementById('loginPassword').value = '';
    switchScreen('authScreen');
    showLogin();
    showToast('Account deleted successfully.', 'info');
}

// ══════════════════════════════════════════════════════════════
// ADMIN FUNCTIONS
// ══════════════════════════════════════════════════════════════

function showAdminView(view) {
    document.querySelectorAll('#adminScreen .content-view').forEach(v => v.classList.remove('active'));
    document.querySelectorAll('#adminScreen .nav-link').forEach(l => l.classList.remove('active'));

    if (view === 'doctors') {
        document.getElementById('adminDoctorsView').classList.add('active');
        document.getElementById('adminNavDoctors').classList.add('active');
        loadAdminDoctors();
    } else {
        document.getElementById('adminBookingsView').classList.add('active');
        document.getElementById('adminNavBookings').classList.add('active');
        loadAllBookings();
    }
}

async function loadAdminDoctors() {
    const { ok, data } = await apiCall('/admin/doctors/', 'GET', null, true);
    if (!ok) { showToast(getError(data), 'error'); return; }

    // Pending applications
    const pendingCont = document.getElementById('pendingDoctorsList');
    if (!data.pending?.length) {
        pendingCont.innerHTML = '<div class="empty-state"><h3>No pending applications</h3></div>';
    } else {
        pendingCont.innerHTML = data.pending.map(d => `
            <div class="doctor-list-item">
                <div class="doctor-list-info">
                    <img src="${d.photo_display}" style="width:46px;height:46px;border-radius:10px;object-fit:cover;margin-right:12px;flex-shrink:0;" onerror="this.src='https://ui-avatars.com/api/?name=${encodeURIComponent(d.name)}&background=2563eb&color=fff'">
                    <div>
                        <h4>${d.name}</h4>
                        <p>${d.specialization} &bull; ${d.location || 'N/A'} &bull; &#8377;${d.fee}</p>
                    </div>
                </div>
                <div class="doctor-list-actions">
                    <button class="btn btn-secondary btn-sm" onclick="viewDoctorApplication('${d.id}')">
                        <i class="fas fa-eye"></i> View Docs
                    </button>
                    <button class="btn btn-primary btn-sm" onclick="approveDoctor('${d.id}')">
                        <i class="fas fa-check"></i> Approve
                    </button>
                    <button class="btn btn-danger btn-sm" onclick="rejectDoctor('${d.id}')">
                        <i class="fas fa-times"></i> Reject
                    </button>
                </div>
            </div>`).join('');
    }

    // Approved doctors
    const approvedCont = document.getElementById('doctorsList');
    if (!data.approved?.length) {
        approvedCont.innerHTML = '<div class="empty-state"><h3>No approved doctors</h3></div>';
    } else {
        approvedCont.innerHTML = data.approved.map(d => `
            <div class="doctor-list-item">
                <div class="doctor-list-info">
                    <img src="${d.photo_display}" style="width:40px;height:40px;border-radius:8px;object-fit:cover;margin-right:10px;flex-shrink:0;" onerror="this.src='https://ui-avatars.com/api/?name=${encodeURIComponent(d.name)}&background=2563eb&color=fff'">
                    <div>
                        <h4>${d.name} <span class="badge badge-available">Active</span></h4>
                        <p>${d.specialization} &bull; ${d.location || ''} &bull; &#8377;${d.fee} &bull; &#11088; ${d.rating}</p>
                    </div>
                </div>
                <div class="doctor-list-actions">
                    <button class="btn btn-secondary btn-sm" onclick="viewDoctorApplication('${d.id}')">
                        <i class="fas fa-eye"></i> Details
                    </button>
                    <span style="font-size:13px;color:var(--text-muted);">${(d.work_start||'').slice(0,5)} &ndash; ${(d.work_end||'').slice(0,5)}</span>
                </div>
            </div>`).join('');
    }
}

async function approveDoctor(id) {
    showLoading();
    const { ok, data } = await apiCall(`/admin/doctors/${id}/approve/`, 'POST', {}, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast(data.message, 'success');
    loadAdminDoctors();
}

async function rejectDoctor(id) {
    if (!confirm('Reject and delete this doctor application?')) return;
    showLoading();
    const { ok, data } = await apiCall(`/admin/doctors/${id}/approve/`, 'DELETE', {}, true);
    hideLoading();
    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast('Doctor rejected', 'info');
    loadAdminDoctors();
}

function showCreateDoctorForm() { document.getElementById('createDoctorForm').classList.remove('hidden'); }
function hideCreateDoctorForm() { document.getElementById('createDoctorForm').classList.add('hidden'); }

async function adminCreateDoctor() {
    const name = document.getElementById('adminDoctorName').value.trim();
    const email = document.getElementById('adminDoctorEmail').value.trim();
    const specialization = document.getElementById('adminDoctorSpecialty').value;
    const location = document.getElementById('adminDoctorLocation').value.trim();
    const fee = document.getElementById('adminDoctorFee').value;
    const password = document.getElementById('adminDoctorPassword').value;
    const photoFile = document.getElementById('adminDoctorPhoto').files[0];

    if (!name || !email || !specialization || !location || !fee) {
        showToast('Fill all required fields', 'error'); return;
    }
    if (!photoFile) {
        showToast('Profile image is required', 'error'); return;
    }

    const payload = new FormData();
    payload.append('name', name);
    payload.append('email', email);
    payload.append('specialization', specialization);
    payload.append('location', location);
    payload.append('fee', fee);
    payload.append('password', password);
    payload.append('photo', photoFile);

    showLoading();
    const { ok, data } = await apiCall('/admin/doctors/', 'POST', payload, true);
    hideLoading();

    if (!ok) { showToast(getError(data), 'error'); return; }
    showToast('Doctor created successfully!', 'success');
    hideCreateDoctorForm();
    loadAdminDoctors();
}

async function loadAllBookings() {
    const container = document.getElementById('allBookingsList');
    container.innerHTML = '<div class="empty-state"><i class="fas fa-spinner fa-spin"></i><h3>Loading...</h3></div>';

    const { ok, data } = await apiCall('/admin/appointments/', 'GET', null, true);
    if (!ok || !data) {
        container.innerHTML = '<div class="empty-state"><h3>Failed to load</h3></div>';
        return;
    }

    // API returns { upcoming: [], completed: [], all: [] }
    const allApts = data.all || [];
    if (!allApts.length) {
        container.innerHTML = '<div class="empty-state"><i class="fas fa-calendar-times"></i><h3>No appointments yet</h3></div>';
        return;
    }

    container.innerHTML = allApts.map(apt => {
        const s = apt.computed_status || apt.status;
        const dp = getDateParts(apt.appointment_date);
        return `
        <div class="appointment-card status-${s}">
            <div class="appt-date-box">
                <div class="day">${dp.day}</div>
                <div class="month">${dp.month}</div>
            </div>
            <div class="appt-info">
                <h3>${apt.patient_name} &rarr; Dr. ${apt.doctor_name}</h3>
                <p><i class="fas fa-stethoscope"></i>${apt.doctor_specialization}</p>
                <p><i class="fas fa-clock"></i>${(apt.appointment_time||'').slice(0,5)} &nbsp;&nbsp; <i class="fas fa-calendar"></i>${formatDate(apt.appointment_date)}</p>
                <p><i class="fas fa-credit-card"></i>Payment: <strong>${apt.payment_status?.toUpperCase()}</strong>${apt.payment_id ? ` &bull; ID: ${apt.payment_id}` : ''}</p>
                ${apt.report_file_url ? `<p><i class="fas fa-file-medical"></i> <a href="${apt.report_file_url}" target="_blank" style="color:var(--primary);">View Uploaded Report</a></p>` : ''}
            </div>
            <div class="appt-actions">
                <span class="status-badge status-${s}">${s.toUpperCase()}</span>
            </div>
        </div>`;
    }).join('');
}

async function viewDoctorApplication(id) {
    showLoading();
    const { ok, data } = await apiCall(`/admin/doctors/${id}/detail/`, 'GET', null, true);
    hideLoading();
    if (!ok) { showToast('Could not load doctor details', 'error'); return; }

    document.getElementById('appointmentDetails').innerHTML = `
        <h3><i class="fas fa-user-md"></i> Doctor Details</h3>
        <div style="display:flex;gap:16px;align-items:flex-start;margin-bottom:16px;flex-wrap:wrap;">
            ${data.photo_url ? `<img src="${data.photo_url}" style="width:90px;height:90px;border-radius:12px;object-fit:cover;border:2px solid var(--border);" onerror="this.style.display='none'">` : ''}
            <div>
                <p><strong>Name:</strong> ${data.name}</p>
                <p><strong>Email:</strong> ${data.email || 'N/A'}</p>
                <p><strong>Specialization:</strong> ${data.specialization}</p>
                <p><strong>Location:</strong> ${data.location || 'N/A'}</p>
                <p><strong>Fee:</strong> &#8377;${data.fee}</p>
                <p><strong>Status:</strong> ${data.is_approved ? '<span style="color:#22c55e;">Approved</span>' : '<span style="color:#f59e0b;">Pending</span>'}</p>
            </div>
        </div>
        <h3><i class="fas fa-file-alt"></i> Uploaded Documents</h3>
        <div style="display:flex;flex-direction:column;gap:8px;">
            <p>&#128247; <strong>Photo:</strong> ${data.photo_url ? `<a href="${data.photo_url}" target="_blank" style="color:var(--primary);text-decoration:underline;">View Photo</a>` : '<span style="color:#999;">Not uploaded</span>'}</p>
            <p>&#128196; <strong>Certificate:</strong> ${data.certificate_url ? `<a href="${data.certificate_url}" target="_blank" style="color:var(--primary);text-decoration:underline;">View Certificate</a>` : '<span style="color:#999;">Not uploaded</span>'}</p>
            <p>&#128203; <strong>NOC:</strong> ${data.noc_url ? `<a href="${data.noc_url}" target="_blank" style="color:var(--primary);text-decoration:underline;">View NOC</a>` : '<span style="color:#999;">Not uploaded</span>'}</p>
        </div>
        <div style="margin-top:12px;">
            <p><strong>Working Hours:</strong> ${data.work_start} &ndash; ${data.work_end}</p>
            <p><strong>Patients/Hour:</strong> ${data.patients_per_hour}</p>
        </div>
    `;
    document.getElementById('detailsModal').classList.add('show');
}

// ══════════════════════════════════════════════════════════════
// INITIALIZATION
// ══════════════════════════════════════════════════════════════
window.addEventListener('DOMContentLoaded', () => {
    if (loadSession()) {
        routeUser();
    } else {
        switchScreen('authScreen');
    }

    // Populate time dropdowns early (for doctor page)
    populateTimeDropdowns();
});