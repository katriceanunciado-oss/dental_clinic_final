const API_URL = 'http://localhost:5000/api';

let loginLockTimer = null;
let loginLockedUntil = 0;

function getUserId() {
    return localStorage.getItem('user_id');
}


// ==========================================
// LOGIN ERROR AND FAILED ATTEMPT COUNTER
// ==========================================

function showLoginError(message, failedAttempts = null) {
    let errorBox = document.getElementById('login-error');

    if (!errorBox) {
        const heading = document.querySelector('.auth-card h3');

        if (!heading) return;

        errorBox = document.createElement('div');
        errorBox.id = 'login-error';

        errorBox.setAttribute('role', 'alert');
        errorBox.setAttribute('aria-live', 'assertive');

        heading.insertAdjacentElement('afterend', errorBox);
    }

    errorBox.style.cssText = `
        background: #fee2e2;
        color: #b91c1c;
        border: 1px solid #fca5a5;
        border-radius: 8px;
        padding: 12px 14px;
        margin: 14px 0;
        font-size: 13px;
        font-weight: 500;
        text-align: center;
        line-height: 1.7;
        white-space: pre-line;
    `;

    let errorMessage = message;

    const failures = Number(failedAttempts);

    if (Number.isInteger(failures) && failures > 0) {

        const attempt = ((failures - 1) % 3) + 1;
        const remaining = 3 - attempt;

        errorMessage += `\nFailed attempt: ${attempt} of 3`;
        errorMessage += `\nTotal failed attempts: ${failures}`;

        if (
            remaining > 0 &&
            loginLockedUntil <= Date.now()
        ) {
            errorMessage +=
                `\n${remaining} attempt${remaining === 1 ? '' : 's'} remaining before account lockout.`;
        }
    }

    errorBox.textContent = errorMessage;
    errorBox.hidden = false;
    errorBox.style.display = 'block';
}


// ==========================================
// CLEAR LOGIN ERROR
// ==========================================

function clearLoginError() {
    const errorBox = document.getElementById('login-error');

    if (errorBox) {
        errorBox.textContent = '';
        errorBox.hidden = true;
        errorBox.style.display = 'none';
    }
}


// ==========================================
// LIVE LOCKOUT COUNTDOWN
// ==========================================

function startLoginLockCountdown(seconds, failedAttempts = null) {

    if (loginLockTimer) {
        clearInterval(loginLockTimer);
    }

    loginLockedUntil = Date.now() + (seconds * 1000);

    const button = document.querySelector(
        '#login-form button[type="submit"]'
    );

    const countdown = document.getElementById(
        'login-lock-countdown'
    );

    const forgot = document.getElementById(
        'forgot-password-hint'
    );

    if (forgot) {
        forgot.hidden = false;
    }

    if (countdown) {
        countdown.hidden = true;
    }

    if (button) {
        button.disabled = true;
        button.style.opacity = '0.6';
        button.style.cursor = 'not-allowed';
    }

    function updateCountdown() {

        const remaining = Math.max(
            0,
            Math.ceil(
                (loginLockedUntil - Date.now()) / 1000
            )
        );

        if (remaining > 0) {

            showLoginError(
                `Account temporarily locked.\nPlease try again in ${remaining} second${remaining === 1 ? '' : 's'}.`,
                failedAttempts
            );

            if (button) {
                button.textContent = `Try again in ${remaining}s`;
            }

        } else {

            clearInterval(loginLockTimer);

            loginLockTimer = null;
            loginLockedUntil = 0;

            clearLoginError();

            if (button) {
                button.textContent = 'Loading CAPTCHA...';
            }

            loadCaptcha().finally(() => {
                if (button) {
                    button.disabled = false;
                    button.textContent = 'Login';
                    button.style.opacity = '1';
                    button.style.cursor = 'pointer';
                }
            });
        }
    }

    loginLockTimer = setInterval(updateCountdown, 1000);

    updateCountdown();
}


// ==========================================
// API REQUEST
// ==========================================

async function apiRequest(endpoint, method = 'GET', body = null) {

    const headers = {
        'Content-Type': 'application/json',
        'X-CSRF-Token': sessionStorage.getItem('csrf') || ''
    };

    let url = `${API_URL}${endpoint}`;

    if (method === 'GET' && getUserId()) {

        url += (url.includes('?') ? '&' : '?') +
            `user_id=${encodeURIComponent(getUserId())}`;
    }

    const options = {
        method,
        headers,
        credentials: 'same-origin'
    };

    if (body) {

        if (getUserId()) {
            body.user_id = getUserId();
        }

        options.body = JSON.stringify(body);
    }

    const response = await fetch(url, options);

    if (
        response.status === 401 &&
        !['/login', '/register'].includes(endpoint)
    ) {

        localStorage.clear();
        sessionStorage.clear();

        window.location.href = 'index.html';

        return null;
    }

    if (response.ok) {

        const text = await response.text();

        return text ? JSON.parse(text) : {};
    }

    const err = await response.json().catch(() => ({}));


    // Handle login errors
    if (endpoint === '/login') {

        const forgot = document.getElementById(
            'forgot-password-hint'
        );

        // Show Forgot Password after 2 failed attempts
        if (forgot && err.show_forgot_password) {
            forgot.hidden = false;
        }

        // Progressive lockout countdown
        if (Number(err.remaining_seconds) > 0) {

            startLoginLockCountdown(
                Number(err.remaining_seconds),
                err.failed_attempts
            );

            return null;
        }

        // Display error and failed attempt counter
        showLoginError(
            err.error ||
            err.message ||
            'Login failed. Please try again.',

            err.failed_attempts
        );

        return null;
    }


    // Preserve alerts for other system functions
    if (response.status === 409) {

        alert(err.error || 'Conflict error');

        return null;
    }

    if (err.error) {
        alert(err.error);
    }

    return null;
}


// ==========================================
// LOGIN LOGIC
// ==========================================

async function handleLogin(e) {

    e.preventDefault();

    // Prevent login during account lockout
    if (loginLockedUntil > Date.now()) {
        return;
    }

    const button = document.querySelector(
        '#login-form button[type="submit"]'
    );

    if (button && button.disabled) {
        return;
    }

    clearLoginError();

    const email = document.getElementById('email').value.trim();

    const password = document.getElementById('password').value;

    const captcha = document.getElementById('captcha').value;

    const challenge_id = document.getElementById('challenge_id').value;


    // Check CAPTCHA
    if (!challenge_id) {

        showLoginError(
            'Please wait for the CAPTCHA to load.'
        );

        return;
    }

    if (!captcha.trim()) {

        showLoginError(
            'Please enter the CAPTCHA answer.'
        );

        return;
    }


    // Disable button while logging in
    if (button) {

        button.disabled = true;
        button.textContent = 'Logging in...';
    }

    let redirecting = false;

    try {

        const data = await apiRequest('/login', 'POST', {
            email,
            password,
            captcha,
            challenge_id
        });


        // Redirect to OTP verification
        if (data && data.otp_required) {

            clearLoginError();

            sessionStorage.setItem(
                'otp_purpose',
                'login'
            );

            redirecting = true;

            window.location.href = 'verify-otp.html';

            return;
        }


        // Show Forgot Password
        const forgot = document.getElementById(
            'forgot-password-hint'
        );

        if (
            forgot &&
            data &&
            data.show_forgot_password
        ) {

            forgot.hidden = false;
        }


        // Refresh CAPTCHA after failed login
        if (loginLockedUntil <= Date.now()) {

            await loadCaptcha();
        }

    } catch (error) {

        console.error('Login error:', error);

        showLoginError(
            'Unable to connect. Please try again.'
        );

    } finally {

        if (
            button &&
            !redirecting &&
            loginLockedUntil <= Date.now()
        ) {

            button.disabled = false;
            button.textContent = 'Login';
            button.style.opacity = '1';
            button.style.cursor = 'pointer';
        }
    }
}


// ==========================================
// CLEAR ERROR WHEN EDITING CREDENTIALS
// ==========================================

document.addEventListener('DOMContentLoaded', () => {

    const loginForm = document.getElementById('login-form');

    if (!loginForm) return;

    const emailInput = document.getElementById('email');

    const passwordInput = document.getElementById('password');


    function clearErrorIfUnlocked() {

        if (loginLockedUntil <= Date.now()) {

            clearLoginError();
        }
    }


    if (emailInput) {

        emailInput.addEventListener(
            'input',
            clearErrorIfUnlocked
        );
    }

    if (passwordInput) {

        passwordInput.addEventListener(
            'input',
            clearErrorIfUnlocked
        );
    }
});


// ==========================================
// CAPTCHA FUNCTION
// ==========================================

async function loadCaptcha() {

    const question = document.getElementById(
        'captcha-question'
    );

    const challenge = document.getElementById(
        'challenge_id'
    );

    const answer = document.getElementById(
        'captcha'
    );

    if (!question || !challenge) return;

    question.textContent = 'Loading...';

    challenge.value = '';

    if (answer) {
        answer.value = '';
    }

    try {

        const response = await fetch(
            '/api/security/captcha',
            {
                method: 'GET',
                cache: 'no-store'
            }
        );

        if (!response.ok) {

            throw new Error('Failed to load CAPTCHA');
        }

        const data = await response.json();

        if (!data.question || !data.challenge_id) {

            throw new Error('Invalid CAPTCHA response');
        }

        question.textContent = data.question;

        challenge.value = data.challenge_id;

        if (answer) {

            answer.value = '';
        }

    } catch (error) {

        question.textContent = 'Unable to load CAPTCHA';

        console.error('CAPTCHA error:', error);
    }
}


// ==========================================
// AUTOMATIC CAPTCHA LOADING
// ==========================================

function initializeCaptcha() {

    if (document.getElementById('captcha-question')) {

        loadCaptcha();
    }
}

if (document.readyState === 'loading') {

    document.addEventListener(
        'DOMContentLoaded',
        initializeCaptcha
    );

} else {

    initializeCaptcha();
}