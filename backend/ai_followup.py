"""
AI-powered post-treatment follow-up message generator.

Flow:
- The dentist marks an appointment as treated.
- This module produces a draft follow-up message tailored to:
    * the service the client received (e.g. extraction, cleaning)
    * the client's age (derived from their date of birth) so the tone
      adjusts: warmer / simpler for elderly and children, clinical for
      working-age adults.
- The dentist reviews / edits the draft before sending. This human-in-the-loop
  step protects the client against AI hallucinations of medical advice.

Provider:
- If the environment variable OPENAI_API_KEY is set, the module calls the
  OpenAI Chat Completions API (model: gpt-4o-mini) to generate the message.
- Otherwise it falls back to a deterministic template-based generator so the
  system still works fully offline.

The module deliberately uses only Python's stdlib (urllib, json) so it works
in the same environment as the rest of the project (no extra pip installs).
"""

import json
import os
import urllib.request
import urllib.error
from datetime import date


# -------------------------------------------------------------------------
# Age helpers
# -------------------------------------------------------------------------

def calculate_age(dob):
    """Return the client's age in years, or None if dob is missing/invalid."""
    if not dob:
        return None
    try:
        if isinstance(dob, str):
            dob = date.fromisoformat(dob[:10])
        today = date.today()
        return today.year - dob.year - (
            (today.month, today.day) < (dob.month, dob.day)
        )
    except Exception:
        return None


def age_bucket(age):
    """Bucket the age so we can pick a tone profile."""
    if age is None:
        return 'adult'
    if age < 13:
        return 'child'
    if age < 20:
        return 'teen'
    if age >= 60:
        return 'senior'
    return 'adult'


TONE_PROFILES = {
    'child': (
        "Use a warm, gentle, encouraging tone. Use simple short sentences a "
        "young child (and their parent) can follow. Avoid technical words."
    ),
    'teen': (
        "Use a friendly, clear, slightly informal tone. Keep instructions easy "
        "to scan."
    ),
    'adult': (
        "Use a calm, clinical, professional tone. Instructions should be "
        "concise and precise."
    ),
    'senior': (
        "Use a warm, patient, reassuring tone. Use simple sentences and "
        "spell out instructions clearly. Avoid jargon."
    ),
}


# -------------------------------------------------------------------------
# Built-in fallback aftercare instructions (used both as a fallback and as
# grounding context for the LLM, so it cannot invent procedures it doesn't
# know).
# -------------------------------------------------------------------------

AFTERCARE_LIBRARY = {
    'extraction': [
        "Bite gently on the gauze for 30-45 minutes to help a clot form.",
        "Avoid eating hard, crunchy or very hot food for the next 24 hours.",
        "Do not smoke, drink alcohol, or use a straw for at least 48 hours.",
        "Do not rinse or spit forcefully today; tomorrow you can gently rinse with warm salt water.",
        "Some mild swelling and discomfort is normal. A cold compress on the cheek can help.",
    ],
    'filling': [
        "Avoid chewing on the treated side for the next 2 hours, until any numbness wears off.",
        "Mild sensitivity to hot or cold for a few days is normal.",
        "Continue your usual brushing and flossing, but be gentle around the filling.",
        "If your bite feels uneven after the numbness fades, please contact the clinic for a quick adjustment.",
    ],
    'cleaning': [
        "Your gums may feel a bit tender for the rest of the day; this will settle.",
        "Avoid very hot, very cold, or strongly coloured food and drinks (coffee, red wine) for the next few hours.",
        "Continue brushing twice a day and flossing once a day.",
        "Mild gum bleeding when flossing in the first 1-2 days is normal and will improve.",
    ],
    'checkup': [
        "No special aftercare is needed after today's check-up.",
        "Keep brushing twice a day and flossing once a day.",
        "Book your next routine check-up in about 6 months to keep your teeth healthy.",
    ],
    'root canal': [
        "Avoid chewing on the treated tooth until the permanent filling or crown is placed.",
        "Some tenderness for a few days is normal; over-the-counter pain relief usually helps.",
        "Continue brushing and flossing gently around the area.",
        "Contact the clinic if you have severe pain, swelling, or the temporary filling falls out.",
    ],
    'whitening': [
        "Avoid coffee, tea, red wine, dark sauces and tobacco for the next 24-48 hours.",
        "Some mild tooth sensitivity is normal and usually fades within a couple of days.",
        "Use a sensitivity toothpaste if needed.",
    ],
    'braces': [
        "Stick to soft foods for the next 24 hours while you get used to the braces.",
        "Avoid sticky, hard, or chewy foods that can damage the wires or brackets.",
        "Brush carefully around each bracket after meals; use the interdental brush we provided.",
    ],
}

SAFETY_FOOTER = (
    "If you experience severe pain, heavy bleeding that does not stop, "
    "significant swelling, or any other concerning symptom, please contact "
    "the clinic right away."
)


def _match_aftercare(service_name):
    """Find the best-matching aftercare list for a given service name."""
    if not service_name:
        return AFTERCARE_LIBRARY['checkup']
    name = service_name.lower()
    for key, instructions in AFTERCARE_LIBRARY.items():
        if key in name:
            return instructions
    # Default generic aftercare
    return [
        "Continue your normal brushing and flossing routine.",
        "Avoid very hard or sticky food for the rest of the day.",
        "Contact the clinic if you notice unusual pain or swelling.",
    ]


# -------------------------------------------------------------------------
# Template fallback (no API key required)
# -------------------------------------------------------------------------

def _template_message(client_name, service_name, age):
    bucket = age_bucket(age)
    instructions = _match_aftercare(service_name)

    if bucket == 'child':
        greeting = (
            f"Hi {client_name}! You did really well at the clinic today. "
            f"Here are a few easy things to remember after your {service_name}:"
        )
        sign_off = "Take care and keep smiling! - Your Dental Clinic Team"
    elif bucket == 'senior':
        greeting = (
            f"Dear {client_name}, thank you for visiting our clinic today. "
            f"Please find a few simple aftercare reminders for your {service_name} below:"
        )
        sign_off = "Take good care of yourself. - Your Dental Clinic Team"
    elif bucket == 'teen':
        greeting = (
            f"Hi {client_name}, thanks for coming in today. "
            f"Here's a quick aftercare guide for your {service_name}:"
        )
        sign_off = "- Your Dental Clinic Team"
    else:
        greeting = (
            f"Hello {client_name}, thank you for choosing our clinic. "
            f"Below are your post-treatment instructions for your {service_name}:"
        )
        sign_off = "Best regards, - Your Dental Clinic Team"

    body = "\n".join(f"- {line}" for line in instructions)
    return f"{greeting}\n\n{body}\n\n{SAFETY_FOOTER}\n\n{sign_off}"


# -------------------------------------------------------------------------
# OpenAI call (optional)
# -------------------------------------------------------------------------

def _call_openai(client_name, service_name, age):
    """Call OpenAI Chat Completions; return text or None on failure."""
    api_key = os.environ.get('OPENAI_API_KEY')
    if not api_key:
        return None

    bucket = age_bucket(age)
    tone = TONE_PROFILES[bucket]
    grounded_instructions = _match_aftercare(service_name)

    system_prompt = (
        "You are a helpful assistant for a dental clinic. You write short, "
        "personalised post-treatment follow-up messages for patients. "
        "STRICT RULES:\n"
        "1. Use ONLY the aftercare instructions provided in the user message. "
        "Do NOT invent new clinical advice, medications, dosages or diagnoses.\n"
        "2. Always include a clear safety line telling the patient to contact "
        "the clinic if they have severe pain, heavy bleeding, or unusual swelling.\n"
        "3. Keep the message under 180 words.\n"
        "4. Format: greeting, short intro, bulleted aftercare list, safety line, sign-off.\n"
        f"5. Tone: {tone}"
    )

    user_prompt = (
        f"Patient name: {client_name}\n"
        f"Patient age: {age if age is not None else 'unknown'} ({bucket})\n"
        f"Service received: {service_name}\n\n"
        f"Approved aftercare instructions (use these verbatim or lightly reworded):\n"
        + "\n".join(f"- {line}" for line in grounded_instructions)
        + "\n\nWrite the follow-up message now."
    )

    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.6,
        "max_tokens": 400,
    }

    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, ValueError) as e:
        print(f"[ai_followup] OpenAI call failed, falling back to template: {e}")
        return None


# -------------------------------------------------------------------------
# Public API
# -------------------------------------------------------------------------

def generate_followup(client_name, dob, service_name):
    """Generate a personalised follow-up message draft.

    Returns a dict: { 'message': str, 'source': 'ai' | 'template', 'age': int|None }
    """
    age = calculate_age(dob)

    ai_text = _call_openai(client_name or 'there', service_name or 'visit', age)
    if ai_text:
        return {'message': ai_text, 'source': 'ai', 'age': age}

    return {
        'message': _template_message(client_name or 'there', service_name or 'visit', age),
        'source': 'template',
        'age': age,
    }
