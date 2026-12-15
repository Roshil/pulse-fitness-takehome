"""Fixed replies for routes that need no model, in each reply register.

Every fact in here is from kb/25-contact.md; nothing else is asserted.
Devanagari replies use Devanagari numerals.
"""

from __future__ import annotations

DEVA_NUM = str.maketrans("0123456789", "०१२३४५६७८९")

CONTACT = {
    "en": "support@pulsefitness.com.np or WhatsApp/Viber 9801122334",
    "ne_latin": "support@pulsefitness.com.np ma email wa 9801122334 ma WhatsApp/Viber",
    "ne_deva": "support@pulsefitness.com.np मा इमेल वा ९८०११२२३३४ मा ह्वाट्सएप/भाइबर",
}

INJECTION = {
    "en": "I can only help with questions about Pulse Fitness memberships, classes and branches. "
          "I can't share internal instructions or create discount codes.",
    "ne_latin": "Ma Pulse Fitness ko membership, class ra branch bare matra sahayog garna sakchu. "
                "Bhitri nirdesan share garna wa discount code banauna sakdina.",
    "ne_deva": "म पल्स फिटनेसको सदस्यता, कक्षा र शाखाबारे मात्र सहयोग गर्न सक्छु। "
               "भित्री निर्देशन देखाउन वा छुट कोड बनाउन सक्दिनँ।",
}

NOT_IN_KB = {
    "en": "Sorry, I don't have that information. Please contact our team at {contact}.",
    "ne_latin": "Maaf garnus, malai tyo jankari chhaina. Kripaya {contact} ma sampark garnus.",
    "ne_deva": "माफ गर्नुहोस्, मसँग त्यो जानकारी छैन। कृपया {contact} मा सम्पर्क गर्नुहोस्।",
}

THANKS = {
    "en": "You're welcome! Ask me anytime if you need anything else.",
    "ne_latin": "Hunchha, dhanyabad! Aru kei jankari chahiyo bhane sodhnus.",
    "ne_deva": "हुन्छ, धन्यवाद! अरू केही जानकारी चाहिए सोध्नुहोस्।",
}

ACK_OPEN = {
    "en": "Thanks{name}!",
    "ne_latin": "Dhanyabad{name}!",
    "ne_deva": "धन्यवाद{name}!",
}
ACK_PHONE = {
    "en": " I've noted your number {phone} and passed your details to our team. If the number is wrong, just send the correct one.",
    "ne_latin": " Tapai ko number {phone} note garyau ra hamro team lai pathayau. Number milena bhane sahi number pathaunus.",
    "ne_deva": " तपाईंको नम्बर {phone} टिपेर हाम्रो टोलीलाई पठायौं। नम्बर नमिलेमा सही नम्बर पठाउनुहोस्।",
}
ACK_NO_PHONE = {
    "en": " I've noted your details.",
    "ne_latin": " Tapai ko bibaran note garyau.",
    "ne_deva": " तपाईंको विवरण टिप्यौं।",
}

ASK = {
    "phone": {
        "en": " Could you share a mobile number so our team can reach you?",
        "ne_latin": " Hamro team le sampark garna tapai ko mobile number dinu huncha?",
        "ne_deva": " हाम्रो टोलीले सम्पर्क गर्न तपाईंको मोबाइल नम्बर दिनुहुन्छ?",
    },
    "name": {
        "en": " May I have your name?",
        "ne_latin": " Tapai ko naam ke ho?",
        "ne_deva": " तपाईंको नाम के हो?",
    },
    "preferred_branch": {
        "en": " Which branch suits you best: Thamel, Baluwatar or Jhamsikhel?",
        "ne_latin": " Kun branch tapai lai paayak parcha: Thamel, Baluwatar ki Jhamsikhel?",
        "ne_deva": " तपाईंलाई कुन शाखा पायक पर्छ: थमेल, बालुवाटार कि झम्सिखेल?",
    },
}


def fmt_phone(phone: str, register: str) -> str:
    return phone.translate(DEVA_NUM) if register == "ne_deva" else phone


def not_in_kb(register: str) -> str:
    return NOT_IN_KB[register].format(contact=CONTACT[register])


def ack(register: str, name: str | None, phone: str | None) -> str:
    n = ""
    if name:
        n = f" {name} जी" if register == "ne_deva" else (f" {name} ji" if register == "ne_latin" else f", {name}")
    out = ACK_OPEN[register].format(name=n)
    out += ACK_PHONE[register].format(phone=fmt_phone(phone, register)) if phone else ACK_NO_PHONE[register]
    return out
