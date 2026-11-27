// Interface labels only. Everything the assistant says comes from the backend.
import type { Language } from "../api/types";

export const LANGUAGES: { id: Language; label: string; speech: string; htmlLang: string }[] = [
  { id: "hi", label: "हिन्दी", speech: "hi-IN", htmlLang: "hi" },
  { id: "hinglish", label: "Hinglish", speech: "en-IN", htmlLang: "en-IN" },
  { id: "en", label: "English", speech: "en-IN", htmlLang: "en-IN" },
];

export function speechLang(lang: Language): string {
  return LANGUAGES.find((l) => l.id === lang)?.speech ?? "en-IN";
}

const STRINGS = {
  tagline: {
    en: "Tell us your problem in your own words.",
    hi: "अपनी समस्या अपने शब्दों में बताइए।",
    hinglish: "Apni problem apne shabdon mein bataiye.",
  },
  instructions: {
    en: "Tap the microphone and speak naturally, in Hindi, Hinglish or English. You can check and edit what we heard before sending. You can also type.",
    hi: "माइक दबाइए और आराम से बोलिए, हिन्दी, हिंग्लिश या अंग्रेज़ी में। भेजने से पहले आप सुना हुआ टेक्स्ट देख और बदल सकते हैं। आप टाइप भी कर सकते हैं।",
    hinglish: "Mic dabaiye aur aaram se boliye, Hindi, Hinglish ya English mein. Bhejne se pehle aap suna hua text dekh aur badal sakte hain. Aap type bhi kar sakte hain.",
  },
  language: { en: "Language", hi: "भाषा", hinglish: "Bhasha" },
  tapToSpeak: { en: "Tap to speak", hi: "बोलने के लिए दबाएँ", hinglish: "Bolne ke liye dabaiye" },
  listening: { en: "Listening… tap to stop", hi: "सुन रहे हैं… रोकने के लिए दबाएँ", hinglish: "Sun rahe hain… rokne ke liye dabaiye" },
  processing: { en: "Processing what you said…", hi: "आपकी बात समझ रहे हैं…", hinglish: "Aapki baat samajh rahe hain…" },
  micUnsupported: {
    en: "Voice input isn't available in this browser. Please type instead. Chrome on Android or desktop supports voice.",
    hi: "इस ब्राउज़र में आवाज़ से लिखना उपलब्ध नहीं है। कृपया टाइप करें। Android या कंप्यूटर पर Chrome में आवाज़ काम करती है।",
    hinglish: "Is browser mein voice input nahi hai. Please type kijiye. Android ya computer par Chrome mein voice kaam karti hai.",
  },
  micDenied: {
    en: "Microphone permission was denied. Allow microphone access in your browser settings, or type your message.",
    hi: "माइक की अनुमति नहीं मिली। ब्राउज़र सेटिंग में माइक की अनुमति दें, या अपना संदेश टाइप करें।",
    hinglish: "Mic ki permission nahi mili. Browser settings mein mic allow kijiye, ya apna message type kijiye.",
  },
  micNoSpeech: {
    en: "We didn't hear anything. Please try again or type.",
    hi: "हमें कुछ सुनाई नहीं दिया। दोबारा कोशिश करें या टाइप करें।",
    hinglish: "Humein kuch sunai nahi diya. Dobara try kijiye ya type kijiye.",
  },
  micNoDevice: {
    en: "No microphone was found. Please type your message.",
    hi: "कोई माइक नहीं मिला। कृपया अपना संदेश टाइप करें।",
    hinglish: "Koi mic nahi mila. Please apna message type kijiye.",
  },
  micNetwork: {
    en: "Voice recognition needs an internet connection. Please type, or try again.",
    hi: "आवाज़ पहचानने के लिए इंटरनेट चाहिए। कृपया टाइप करें या दोबारा कोशिश करें।",
    hinglish: "Voice pehchaanne ke liye internet chahiye. Type kijiye ya dobara try kijiye.",
  },
  micError: {
    en: "Voice input stopped unexpectedly. Please try again or type.",
    hi: "आवाज़ इनपुट अचानक रुक गया। दोबारा कोशिश करें या टाइप करें।",
    hinglish: "Voice input achanak ruk gaya. Dobara try kijiye ya type kijiye.",
  },
  checkTranscript: {
    en: "Check what we heard. Edit it if needed, then press Send.",
    hi: "जाँच लें कि हमने क्या सुना। ज़रूरत हो तो बदलें, फिर भेजें दबाएँ।",
    hinglish: "Check kijiye humne kya suna. Zaroorat ho to badliye, phir Send dabaiye.",
  },
  uncertain: {
    en: "We weren't sure we heard this correctly. Please check it carefully.",
    hi: "हमें पक्का नहीं कि हमने सही सुना। कृपया ध्यान से जाँच लें।",
    hinglish: "Humein pakka nahi ki humne sahi suna. Dhyan se check kar lijiye.",
  },
  heard: { en: "Heard so far", hi: "अब तक सुना", hinglish: "Ab tak suna" },
  typeHere: { en: "Type your message", hi: "अपना संदेश लिखें", hinglish: "Apna message likhiye" },
  send: { en: "Send", hi: "भेजें", hinglish: "Bhejiye" },
  thinking: { en: "Saathi is replying…", hi: "साथी जवाब दे रहा है…", hinglish: "Saathi jawab de raha hai…" },
  tryExample: { en: "Try an example", hi: "उदाहरण आज़माएँ", hinglish: "Example try kijiye" },
  you: { en: "You", hi: "आप", hinglish: "Aap" },
  saathi: { en: "Saathi", hi: "साथी", hinglish: "Saathi" },
  replay: { en: "Replay", hi: "फिर सुनें", hinglish: "Dobara suniye" },
  stop: { en: "Stop speaking", hi: "बोलना रोकें", hinglish: "Bolna rokiye" },
  mute: { en: "Mute voice", hi: "आवाज़ बंद करें", hinglish: "Awaaz band karein" },
  unmute: { en: "Turn voice on", hi: "आवाज़ चालू करें", hinglish: "Awaaz chalu karein" },
  noVoice: {
    en: "No voice is installed for this language on your device, so replies are shown as text only.",
    hi: "आपके डिवाइस में इस भाषा की आवाज़ नहीं है, इसलिए जवाब केवल लिखकर दिखाए जा रहे हैं।",
    hinglish: "Aapke device mein is bhasha ki awaaz nahi hai, isliye jawab sirf text mein dikh rahe hain.",
  },
  newComplaint: { en: "New complaint", hi: "नई शिकायत", hinglish: "Nayi complaint" },
  urgent: { en: "Urgent safety advice", hi: "ज़रूरी सुरक्षा सलाह", hinglish: "Zaroori safety salah" },
  callNumber: { en: "Call {n}", hi: "{n} पर कॉल करें", hinglish: "{n} par call karein" },
  openSite: { en: "Open {site}", hi: "{site} खोलें", hinglish: "{site} kholiye" },
  summaryTitle: { en: "Your complaint", hi: "आपकी शिकायत", hinglish: "Aapki complaint" },
  ticketTitle: { en: "Simulated ticket", hi: "सिम्युलेटेड टिकट", hinglish: "Simulated ticket" },
  ticketId: { en: "Ticket ID", hi: "टिकट आईडी", hinglish: "Ticket ID" },
  category: { en: "Category", hi: "श्रेणी", hinglish: "Category" },
  priority: { en: "Priority", hi: "प्राथमिकता", hinglish: "Priority" },
  nextSteps: { en: "What you can do next", hi: "आगे आप क्या कर सकते हैं", hinglish: "Aage aap kya kar sakte hain" },
  repliesLanguage: {
    en: "This complaint continues in its original language. Start a new complaint to switch fully.",
    hi: "यह शिकायत अपनी मूल भाषा में चलेगी। पूरी तरह भाषा बदलने के लिए नई शिकायत शुरू करें।",
    hinglish: "Yeh complaint apni original bhasha mein chalegi. Poori tarah bhasha badalne ke liye nayi complaint shuru kijiye.",
  },
  errorNetwork: {
    en: "Couldn't reach Shikayat Saathi. Check your connection and try again.",
    hi: "शिकायत साथी से जुड़ नहीं पाए। कनेक्शन जाँचें और दोबारा कोशिश करें।",
    hinglish: "Shikayat Saathi se connect nahi ho paaya. Connection check karke dobara try kijiye.",
  },
  retry: { en: "Try again", hi: "दोबारा कोशिश करें", hinglish: "Dobara try kijiye" },
  sessionExpired: {
    en: "Your previous conversation could not be found, so a new one will start.",
    hi: "आपकी पिछली बातचीत नहीं मिली, इसलिए नई बातचीत शुरू होगी।",
    hinglish: "Aapki pichhli conversation nahi mili, isliye nayi shuru hogi.",
  },
  voicePrivacy: {
    en: "Privacy: voice input uses your browser's speech service. In Chrome, your voice is sent to Google to turn it into text. Type instead if you prefer. This is a demo: complaints are simulated and not sent to any government department.",
    hi: "निजता: आवाज़ से लिखने के लिए आपके ब्राउज़र की स्पीच सेवा का उपयोग होता है। Chrome में आपकी आवाज़ टेक्स्ट में बदलने के लिए Google को भेजी जाती है। चाहें तो टाइप करें। यह डेमो है: शिकायतें सिम्युलेटेड हैं और किसी सरकारी विभाग को नहीं भेजी जातीं।",
    hinglish: "Privacy: voice input aapke browser ki speech service use karta hai. Chrome mein aapki awaaz text banane ke liye Google ko bheji jaati hai. Chahein to type kijiye. Yeh demo hai: complaints simulated hain aur kisi sarkari vibhag ko nahi bheji jaatin.",
  },
  noSecrets: {
    en: "Never share OTP, PIN, CVV or passwords, not even here.",
    hi: "OTP, PIN, CVV या पासवर्ड कभी साझा न करें, यहाँ भी नहीं।",
    hinglish: "OTP, PIN, CVV ya password kabhi share mat kijiye, yahan bhi nahi.",
  },
} as const;

export type UiKey = keyof typeof STRINGS;

export function ui(key: UiKey, lang: Language, vars: Record<string, string> = {}): string {
  return STRINGS[key][lang].replace(/\{(\w+)\}/g, (_, k: string) => vars[k] ?? `{${k}}`);
}
