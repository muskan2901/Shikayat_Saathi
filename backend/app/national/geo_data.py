"""Demo geography: 11 states, 2–4 districts each, a few areas per district.

State codes are the real LGD state codes. District codes are illustrative (Indore = 435 as in doc 02);
replace them with a full LGD import before any real use. Area codes ≥ 9,000,000 are locally minted
(source = "local"), as doc 02 §1.1 allows for wards that LGD does not list.

Tuple layout:
  state:    (lgd_code, iso, name_en, name_hi, aliases)
  district: (lgd_code, state_code, name_en, name_hi, aliases, [areas])
  area:     (code, kind, name_en, name_hi, aliases, pincodes)
"""

STATES = [
    (23, "MP", "Madhya Pradesh", "मध्य प्रदेश", ["mp", "madhya pradesh"]),
    (27, "MH", "Maharashtra", "महाराष्ट्र", ["maharashtra"]),
    (9, "UP", "Uttar Pradesh", "उत्तर प्रदेश", ["up", "uttar pradesh"]),
    (29, "KA", "Karnataka", "कर्नाटक", ["karnataka"]),
    (8, "RJ", "Rajasthan", "राजस्थान", ["rajasthan"]),
    (10, "BR", "Bihar", "बिहार", ["bihar"]),
    (33, "TN", "Tamil Nadu", "तमिलनाडु", ["tamil nadu", "tamilnadu"]),
    (36, "TG", "Telangana", "तेलंगाना", ["telangana"]),
    (7, "DL", "Delhi", "दिल्ली", ["delhi", "dilli", "ncr"]),
    (24, "GJ", "Gujarat", "गुजरात", ["gujarat"]),
    (19, "WB", "West Bengal", "पश्चिम बंगाल", ["west bengal", "bengal"]),
]

W = "ward"

DISTRICTS = [
    # Madhya Pradesh
    (435, 23, "Indore", "इंदौर", ["indor", "indaur"], [
        (9000371, W, "Vijay Nagar", "विजय नगर", ["vijaynagar", "vijay nagar", "scheme 54", "scheme no 54", "विजयनगर"], ["452010"]),
        (9000372, W, "Bhagirathpura", "भागीरथपुरा", ["bhagirathpura", "bhagirath pura"], ["452003"]),
        (9000373, W, "Palasia", "पलासिया", ["palasia", "palasiya", "geeta bhawan"], ["452001"]),
        (9000374, W, "Rajwada", "राजवाड़ा", ["rajwada", "rajbada"], ["452002"]),
    ]),
    (416, 23, "Bhopal", "भोपाल", ["bhopal"], [
        (9000401, W, "Arera Colony", "अरेरा कॉलोनी", ["arera colony", "arera"], ["462016"]),
        (9000402, W, "MP Nagar", "एमपी नगर", ["mp nagar", "m p nagar"], ["462011"]),
        (9000403, W, "Kolar Road", "कोलार रोड", ["kolar", "kolar road"], ["462042"]),
    ]),
    (449, 23, "Jabalpur", "जबलपुर", ["jabalpur"], [
        (9000411, W, "Napier Town", "नेपियर टाउन", ["napier town"], ["482001"]),
        (9000412, W, "Adhartal", "अधारताल", ["adhartal"], ["482004"]),
    ]),
    (433, 23, "Gwalior", "ग्वालियर", ["gwalior"], [
        (9000421, W, "Lashkar", "लश्कर", ["lashkar"], ["474009"]),
        (9000422, W, "Morar", "मुरार", ["morar"], ["474006"]),
    ]),
    # Maharashtra
    (519, 27, "Mumbai Suburban", "मुंबई उपनगर", ["mumbai", "bombay", "मुंबई", "बंबई"], [
        (9000501, W, "Andheri East", "अंधेरी पूर्व", ["andheri east", "andheri"], ["400069"]),
        (9000502, W, "Bandra West", "बांद्रा पश्चिम", ["bandra west", "bandra"], ["400050"]),
        (9000503, W, "Borivali", "बोरीवली", ["borivali"], ["400066"]),
    ]),
    (521, 27, "Pune", "पुणे", ["pune", "poona"], [
        (9000511, W, "Kothrud", "कोथरुड", ["kothrud"], ["411038"]),
        (9000512, W, "Hadapsar", "हडपसर", ["hadapsar"], ["411028"]),
        (9000513, W, "Shivajinagar", "शिवाजीनगर", ["shivajinagar", "shivaji nagar"], ["411005"]),
    ]),
    (505, 27, "Nagpur", "नागपुर", ["nagpur"], [
        (9000521, W, "Sitabuldi", "सीताबर्डी", ["sitabuldi", "sitabardi"], ["440012"]),
        (9000522, W, "Dharampeth", "धरमपेठ", ["dharampeth"], ["440010"]),
    ]),
    # Uttar Pradesh
    (162, 9, "Lucknow", "लखनऊ", ["lucknow", "lakhnau"], [
        (9000601, W, "Gomti Nagar", "गोमती नगर", ["gomti nagar", "gomtinagar"], ["226010"]),
        (9000602, W, "Aminabad", "अमीनाबाद", ["aminabad"], ["226018"]),
        (9000603, W, "Alambagh", "आलमबाग", ["alambagh"], ["226005"]),
    ]),
    (151, 9, "Gautam Buddha Nagar", "गौतम बुद्ध नगर", ["noida", "नोएडा", "greater noida", "gautam buddh nagar"], [
        (9000611, W, "Sector 62", "सेक्टर 62", ["sector 62", "sector-62"], ["201309"]),
        (9000612, W, "Sector 18", "सेक्टर 18", ["sector 18", "sector-18"], ["201301"]),
    ]),
    (190, 9, "Varanasi", "वाराणसी", ["varanasi", "banaras", "benares", "kashi", "बनारस"], [
        (9000621, W, "Lanka", "लंका", ["lanka"], ["221005"]),
        (9000622, W, "Sigra", "सिगरा", ["sigra"], ["221010"]),
    ]),
    (164, 9, "Kanpur Nagar", "कानपुर नगर", ["kanpur", "कानपुर"], [
        (9000631, W, "Kidwai Nagar", "किदवई नगर", ["kidwai nagar"], ["208011"]),
        (9000632, W, "Swaroop Nagar", "स्वरूप नगर", ["swaroop nagar", "swarup nagar"], ["208002"]),
    ]),
    # Karnataka
    (572, 29, "Bengaluru Urban", "बेंगलुरु शहरी", ["bengaluru", "bangalore", "बेंगलुरु", "बैंगलोर"], [
        (9000701, W, "Koramangala", "कोरमंगला", ["koramangala", "koramangala 5th block"], ["560034"]),
        (9000702, W, "Whitefield", "व्हाइटफ़ील्ड", ["whitefield"], ["560066"]),
        (9000703, W, "Jayanagar", "जयनगर", ["jayanagar", "jaya nagar"], ["560041"]),
    ]),
    (577, 29, "Mysuru", "मैसूरु", ["mysuru", "mysore", "मैसूर"], [
        (9000711, W, "Vijayanagar", "विजयनगर (मैसूरु)", ["vijayanagar"], ["570017"]),
        (9000712, W, "Kuvempunagar", "कुवेंपुनगर", ["kuvempunagar", "kuvempu nagar"], ["570023"]),
    ]),
    # Rajasthan
    (110, 8, "Jaipur", "जयपुर", ["jaipur", "pink city"], [
        (9000801, W, "Malviya Nagar", "मालवीय नगर", ["malviya nagar"], ["302017"]),
        (9000802, W, "Vaishali Nagar", "वैशाली नगर", ["vaishali nagar"], ["302021"]),
        (9000803, W, "Mansarovar", "मानसरोवर", ["mansarovar"], ["302020"]),
    ]),
    (112, 8, "Jodhpur", "जोधपुर", ["jodhpur"], [
        (9000811, W, "Sardarpura", "सरदारपुरा", ["sardarpura"], ["342003"]),
        (9000812, W, "Ratanada", "रातानाडा", ["ratanada"], ["342001"]),
    ]),
    # Bihar
    (230, 10, "Patna", "पटना", ["patna"], [
        (9000901, W, "Kankarbagh", "कंकड़बाग", ["kankarbagh"], ["800020"]),
        (9000902, W, "Boring Road", "बोरिंग रोड", ["boring road"], ["800001"]),
        (9000903, W, "Rajendra Nagar", "राजेंद्र नगर", ["rajendra nagar"], ["800016"]),
    ]),
    (213, 10, "Gaya", "गया", ["gaya"], [
        (9000911, W, "Bodh Gaya", "बोधगया", ["bodh gaya", "bodhgaya"], ["824231"]),
        (9000912, W, "Manpur", "मानपुर", ["manpur"], ["823003"]),
    ]),
    # Tamil Nadu
    (603, 33, "Chennai", "चेन्नई", ["chennai", "madras", "मद्रास"], [
        (9001001, W, "Velachery", "वेलाचेरी", ["velachery"], ["600042"]),
        (9001002, W, "T Nagar", "टी नगर", ["t nagar", "t. nagar", "thyagaraya nagar"], ["600017"]),
        (9001003, W, "Adyar", "अड्यार", ["adyar"], ["600020"]),
    ]),
    (632, 33, "Coimbatore", "कोयंबटूर", ["coimbatore", "kovai"], [
        (9001011, W, "RS Puram", "आरएस पुरम", ["rs puram", "r s puram"], ["641002"]),
        (9001012, W, "Gandhipuram", "गांधीपुरम", ["gandhipuram"], ["641012"]),
    ]),
    # Telangana
    (536, 36, "Hyderabad", "हैदराबाद", ["hyderabad", "hyd"], [
        (9001101, W, "Madhapur", "माधापुर", ["madhapur", "hitech city"], ["500081"]),
        (9001102, W, "Secunderabad", "सिकंदराबाद", ["secunderabad"], ["500003"]),
        (9001103, W, "Charminar", "चारमीनार", ["charminar"], ["500002"]),
    ]),
    (539, 36, "Warangal", "वारंगल", ["warangal", "hanamkonda district"], [
        (9001111, W, "Hanamkonda", "हनमकोंडा", ["hanamkonda", "hanumakonda"], ["506001"]),
        (9001112, W, "Kazipet", "काज़ीपेट", ["kazipet"], ["506003"]),
    ]),
    # Delhi
    (77, 7, "New Delhi", "नई दिल्ली", ["new delhi", "नई दिल्ली"], [
        (9001201, W, "Lajpat Nagar", "लाजपत नगर", ["lajpat nagar"], ["110024"]),
        (9001202, W, "Connaught Place", "कनॉट प्लेस", ["connaught place", "cp"], ["110001"]),
        (9001203, W, "Karol Bagh", "करोल बाग", ["karol bagh"], ["110005"]),
    ]),
    (79, 7, "South Delhi", "दक्षिण दिल्ली", ["south delhi"], [
        (9001211, W, "Saket", "साकेत", ["saket"], ["110017"]),
        (9001212, W, "Hauz Khas", "हौज़ ख़ास", ["hauz khas"], ["110016"]),
    ]),
    # Gujarat
    (438, 24, "Ahmedabad", "अहमदाबाद", ["ahmedabad", "amdavad"], [
        (9001301, W, "Satellite", "सैटेलाइट", ["satellite"], ["380015"]),
        (9001302, W, "Maninagar", "मणिनगर", ["maninagar"], ["380008"]),
        (9001303, W, "Navrangpura", "नवरंगपुरा", ["navrangpura"], ["380009"]),
    ]),
    (462, 24, "Surat", "सूरत", ["surat"], [
        (9001311, W, "Adajan", "अडाजण", ["adajan"], ["395009"]),
        (9001312, W, "Varachha", "वराछा", ["varachha"], ["395006"]),
    ]),
    # West Bengal
    (341, 19, "Kolkata", "कोलकाता", ["kolkata", "calcutta", "कलकत्ता"], [
        (9001401, W, "Salt Lake", "सॉल्ट लेक", ["salt lake", "salt lake sector v", "bidhannagar", "sector v"], ["700091"]),
        (9001402, W, "Park Street", "पार्क स्ट्रीट", ["park street"], ["700016"]),
        (9001403, W, "Gariahat", "गड़ियाहाट", ["gariahat"], ["700019"]),
    ]),
    (327, 19, "Darjeeling", "दार्जिलिंग", ["darjeeling", "siliguri district"], [
        (9001411, W, "Siliguri", "सिलीगुड़ी", ["siliguri"], ["734001"]),
        (9001412, W, "Darjeeling Town", "दार्जिलिंग शहर", ["darjeeling town", "mall road"], ["734101"]),
    ]),
]

# Distributing companies per state (electricity offices are named after them).
DISCOM = {
    23: "MP Paschim Kshetra Vidyut Vitaran Co. (MPPKVVCL)",
    27: "MSEDCL (Mahavitaran)",
    9: "UPPCL",
    29: "BESCOM",
    8: "Jaipur Vidyut Vitran Nigam",
    10: "South Bihar Power Distribution Co.",
    33: "TANGEDCO",
    36: "TSSPDCL",
    7: "BSES / TPDDL",
    24: "Gujarat DISCOM (UGVCL / DGVCL)",
    19: "WBSEDCL / CESC",
}
