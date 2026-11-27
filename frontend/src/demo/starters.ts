import type { Language } from "../api/types";

/**
 * Demo complaint openers. Each one is sent as the citizen's first message to the real
 * conversation API; nothing here is a scripted reply. backend/tests/test_demo_starters.py
 * checks that each opener is understood.
 */
export type Starter = { id: string; icon: string; title: Record<Language, string>; text: Record<Language, string> };

export const STARTERS: Starter[] = [
  {
    id: "streetlight",
    icon: "💡",
    title: { en: "Broken streetlight", hi: "खराब स्ट्रीट लाइट", hinglish: "Street light kharab" },
    text: {
      en: "The street light in my lane has not been working for a month.",
      hi: "मेरी गली की स्ट्रीट लाइट एक महीने से खराब है।",
      hinglish: "Meri gali ki street light ek mahine se band hai.",
    },
  },
  {
    id: "electricity_bill",
    icon: "🧾",
    title: { en: "Wrong electricity bill", hi: "गलत बिजली बिल", hinglish: "Bijli ka galat bill" },
    text: {
      en: "My electricity bill this month is 8,400 rupees, but it is usually around 1,200.",
      hi: "इस महीने मेरा बिजली का बिल 8,400 रुपये आया है, जबकि हमेशा 1,200 के आसपास आता है।",
      hinglish: "Is mahine bijli ka bill 8,400 rupaye aaya hai, jabki hamesha 1,200 ke aas-paas aata hai.",
    },
  },
  {
    id: "upi_fraud",
    icon: "📱",
    title: { en: "UPI fraud", hi: "UPI फ्रॉड", hinglish: "UPI fraud" },
    text: {
      en: "Someone sent me a QR code to receive money. When I scanned it, 15,000 rupees were debited from my account through UPI.",
      hi: "किसी ने पैसे भेजने के नाम पर QR कोड भेजा। स्कैन करते ही UPI से मेरे खाते से 15,000 रुपये कट गए।",
      hinglish: "Kisi ne paise bhejne ke naam par QR code bheja. Scan karte hi UPI se mere account se 15,000 rupaye kat gaye.",
    },
  },
  {
    id: "waterlogging",
    icon: "🌧️",
    title: { en: "Waterlogging", hi: "जलभराव", hinglish: "Paani bharna" },
    text: {
      en: "Our street has been waterlogged for 3 days after the rain and the water is not draining.",
      hi: "बारिश के बाद हमारी गली में 3 दिन से पानी भरा है और निकल नहीं रहा।",
      hinglish: "Baarish ke baad hamari gali mein 3 din se paani bhar gaya hai aur nikal nahi raha.",
    },
  },
];
