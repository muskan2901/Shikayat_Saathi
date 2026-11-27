"""All user-facing text in English, Hindi and Hinglish.

Rules for this file:
- A question key ("q.*") contains exactly one "?". Every other string contains none, so each
  reply asks exactly one question.
- Nothing here may claim a complaint was sent to, received by or acted on by any authority.
"""

from app.domain import CONVERSATION_DISCLAIMER, Language

EN, HI, HL = Language.EN, Language.HI, Language.HINGLISH


def _s(en: str, hi: str, hl: str) -> dict[Language, str]:
    return {EN: en, HI: hi, HL: hl}


STRINGS: dict[str, dict[Language, str]] = {
    # ---------------------------------------------------------------- flow
    "greeting": _s(
        "Namaste! I'm Shikayat Saathi. I'll help you describe your complaint, one step at a time.",
        "नमस्ते! मैं शिकायत साथी हूँ। मैं एक-एक कदम में आपकी शिकायत लिखने में मदद करूँगा।",
        "Namaste! Main Shikayat Saathi hoon. Main ek-ek step mein aapki complaint likhne mein madad karunga.",
    ),
    "q.describe": _s(
        "What problem would you like to report?",
        "आप किस समस्या की शिकायत करना चाहते हैं?",
        "Aap kis problem ki complaint karna chahte hain?",
    ),
    "category_unclear": _s(
        "I'm not sure what kind of problem this is.",
        "मुझे पक्का नहीं पता कि यह किस तरह की समस्या है।",
        "Mujhe pakka nahi pata ki yeh kis tarah ki problem hai.",
    ),
    "q.category": _s(
        "Is it a municipal issue (roads, garbage, water, streetlights), electricity, cyber fraud, or a consumer complaint?",
        "क्या यह नगर निगम (सड़क, कूड़ा, पानी, स्ट्रीट लाइट), बिजली, साइबर फ्रॉड, या उपभोक्ता शिकायत है?",
        "Kya yeh municipal (sadak, kooda, paani, street light), bijli, cyber fraud, ya consumer complaint hai?",
    ),
    "category_set": _s(
        "Understood, this is a {category} complaint.",
        "समझ गया, यह {category} की शिकायत है।",
        "Samajh gaya, yeh {category} complaint hai.",
    ),
    "category_changed": _s(
        "I've changed the category to {category}.",
        "मैंने श्रेणी बदलकर {category} कर दी है।",
        "Maine category badal kar {category} kar di hai.",
    ),
    "fields_dropped": _s(
        "These earlier details don't apply to {category} and were removed: {labels}.",
        "ये पिछली जानकारी {category} पर लागू नहीं होती, इसलिए हटा दी गई: {labels}।",
        "Yeh pichli details {category} par laagu nahi hoti, isliye hata di gayi: {labels}.",
    ),
    "thanks": _s("Thank you.", "धन्यवाद।", "Dhanyavaad."),
    "optional_suffix": _s(
        "(Optional: say 'skip' if you don't have it.)",
        "(वैकल्पिक: न हो तो 'skip' या 'पता नहीं' कहें।)",
        "(Optional: na ho to 'skip' ya 'pata nahi' bolein.)",
    ),
    "skipped": _s("Okay, we'll skip that.", "ठीक है, इसे छोड़ देते हैं।", "Theek hai, ise skip karte hain."),
    "required": _s(
        "This detail is needed for the complaint. An approximate answer is fine.",
        "यह जानकारी शिकायत के लिए ज़रूरी है। अंदाज़े से बताना भी ठीक है।",
        "Yeh detail complaint ke liye zaroori hai. Andaaze se batana bhi theek hai.",
    ),
    "updated": _s(
        "Updated: {label} is now {value}.",
        "बदल दिया: {label} अब {value} है।",
        "Update kar diya: {label} ab {value} hai.",
    ),
    "fix_field": _s(
        "Okay, let's correct the {label}.",
        "ठीक है, {label} सही करते हैं।",
        "Theek hai, {label} sahi karte hain.",
    ),
    "q.which_field": _s(
        "Which detail would you like to change: {options}?",
        "आप कौन-सी जानकारी बदलना चाहते हैं: {options}?",
        "Aap kaunsi detail badalna chahte hain: {options}?",
    ),
    "or": _s("or", "या", "ya"),
    "not_understood": _s(
        "Sorry, I didn't understand that.",
        "माफ़ कीजिए, मैं समझ नहीं पाया।",
        "Maaf kijiye, main samajh nahi paaya.",
    ),
    "simpler": _s(
        "Let me put it more simply.",
        "मैं आसान शब्दों में पूछता हूँ।",
        "Main aasaan shabdon mein poochta hoon.",
    ),
    "summary_intro": _s(
        "I'd like to confirm your complaint:",
        "मैं आपकी शिकायत की पुष्टि करना चाहता हूँ:",
        "Main aapki complaint confirm karna chahta hoon:",
    ),
    "q.confirm": _s("Are these details correct?", "क्या ये विवरण सही हैं?", "Kya yeh details sahi hain?"),
    "confirm_hint": _s(
        "Say 'yes' to create the simulated ticket, 'change' to correct something, or 'cancel'.",
        "सिम्युलेटेड टिकट बनाने के लिए 'हाँ', कुछ बदलने के लिए 'बदलना है', या 'cancel' कहें।",
        "Simulated ticket banane ke liye 'haan', kuch badalne ke liye 'badalna hai', ya 'cancel' bolein.",
    ),
    "cancelled": _s(
        "Okay, I've cancelled this complaint. No ticket was created. Say 'start over' whenever you want to begin again.",
        "ठीक है, यह शिकायत रद्द कर दी गई। कोई टिकट नहीं बना। फिर से शुरू करने के लिए 'शुरू से' कहें।",
        "Theek hai, yeh complaint cancel kar di. Koi ticket nahi bana. Dobara shuru karne ke liye 'shuru se' bolein.",
    ),
    "already_cancelled": _s(
        "This conversation was cancelled and no ticket was created. Say 'start over' to begin a new complaint.",
        "यह बातचीत रद्द हो चुकी है और कोई टिकट नहीं बना। नई शिकायत के लिए 'शुरू से' कहें।",
        "Yeh conversation cancel ho chuki hai aur koi ticket nahi bana. Nayi complaint ke liye 'shuru se' bolein.",
    ),
    "restarted": _s(
        "Okay, I've cleared the earlier details. Let's start fresh.",
        "ठीक है, मैंने पिछली जानकारी हटा दी है। नए सिरे से शुरू करते हैं।",
        "Theek hai, maine pichli details hata di hain. Naye sire se shuru karte hain.",
    ),
    "already_completed": _s(
        "Your simulated ticket {ticket_id} has already been created. To report something else, please start a new conversation.",
        "आपका सिम्युलेटेड टिकट {ticket_id} पहले ही बन चुका है। कोई और शिकायत के लिए नई बातचीत शुरू करें।",
        "Aapka simulated ticket {ticket_id} pehle hi ban chuka hai. Kisi aur complaint ke liye nayi conversation shuru karein.",
    ),
    "ticket_retry": _s(
        "Sorry, your simulated ticket could not be finished last time, so none was created.",
        "माफ़ कीजिए, पिछली बार आपका सिम्युलेटेड टिकट पूरा नहीं बन पाया, इसलिए कोई टिकट नहीं बना।",
        "Maaf kijiye, pichhli baar aapka simulated ticket poora nahi ban paaya, isliye koi ticket nahi bana.",
    ),
    "ticket_created": _s(
        "Your simulated ticket has been created.",
        "आपका सिम्युलेटेड टिकट बन गया है।",
        "Aapka simulated ticket ban gaya hai.",
    ),
    "disclaimer": _s(
        CONVERSATION_DISCLAIMER,
        "यह शिकायत साथी डेमो के लिए बनाया गया सिम्युलेटेड टिकट है। आपकी शिकायत किसी भी सरकारी विभाग को नहीं भेजी गई है।",
        "Yeh Shikayat Saathi demo ke liye banaya gaya simulated ticket hai. Aapki complaint kisi bhi sarkari vibhag ko NAHI bheji gayi hai.",
    ),
    "not_provided": _s("Not provided", "नहीं दिया", "Nahi diya"),
    "label.ticket_id": _s("Ticket ID", "टिकट आईडी", "Ticket ID"),
    "label.priority": _s("Priority", "प्राथमिकता", "Priority"),
    "label.summary": _s("Summary", "सारांश", "Summary"),
    "label.next_steps": _s("What you can do next", "आगे आप क्या कर सकते हैं", "Aage aap kya kar sakte hain"),
    "since_today": _s("Since today", "आज से", "Aaj se"),
    "q.which_day.kal": _s(
        "By 'kal', do you mean yesterday or tomorrow?",
        "'कल' से आपका मतलब बीता हुआ कल (yesterday) है या आने वाला कल (tomorrow)?",
        "'Kal' se aapka matlab beeta hua kal (yesterday) hai ya aane wala kal (tomorrow)?",
    ),
    "q.which_day.parso": _s(
        "By 'parso', do you mean the day before yesterday or the day after tomorrow?",
        "'परसों' से आपका मतलब बीता हुआ परसों है या आने वाला परसों?",
        "'Parso' se aapka matlab beeta hua parso hai ya aane wala parso?",
    ),
    "action.day_past": _s("Past (yesterday)", "बीता हुआ", "Beeta hua"),
    "action.day_future": _s("Future (tomorrow)", "आने वाला", "Aane wala"),
    # ---------------------------------------------------------------- errors
    "err.invalid_amount": _s(
        "I couldn't understand the amount. Please say a number, like 15000 or 15 hazaar.",
        "मैं रकम नहीं समझ पाया। कृपया संख्या बताइए, जैसे 15000 या 15 हज़ार।",
        "Main amount samajh nahi paaya. Number bataiye, jaise 15000 ya 15 hazaar.",
    ),
    "err.amount_too_large": _s(
        "That amount seems too large. Please check it.",
        "यह रकम बहुत ज़्यादा लग रही है। कृपया जाँच लें।",
        "Yeh amount bahut zyada lag raha hai. Please check kar lijiye.",
    ),
    "err.invalid_date": _s(
        "I couldn't understand the date or time. You can say things like 'yesterday 9 PM', '2 hours ago' or '25/11/2025'.",
        "मैं तारीख या समय नहीं समझ पाया। आप 'आज सुबह 10 बजे', '2 घंटे पहले' या '25/11/2025' जैसा कह सकते हैं।",
        "Main date ya time samajh nahi paaya. Aap 'aaj subah 10 baje', '2 ghante pehle' ya '25/11/2025' jaisa bol sakte hain.",
    ),
    "err.future_date": _s(
        "That date is in the future.",
        "यह तारीख भविष्य की है।",
        "Yeh date future ki hai.",
    ),
    "err.too_old": _s(
        "That date seems too far in the past.",
        "यह तारीख बहुत पुरानी लग रही है।",
        "Yeh date bahut purani lag rahi hai.",
    ),
    "err.invalid_text": _s(
        "Please give a little more detail.",
        "कृपया थोड़ा और बताइए।",
        "Thoda aur detail mein bataiye.",
    ),
    "err.invalid_location": _s(
        "I couldn't understand the place. Please say the area and the city.",
        "मैं जगह नहीं समझ पाया। कृपया इलाका और शहर बताइए।",
        "Main jagah samajh nahi paaya. Area aur shehar ka naam bataiye.",
    ),
    "err.invalid_duration": _s(
        "Please tell me roughly how long, like '5 days' or '2 weeks'.",
        "कृपया अंदाज़े से बताइए, जैसे '5 दिन' या '2 हफ्ते'।",
        "Andaaze se bataiye, jaise '5 din' ya '2 hafte'.",
    ),
    "err.invalid_reference": _s(
        "That doesn't look like a transaction reference. It usually has 12 digits, or letters and numbers.",
        "यह ट्रांज़ैक्शन रेफरेंस जैसा नहीं लग रहा। इसमें आमतौर पर 12 अंक, या अक्षर और अंक होते हैं।",
        "Yeh transaction reference jaisa nahi lag raha. Ismein aam taur par 12 digit, ya letters aur numbers hote hain.",
    ),
    "err.invalid_consumer_number": _s(
        "That doesn't look like a consumer number. It is printed on your electricity bill.",
        "यह उपभोक्ता नंबर जैसा नहीं लग रहा। यह आपके बिजली बिल पर छपा होता है।",
        "Yeh consumer number jaisa nahi lag raha. Yeh aapke bijli bill par likha hota hai.",
    ),
    # ---------------------------------------------------------------- safety (no "?" allowed)
    "safety.hazard": _s(
        "Safety first: stay away from it and keep children and animals away. Do not touch any wire, pole or water near it. "
        "If anyone is hurt or in immediate danger, call 112 now. For a live electrical wire, also call your electricity "
        "provider's emergency number, printed on your electricity bill.",
        "पहले सुरक्षा: उससे दूर रहें और बच्चों व जानवरों को दूर रखें। किसी तार, खंभे या पास के पानी को न छुएँ। "
        "अगर कोई घायल है या तुरंत खतरे में है, तो अभी 112 पर कॉल करें। बिजली के खुले तार के लिए अपनी बिजली कंपनी के इमरजेंसी नंबर पर भी कॉल करें, जो बिजली बिल पर छपा होता है।",
        "Pehle safety: usse door rahiye aur bachchon aur jaanwaron ko door rakhiye. Kisi taar, khambe ya paas ke paani ko "
        "mat chhuiye. Agar koi ghayal hai ya turant khatre mein hai, to abhi 112 par call kijiye. Bijli ke khule taar ke "
        "liye apni bijli company ke emergency number par bhi call kijiye, jo bijli bill par likha hota hai.",
    ),
    "safety.emergency": _s(
        "If anyone is injured or in immediate danger, call 112 now. You don't need to finish this chat first.",
        "अगर कोई घायल है या तुरंत खतरे में है, तो अभी 112 पर कॉल करें। पहले यह बातचीत पूरी करना ज़रूरी नहीं है।",
        "Agar koi ghayal hai ya turant khatre mein hai, to abhi 112 par call kijiye. Pehle yeh chat poori karna zaroori nahi hai.",
    ),
    "safety.cyber_fraud": _s(
        "Act now: call the National Cyber Crime Helpline 1930 and report at https://cybercrime.gov.in/ . "
        "Also call your bank to block your card or UPI. Reporting quickly gives the best chance of stopping the money. "
        "You don't need to finish this chat first. This assistant cannot freeze money or contact the police.",
        "तुरंत कदम उठाएँ: राष्ट्रीय साइबर क्राइम हेल्पलाइन 1930 पर कॉल करें और https://cybercrime.gov.in/ पर रिपोर्ट करें। "
        "अपने बैंक को कॉल करके कार्ड या UPI ब्लॉक कराएँ। जल्दी रिपोर्ट करने से पैसे रुकने की संभावना सबसे ज़्यादा होती है। "
        "पहले यह बातचीत पूरी करना ज़रूरी नहीं है। यह सहायक पैसे फ्रीज़ नहीं कर सकता और न ही पुलिस से संपर्क कर सकता है।",
        "Turant action lijiye: National Cyber Crime Helpline 1930 par call kijiye aur https://cybercrime.gov.in/ par "
        "report kijiye. Apne bank ko call karke card ya UPI block karwaiye. Jaldi report karne se paise rukne ka chance "
        "sabse zyada hota hai. Pehle yeh chat poori karna zaroori nahi hai. Yeh assistant paise freeze nahi kar sakta aur "
        "police se contact nahi kar sakta.",
    ),
    "safety.sensitive": _s(
        "Never share an OTP, PIN, CVV, password or full card number with anyone, including this assistant. "
        "I have removed it from this conversation.",
        "OTP, PIN, CVV, पासवर्ड या पूरा कार्ड नंबर किसी के साथ साझा न करें, इस सहायक के साथ भी नहीं। मैंने इसे बातचीत से हटा दिया है।",
        "OTP, PIN, CVV, password ya poora card number kisi ke saath share mat kijiye, is assistant ke saath bhi nahi. "
        "Maine ise conversation se hata diya hai.",
    ),
    # ---------------------------------------------------------------- next steps (real public channels)
    "next.municipal": _s(
        "To file an official complaint, use your municipal corporation's helpline, app or website, or the national "
        "grievance portal https://pgportal.gov.in/ .",
        "आधिकारिक शिकायत के लिए अपने नगर निगम की हेल्पलाइन, ऐप या वेबसाइट, या राष्ट्रीय शिकायत पोर्टल https://pgportal.gov.in/ का उपयोग करें।",
        "Official complaint ke liye apne nagar nigam ki helpline, app ya website, ya national grievance portal "
        "https://pgportal.gov.in/ use kijiye.",
    ),
    "next.electricity": _s(
        "To file an official complaint, contact your electricity distribution company using the complaint number on "
        "your bill or its official app or website, and keep your consumer number ready.",
        "आधिकारिक शिकायत के लिए अपनी बिजली वितरण कंपनी से बिल पर छपे शिकायत नंबर या उसके आधिकारिक ऐप/वेबसाइट पर संपर्क करें, और उपभोक्ता नंबर तैयार रखें।",
        "Official complaint ke liye apni bijli company se bill par likhe complaint number ya unke official app/website "
        "par sampark kijiye, aur consumer number taiyaar rakhiye.",
    ),
    "next.cyber_fraud": _s(
        "If you haven't already, call 1930 and report at https://cybercrime.gov.in/ , and inform your bank.",
        "अगर अभी तक नहीं किया है, तो 1930 पर कॉल करें, https://cybercrime.gov.in/ पर रिपोर्ट करें और अपने बैंक को बताएँ।",
        "Agar abhi tak nahi kiya hai, to 1930 par call kijiye, https://cybercrime.gov.in/ par report kijiye aur apne bank ko bataiye.",
    ),
    "next.consumer": _s(
        "To file an official complaint, call the National Consumer Helpline 1915 or use https://consumerhelpline.gov.in/ .",
        "आधिकारिक शिकायत के लिए राष्ट्रीय उपभोक्ता हेल्पलाइन 1915 पर कॉल करें या https://consumerhelpline.gov.in/ का उपयोग करें।",
        "Official complaint ke liye National Consumer Helpline 1915 par call kijiye ya https://consumerhelpline.gov.in/ use kijiye.",
    ),
    "next.keep_ticket": _s(
        "Keep this simulated ticket ID only as a reference for the demo.",
        "यह सिम्युलेटेड टिकट आईडी केवल डेमो के संदर्भ के लिए रखें।",
        "Yeh simulated ticket ID sirf demo ke reference ke liye rakhiye.",
    ),
    # ---------------------------------------------------------------- actions
    "action.confirm": _s("Yes, confirm", "हाँ, पुष्टि करें", "Haan, confirm karo"),
    "action.correct": _s("Change details", "बदलना है", "Badalna hai"),
    "action.cancel": _s("Cancel", "रद्द करें", "Cancel karo"),
    "action.skip": _s("Skip", "छोड़ें", "Skip karo"),
    "action.start_over": _s("Start over", "शुरू से", "Shuru se"),
    # ---------------------------------------------------------------- categories & priority
    "cat.municipal": _s("municipal", "नगर निगम", "municipal"),
    "cat.electricity": _s("electricity", "बिजली", "bijli"),
    "cat.cyber_fraud": _s("cyber fraud", "साइबर फ्रॉड", "cyber fraud"),
    "cat.consumer": _s("consumer", "उपभोक्ता", "consumer"),
    "prio.low": _s("Low", "कम", "Low"),
    "prio.medium": _s("Medium", "मध्यम", "Medium"),
    "prio.high": _s("High", "उच्च", "High"),
    "prio.critical": _s("Critical", "गंभीर", "Critical"),
    # ---------------------------------------------------------------- field labels
    "label.category": _s("Category", "श्रेणी", "Category"),
    "label.issue_type": _s("Problem", "समस्या", "Problem"),
    "label.location": _s("Location", "जगह", "Location"),
    "label.duration": _s("Since when", "कब से", "Kab se"),
    "label.consumer_number": _s("Consumer number", "उपभोक्ता नंबर", "Consumer number"),
    "label.billing_period": _s("Bill period", "बिल की अवधि", "Bill ka mahina"),
    "label.fraud_type": _s("Type of fraud", "फ्रॉड का प्रकार", "Fraud ka type"),
    "label.amount": _s("Amount", "रकम", "Amount"),
    "label.incident_at": _s("When it happened", "कब हुआ", "Kab hua"),
    "label.transaction_ref": _s("Transaction reference", "ट्रांज़ैक्शन रेफरेंस", "Transaction reference"),
    "label.city": _s("City", "शहर", "Shehar"),
    "label.company": _s("Company or seller", "कंपनी या विक्रेता", "Company ya seller"),
    "label.product": _s("Product or service", "सामान या सेवा", "Product ya service"),
    "label.purchase_date": _s("Purchase date", "खरीद की तारीख", "Kharidne ki date"),
    "label.problem": _s("Problem", "समस्या", "Problem"),
    "label.resolution": _s("What you want", "आप क्या चाहते हैं", "Aap kya chahte hain"),
    # ---------------------------------------------------------------- questions (exactly one "?")
    "q.municipal.issue_type": _s(
        "What exactly is the problem: streetlight, garbage, water supply, waterlogging, drainage, road, or something else?",
        "समस्या क्या है: स्ट्रीट लाइट, कूड़ा, पानी की सप्लाई, जलभराव, नाली, सड़क, या कुछ और?",
        "Problem kya hai: street light, kooda, paani ki supply, paani bharna, naali, sadak, ya kuch aur?",
    ),
    "q.location": _s(
        "Where is this problem? Please tell me the area or ward, and the city.",
        "यह समस्या कहाँ है? इलाका या वार्ड, और शहर बताइए।",
        "Yeh problem kis area ya ward mein hai? Shehar ka naam bhi bataiye.",
    ),
    "q.duration": _s(
        "How long has this problem been going on?",
        "यह समस्या कब से है?",
        "Yeh problem kab se hai?",
    ),
    "q.electricity.issue_type": _s(
        "What is the electricity problem: power cut, wrong bill, meter issue, voltage problem, or something else?",
        "बिजली की क्या समस्या है: बिजली कटौती, गलत बिल, मीटर की समस्या, वोल्टेज, या कुछ और?",
        "Bijli ki kya problem hai: power cut, galat bill, meter ki problem, voltage, ya kuch aur?",
    ),
    "q.consumer_number": _s(
        "What is your electricity consumer number? It is printed on your bill.",
        "आपका बिजली उपभोक्ता नंबर क्या है? यह बिल पर छपा होता है।",
        "Aapka bijli consumer number kya hai? Yeh bill par likha hota hai.",
    ),
    "q.billing_period": _s(
        "Which month's bill is wrong?",
        "किस महीने का बिल गलत है?",
        "Kis mahine ka bill galat hai?",
    ),
    "q.fraud_type": _s(
        "How did the fraud happen: UPI or QR code, OTP call, fake link or KYC message, card, investment or job offer, or something else?",
        "फ्रॉड कैसे हुआ: UPI या QR कोड, OTP कॉल, नकली लिंक या KYC मैसेज, कार्ड, निवेश या नौकरी का ऑफर, या कुछ और?",
        "Fraud kaise hua: UPI ya QR code, OTP call, fake link ya KYC message, card, investment ya job offer, ya kuch aur?",
    ),
    "q.cyber_fraud.amount": _s(
        "How much money was lost? Say 0 if no money was taken.",
        "कितने पैसे गए? अगर पैसे नहीं गए तो 0 कहें।",
        "Kitne paise gaye? Agar paise nahi gaye to 0 bolein.",
    ),
    "q.incident_at": _s(
        "When did this happen? An approximate time is fine, like 'today 2 PM' or 'yesterday night'.",
        "यह कब हुआ? अंदाज़े से बताएँ, जैसे 'आज दोपहर 2 बजे' या '3 घंटे पहले'।",
        "Yeh kab hua? Andaaza bhi chalega, jaise 'aaj dopahar 2 baje' ya '3 ghante pehle'.",
    ),
    "q.transaction_ref": _s(
        "Do you have the UPI or transaction reference number? You can find it in your payment app or bank SMS.",
        "क्या आपके पास UPI या ट्रांज़ैक्शन रेफरेंस नंबर है? यह पेमेंट ऐप या बैंक SMS में मिलता है।",
        "Kya aapke paas UPI ya transaction reference number hai? Yeh payment app ya bank SMS mein milta hai.",
    ),
    "q.city": _s(
        "Which city or district are you in?",
        "आप किस शहर या ज़िले में हैं?",
        "Aap kis shehar ya zile mein hain?",
    ),
    "q.product": _s(
        "Which product or service is this about?",
        "यह किस सामान या सेवा के बारे में है?",
        "Yeh kis product ya service ke baare mein hai?",
    ),
    "q.company": _s(
        "Which company, brand or seller is it from?",
        "यह किस कंपनी, ब्रांड या विक्रेता का है?",
        "Yeh kis company, brand ya seller ka hai?",
    ),
    "q.problem": _s(
        "What went wrong: defective product, refund not received, delivery problem, overcharging, warranty refused, or something else?",
        "क्या गड़बड़ हुई: खराब सामान, रिफंड नहीं मिला, डिलीवरी की समस्या, ज़्यादा पैसे लिए, वारंटी से मना, या कुछ और?",
        "Kya gadbad hui: kharab product, refund nahi mila, delivery ki problem, zyada paise liye, warranty se mana, ya kuch aur?",
    ),
    "q.purchase_date": _s("When did you buy it?", "आपने इसे कब खरीदा?", "Aapne yeh kab kharida?"),
    "q.consumer.amount": _s("How much did you pay?", "आपने कितने पैसे दिए?", "Aapne kitne paise diye?"),
    "q.resolution": _s(
        "What would you like: refund, replacement, repair, compensation, or something else?",
        "आप क्या चाहते हैं: रिफंड, बदला हुआ सामान, मरम्मत, मुआवज़ा, या कुछ और?",
        "Aap kya chahte hain: refund, replacement, repair, muavza, ya kuch aur?",
    ),
    # ---------------------------------------------------------------- help (no "?")
    "help.category": _s(
        "Just tell me the type, for example 'electricity' or 'fraud'. You can also say 1, 2, 3 or 4.",
        "बस प्रकार बताइए, जैसे 'बिजली' या 'फ्रॉड'। आप 1, 2, 3 या 4 भी कह सकते हैं।",
        "Bas type bataiye, jaise 'bijli' ya 'fraud'. Aap 1, 2, 3 ya 4 bhi bol sakte hain.",
    ),
    "help.location": _s(
        "For example: 'Vijay Nagar, Indore' or 'Ward 12, Lucknow'.",
        "उदाहरण: 'विजय नगर, इंदौर' या 'वार्ड 12, लखनऊ'।",
        "Jaise: 'Vijay Nagar, Indore' ya 'Ward 12, Lucknow'.",
    ),
    "help.duration": _s(
        "For example: '5 days', '2 weeks' or 'since yesterday'.",
        "उदाहरण: '5 दिन', '2 हफ्ते' या 'कल से'।",
        "Jaise: '5 din', '2 hafte' ya 'kal se'.",
    ),
    "help.amount": _s(
        "Just the number is enough, for example '15000' or '15 hazaar'.",
        "बस संख्या बताइए, जैसे '15000' या '15 हज़ार'।",
        "Bas number bataiye, jaise '15000' ya '15 hazaar'.",
    ),
    "help.incident_at": _s(
        "For example: 'today 2 PM', '3 hours ago', 'yesterday night' or '25/11/2025'.",
        "उदाहरण: 'आज दोपहर 2 बजे', '3 घंटे पहले', 'कल रात को हुआ' या '25/11/2025'।",
        "Jaise: 'aaj dopahar 2 baje', '3 ghante pehle', 'kal raat ko hua' ya '25/11/2025'.",
    ),
    "help.purchase_date": _s(
        "For example: 'last week', '10 November' or '2 months ago'.",
        "उदाहरण: '10 नवंबर' या '2 महीने पहले'।",
        "Jaise: '10 November' ya '2 mahine pehle'.",
    ),
    "help.transaction_ref": _s(
        "It is a 12-digit number in your UPI app's payment details. Never share your OTP or PIN.",
        "यह आपके UPI ऐप में पेमेंट डिटेल में 12 अंकों का नंबर होता है। अपना OTP या PIN कभी न बताएँ।",
        "Yeh aapke UPI app mein payment details mein 12 digit ka number hota hai. Apna OTP ya PIN kabhi mat bataiye.",
    ),
    "help.consumer_number": _s(
        "It is printed near the top of your electricity bill.",
        "यह आपके बिजली बिल में ऊपर की ओर छपा होता है।",
        "Yeh aapke bijli bill mein upar ki taraf likha hota hai.",
    ),
    "help.generic": _s(
        "Answer in your own words. A short answer is fine.",
        "अपने शब्दों में जवाब दें। छोटा जवाब भी ठीक है।",
        "Apne shabdon mein jawab dijiye. Chhota jawab bhi theek hai.",
    ),
    "help.confirm": _s(
        "If everything above is right, say 'yes' and I'll create the simulated ticket. Say 'change' to fix a detail.",
        "अगर ऊपर सब सही है तो 'हाँ' कहें, मैं सिम्युलेटेड टिकट बना दूँगा। कुछ ठीक करना हो तो 'बदलना है' कहें।",
        "Agar upar sab sahi hai to 'haan' bolein, main simulated ticket bana dunga. Kuch theek karna ho to 'badalna hai' bolein.",
    ),
    # ---------------------------------------------------------------- choice labels
    "choice.issue_type.streetlight": _s("Streetlight not working", "स्ट्रीट लाइट खराब", "Street light kharab"),
    "choice.issue_type.garbage": _s("Garbage not collected", "कूड़ा नहीं उठा", "Kooda nahi utha"),
    "choice.issue_type.water_supply": _s("Water supply problem", "पानी की सप्लाई की समस्या", "Paani ki supply ki problem"),
    "choice.issue_type.waterlogging": _s("Waterlogging", "जलभराव", "Paani bharna"),
    "choice.issue_type.drainage": _s("Drain or sewer problem", "नाली या सीवर की समस्या", "Naali ya sewer ki problem"),
    "choice.issue_type.road": _s("Damaged road or pothole", "टूटी सड़क या गड्ढा", "Tooti sadak ya gaddha"),
    "choice.issue_type.stray_animals": _s("Stray animals", "आवारा जानवर", "Awara jaanwar"),
    "choice.issue_type.outage": _s("Power cut", "बिजली कटौती", "Power cut"),
    "choice.issue_type.billing": _s("Wrong electricity bill", "गलत बिजली बिल", "Galat bijli bill"),
    "choice.issue_type.meter": _s("Meter problem", "मीटर की समस्या", "Meter ki problem"),
    "choice.issue_type.voltage": _s("Voltage problem", "वोल्टेज की समस्या", "Voltage ki problem"),
    "choice.issue_type.hazard": _s("Dangerous wire or electrical hazard", "खतरनाक तार या बिजली का खतरा", "Khatarnak taar ya bijli ka khatra"),
    "choice.issue_type.connection": _s("New connection problem", "नए कनेक्शन की समस्या", "Naye connection ki problem"),
    "choice.fraud_type.upi_fraud": _s("UPI / QR code fraud", "UPI / QR कोड फ्रॉड", "UPI / QR code fraud"),
    "choice.fraud_type.otp_fraud": _s("OTP fraud", "OTP फ्रॉड", "OTP fraud"),
    "choice.fraud_type.phishing": _s("Fake link or KYC message", "नकली लिंक या KYC मैसेज", "Fake link ya KYC message"),
    "choice.fraud_type.card_fraud": _s("Card fraud", "कार्ड फ्रॉड", "Card fraud"),
    "choice.fraud_type.investment_scam": _s("Investment or job scam", "निवेश या नौकरी का धोखा", "Investment ya job scam"),
    "choice.fraud_type.online_shopping_fraud": _s("Online shopping fraud", "ऑनलाइन शॉपिंग फ्रॉड", "Online shopping fraud"),
    "choice.fraud_type.loan_app_fraud": _s("Loan app fraud", "लोन ऐप फ्रॉड", "Loan app fraud"),
    "choice.problem.defective": _s("Defective product", "खराब सामान", "Kharab product"),
    "choice.problem.refund": _s("Refund not received", "रिफंड नहीं मिला", "Refund nahi mila"),
    "choice.problem.delivery": _s("Delivery problem", "डिलीवरी की समस्या", "Delivery ki problem"),
    "choice.problem.overcharging": _s("Overcharged", "ज़्यादा पैसे लिए", "Zyada paise liye"),
    "choice.problem.warranty": _s("Warranty refused", "वारंटी से मना", "Warranty se mana"),
    "choice.problem.service": _s("Poor service", "खराब सेवा", "Kharab service"),
    "choice.resolution.refund": _s("Refund", "रिफंड", "Refund"),
    "choice.resolution.replacement": _s("Replacement", "सामान बदलना", "Replacement"),
    "choice.resolution.repair": _s("Repair", "मरम्मत", "Repair"),
    "choice.resolution.compensation": _s("Compensation", "मुआवज़ा", "Muavza"),
}

UNIT_WORDS = {
    "hour": {EN: ("hour", "hours"), HI: ("घंटा", "घंटे"), HL: ("ghanta", "ghante")},
    "day": {EN: ("day", "days"), HI: ("दिन", "दिन"), HL: ("din", "din")},
    "week": {EN: ("week", "weeks"), HI: ("हफ्ता", "हफ्ते"), HL: ("hafta", "hafte")},
    "month": {EN: ("month", "months"), HI: ("महीना", "महीने"), HL: ("mahina", "mahine")},
    "year": {EN: ("year", "years"), HI: ("साल", "साल"), HL: ("saal", "saal")},
}


def t(key: str, lang: Language, **kwargs: object) -> str:
    text = STRINGS[key][lang]
    return text.format(**kwargs) if kwargs else text


def has(key: str) -> bool:
    return key in STRINGS


def question_key(category: str, field_name: str) -> str:
    specific = f"q.{category}.{field_name}"
    return specific if specific in STRINGS else f"q.{field_name}"


def help_key(field_name: str) -> str:
    key = f"help.{field_name}"
    return key if key in STRINGS else "help.generic"
