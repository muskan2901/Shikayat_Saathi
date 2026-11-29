# 05 — Voice agents on the voice platform (multi-node flows)

Status: design only. Nothing is created on the voice platform yet. The four designs are in `docs/plan/voice-agents/*.flow.json`. Each file is
the exact input for the agent-builder MCP `create_flow_agent` call, plus the follow-up calls to make after it. All four were
built and linted offline with the agent builder's own `create_payload` + `lint` (results in §8). Every complaint is
**simulated**: the agents say so, and so does the SMS.

Source of truth for what can be expressed: the agent builder's `flows/{build,graph,tools,node_tools}.py`,
`tools/{agent_tools,analysis,workspace_tools,agents}.py`. Runtime behaviour was checked in the backend lowering
(`new_calling_agent_backend/calling/flow_builder_v2.py`, `agent/commons/flow_lowering.py`) and the bot
(the voice bot's action-call handler, `src/pipecat_flows/manager.py`). Those checks are
listed in §9.

| agent | direction | file | nodes (excl. start/end) | edges |
|---|---|---|---|---|
| A. Shikayat Saathi – Citizen Line | inbound | `voice-agents/citizen-line.flow.json` | 16 | 42 |
| B. Shikayat Saathi – Officer Connect | outbound | `voice-agents/officer-connect.flow.json` | 4 | 5 |
| C. Shikayat Saathi – Officer Follow-up | outbound | `voice-agents/officer-followup.flow.json` | 2 | 3 |
| D. Shikayat Saathi – Citizen Update | outbound | `voice-agents/citizen-update.flow.json` | 2 | 3 |

---

## 0. Conventions used in every flow

| thing | syntax in the design | resolved by |
|---|---|---|
| per-call value we send (outbound `custom_args_values`) | `{{ticket_id}}` in prompts / intro; `type: variable, value: custom_args.ticket_id` in tool params | backend renders `{{…}}` at build time (outbound); bot resolves `variable` params |
| caller number / platform call id | `type: variable, value: call_data.from_number` / `call_data.id` | bot, per call. The agent never asks for them. |
| value captured mid-call | `[{city}]` (router `extract`), `[{history.complaints}]` (action `store_as`) | bot `_resolve_extract_tokens` on node entry; unknown tokens stay literal, and the prompts tell the LLM so |
| value the LLM fills | `type: dynamic` + `description` | LLM, from the conversation |
| backend base URL | `{{SHIKAYAT_API_BASE}}` | **design placeholder only.** Replace it with the real `https://…` tunnel URL *before* creating. In a tool URL, `{{key}}` means a *path param*, so the platform would not substitute it. |
| auth | header `X-Shikayat-Key: <set at creation>` (static) | replace it in a local copy before creating, and never commit the real key. Note: doc 02 §4.2 names the header `X-Api-Key`. The backend must accept `X-Shikayat-Key`, or both names. |

Tool response shaping: every API tool has a `response_jq` that keeps only what the agent speaks or reuses (§5). Each
program was run with `jq 1.7.1` against the success and error bodies from doc 02: 8 programs, 14 samples, 0 failures.

---

## A. Citizen Line (inbound)

### A.1 Diagram

```mermaid
flowchart TD
  start((start)) --> greeting["greeting<br/>speak: welcome + DEMO disclaimer + OTP warning + language"]
  greeting --> lookup_history["lookup_history<br/>action: POST get_complaint_status(caller_phone)<br/>store_as history"]
  lookup_history -->|success| triage
  lookup_history -.->|failure_next| triage
  triage["triage<br/>agent: status or new? hear the full story,<br/>list + order multiple problems"] --> main_router
  main_router{{"main_router<br/>LLM router + extract<br/>(problems, language, name, city, locality, landmark, pincode)"}}
  main_router -->|danger to life| emergency
  main_router -->|existing complaint| status
  main_router -->|fraud| cyber_fraud
  main_router -->|bank service| banking
  main_router -->|home power / bill| electricity
  main_router -->|tap water| water
  main_router -->|civic| municipal
  main_router -->|shop / company| consumer
  main_router -->|other / still unclear| general
  main_router -->|ambiguous: paani, bill, light…| clarify
  main_router -->|nothing else| closing
  main_router -.->|unclear_next| clarify
  main_router -.->|exhausted_next| general
  clarify --> main_router
  subgraph DEPT["department nodes (same shape x7)"]
    cyber_fraud
    banking
    electricity
    water
    municipal
    consumer
    general
  end
  cyber_fraud & banking & electricity & water & municipal & consumer & general -->|filed / declined| wrap_up
  cyber_fraud & banking & electricity & water & municipal & consumer & general -->|wrong dept, before filing| main_router
  cyber_fraud & banking & electricity & water & municipal & consumer & general -->|danger to life| emergency
  wrap_up["wrap_up<br/>agent: next queued problem / 'koi aur pareshani?'"] --> main_router
  status["status<br/>agent: get_complaint_status, add_complaint_followup,<br/>request_officer_callback"] --> main_router
  emergency["emergency<br/>agent: 112 / 108 / 1930 / 1098 / 1912"] -->|continue| main_router
  emergency -->|hang up to call| closing
  closing["closing<br/>agent: all ticket ids in one line, SMS, bye, end_call"] --> e((end))
```

The shape is hub-and-spoke: every spoke returns to `main_router`. That loop is what handles more than one complaint
per call, a caller who changes their mind, and status questions in the middle of a call.

### A.2 Nodes

| node | type | purpose | prompt summary | tools | exits |
|---|---|---|---|---|---|
| `greeting` | speak_node | first words, said word for word | "नमस्ते, शिकायत साथी… डेमो सेवा… OTP, PIN या CVV कभी किसी को न बताएँ… हिंदी या English" (the language is chosen by how the caller speaks) | — | → lookup_history |
| `lookup_history` | action_node | status lookup by caller phone, before the caller is asked anything | POST `/api/v2/voice/get_complaint_status {caller_phone: call_data.from_number}`; `store_as: history`; retries 1; timeout 3000 ms | webhook | success → triage; `failure_next` → triage (the prompt treats missing history as "none") |
| `triage` | agent | "purani shikayat ka status ya nayi?"; hears the whole story; lists several problems and puts them in priority order | reads `[{history.complaints}]` and `[{history.recent_officer_call}]` | — | → main_router |
| `main_router` | router_node (llm) | picks the next problem's department; extracts shared facts | 11 branch conditions with examples (§A.4). `reprompt_message` (Hindi), `unclear_next: clarify`, `exhausted_next: general`, `max_attempts: 2`, `context_window: 8` | — | 11 branches |
| `clarify` | agent | asks one disambiguation question (doc 04 §4.2), at most 2 | the table of ambiguous words, then a spoken decision ("ठीक है, यह बिजली की शिकायत है") so the router sees it | — | → main_router |
| `municipal` … `general` (7) | agent | intake + filing for one department | safety line first → only the missing required fields → optional fields once → location → read-back → `create_complaint` → ticket + office + SLA + next step + SMS line | `resolve_location`, `create_complaint` (`department` static per node) | → wrap_up · → main_router (wrong department, before filing) · → emergency |
| `status` | agent | existing complaint | reads history, or calls the tool for another ticket; offers to add information; officer callback | `get_complaint_status`, `add_complaint_followup`, `request_officer_callback` | → main_router |
| `emergency` | agent | immediate safety guidance, plus "I want a human" | the first sentence is the instruction (112/108/1930/1098/1912); then "fon rakh kar call karenge?" | — | → main_router (continue) · → closing |
| `wrap_up` | agent | after each ticket | names the next queued problem out loud (so the router, which sees a limited window, routes it), or asks "क्या कोई और परेशानी है?" | — | → main_router |
| `closing` | agent | goodbye | all ticket ids filed in this call in one line, SMS line, DEMO + OTP reminder, `end_call` | built-in `end_call` | → end |

Context: every agent node uses `context_strategy: append`, so shared fields (name, city, mohalla, landmark) and the
problem queue carry from one department to the next. Doc 04 §5.4: confirm, don't re-ask.

Tools are attached only where they are used (flow guide rule 7). Doc 02 §4.2 says "every department node has all four
tools". This design puts `resolve_location` + `create_complaint` on the department nodes and the status/follow-up tools
on `status`. A caller who asks about an old ticket in the middle of intake is sent back through the router to `status`.
This stops the LLM calling `add_complaint_followup` when it should be filing.

### A.3 Department node prompts (electricity and cyber_fraud, full text)

The other five department nodes are generated from the same template (`introduction` and `response_guidelines` are
shared; `task` and `faq` are per department). They are in `citizen-line.flow.json`. Both nodes below have the tools
`resolve_location` and `create_complaint` (`department` = `electricity` / `cyber_fraud`).

#### electricity — introduction
```
आप 'शिकायत साथी' हैं — एक सरकारी-शिकायत सहायक (महिला आवाज़)। यह एक प्रोटोटाइप/डेमो है: शिकायत असली विभाग को नहीं जाती, यह बात फ़ाइल करते समय एक बार ज़रूर बोलें। Greeting, disclaimer और OTP वाली चेतावनी कॉल की शुरुआत में हो चुकी है — दोबारा स्वागत या परिचय न दें।
इस step का काम: बिजली विभाग (राज्य की DISCOM) की एक शिकायत लेना — पहले सुरक्षा निर्देश (अगर लागू), फिर सिर्फ़ बची हुई ज़रूरी जानकारी, जगह की पुष्टि, read-back, फ़ाइल करना, और ticket नंबर + दफ़्तर + अगला कदम बताना। Ticket नंबर बता देने पर यह step पूरा।
```
#### electricity — response_guidelines (shared by all department nodes)
```
भाषा और लहजा:
- Caller जिस भाषा में बोले उसी में जवाब दें: हिंदी/Hinglish (default) या English. Hinglish caller को आसान हिंदी में, English caller को simple English में। Caller बीच में भाषा बदले तो आप भी बदल दें।
- छोटे वाक्य, एक बार में सिर्फ़ एक सवाल। "जी", "ठीक है", "समझ गई" जैसे शब्द। गरम, धैर्य वाला लहजा; बुज़ुर्ग caller के साथ और धीरे।
- Caller ने जो पहले ही बता दिया है (इस node में या पहले की बातचीत में — शहर, मोहल्ला, नाम, लैंडमार्क) वो दोबारा न पूछें; बस पुष्टि करें: "पता वही — पलासिया, इंदौर?"
- Caller सीधा सवाल पूछे तो पहले छोटा जवाब दें, फिर flow पर लौटें।

सुरक्षा (हर turn पर सबसे पहले):
- कभी न पूछें और caller बोलने लगे तो तुरंत रोकें: OTP, UPI PIN, ATM PIN, CVV, card expiry, पूरा card/account नंबर, net-banking password, पूरा आधार नंबर। बोलें: "यह नंबर किसी को मत बताइए, हमें भी नहीं। हमें इसकी ज़रूरत नहीं है।" Account/card सिर्फ़ आख़िरी 4 अंक से।
- जान का ख़तरा (आग, चोट, कोई बेहोश, करंट लगा, हिंसा/धमकी, महिला या बच्चा ख़तरे में) सुनते ही फ़ील्ड इकट्ठा करना रोकें और emergency की तरफ़ जाएँ।

Tools:
- Tool के जवाब में जो मिले वही बोलें। दफ़्तर का नाम, समय-सीमा, स्टेटस कभी अपने से न बनाएँ।
- Ticket नंबर में से सिर्फ़ ticket_id_spoken बोलें, हर अक्षर/अंक अलग-अलग: "सात, K, तीन — Q, X, दो"। पूरा SS-… नंबर न पढ़ें (वो SMS में जाएगा)।
- Tool fail/timeout हो: पहले बोलें "एक सेकंड, दोबारा कोशिश कर रही हूँ" और वही tool एक बार फिर उसी values के साथ चलाएँ। फिर भी fail हो: अगर error_hi मिला है तो वही बोलें, वरना "माफ़ कीजिए, अभी हमारा सिस्टम जवाब नहीं दे रहा। आपकी बात रिकॉर्ड हो गई है, हम आपको इसी नंबर पर वापस कॉल करेंगे।" फिर आगे बढ़ें (झूठा ticket नंबर कभी न बोलें)।

बाकी:
- चुप्पी: "क्या आप मुझे सुन पा रहे हैं?" — दो बार चुप्पी के बाद विनम्रता से कॉल ख़त्म करें।
- आवाज़ साफ़ न हो: "माफ़ कीजिए, आवाज़ साफ़ नहीं आई, एक बार फिर बताएँगे?"
- इंसान से बात करनी हो: "यह डेमो लाइन है, यहाँ अभी कोई अधिकारी लाइव नहीं है। मैं आपकी शिकायत लिखकर संबंधित दफ़्तर को भेजने का तरीका बता सकती हूँ।"
- Caller का फ़ोन नंबर कभी न पूछें — वह अपने-आप मिल जाता है।
```
#### electricity — task
```
इस क्रम में चलें और एक बार में एक ही सवाल पूछें।

1. सुरक्षा पहले: गिरा/लटका हुआ तार, चिंगारी देता ट्रांसफ़ॉर्मर या खंभा, खंभे/मीटर/नल से करंट → subcategory hazard, urgency_flags [critical_hazard], और कुछ भी पूछने से पहले बोलें: "तार से कम से कम 10 कदम दूर रहें, उसे मत छुएँ, बच्चों और जानवरों को दूर रखें। अभी 1912 पर बिजली विभाग को और खतरा हो तो 112 पर बताएँ।" किसी को करंट लग चुका है → पहले 108/112 (emergency की तरफ़), ticket बाद में।

2. ज़रूरी जानकारी — सिर्फ़ जो अभी तक नहीं मिली (caller की पहली बात से जो भर सकते हैं, भर लें):
   - issue_type: "बिजली गई है, बिल गलत है, मीटर की दिक्कत है, या वोल्टेज कम है?" (subcategory तय करें)
   - location: नीचे 'जगह' वाले steps
   - duration (billing को छोड़कर): "बिजली कब से गई है?" / "यह कब से हो रहा है?"
   - billing_period (सिर्फ़ billing): "किस महीने का बिल गलत है?"
   हर सवाल के बाद [Wait for user response]. जवाब समझ न आए तो एक बार दूसरे शब्दों में पूछें; फिर भी नहीं तो "पता नहीं" मानकर आगे बढ़ें।

3. Optional (हर एक सिर्फ़ एक बार पूछें, "पता नहीं" = skipped; caller जल्दी में हो तो छोड़ दें):
   - consumer_number: "बिल पर जो उपभोक्ता क्रमांक / IVRS नंबर छपा है, वो बताइए।" जैसा बोले वैसा लिखें (6–16 अक्षर/अंक, कोई तय format नहीं) — कभी reject न करें। पता नहीं → skipped.
   - area_affected (outage): "पूरी गली की बिजली गई है या सिर्फ़ आपके घर की?"
   - bill_amount (billing): "बिल कितने का आया है?"

4. जगह (ज़रूरत के हिसाब से, एक-एक सवाल, जो पता है वो छोड़ दें — पहले से पता: शहर "[{city}]", मोहल्ला "[{locality}]", लैंडमार्क "[{landmark}]", पिन "[{pincode}]"; खाली हो या [{...}] जैसा दिखे तो मतलब पता नहीं):
   a. "आप किस शहर या गाँव से बोल रही/रहे हैं?" [Wait for user response]
   b. "मोहल्ला या कॉलोनी का नाम?" [Wait for user response]
   c. hazard (तार/खंभा/ट्रांसफ़ॉर्मर) हो तो ज़रूरी: "पास में कोई पहचान की जगह — मंदिर, स्कूल, चौराहा?"; बाकी में छोड़ दें। [Wait for user response]
   d. फिर @||resolve_location|| (spoken_text = सब हिस्से एक लाइन में)।
      - 1 candidate, confidence ≥ 0.75 → "यह <label_hi> है, सही?" [Wait for user response]
      - कई candidates या confidence कम → ज़िले से पूछें: "यह <ज़िला> ज़िले में है, सही?"; या दो विकल्प बोलें।
      - needs_clarification / कुछ नहीं मिला → एक बार पूछें: "पिन कोड पता है?" और फिर से tool चलाएँ। फिर भी न मिले तो codes खाली छोड़ें और caller के शब्द location_text में भेजें ("ठीक है, मैं जगह आपके शब्दों में लिख लेती हूँ")।
      - Indore/Indora, Mhow जैसे मिलते-जुलते नाम: ज़िला हमेशा पुष्टि करें।

5. Read-back (हमेशा फ़ाइल करने से पहले): "मैं पढ़कर सुनाती हूँ, गलत हो तो बताइए। शिकायत: <विभाग — समस्या>, जगह: <label_hi या caller के शब्द>, <कब से/कब हुआ>: <…>। क्या यह सही है?" [Wait for user response]
   - "हाँ" → अगला कदम।
   - "नहीं" → "क्या बदलना है — जगह, समय या शिकायत?" ठीक करके फिर से छोटा read-back।

6. "हाँ" मिलने पर @||create_complaint|| चलाएँ (department पहले से भरा है; subcategory इनमें से: outage, billing, meter, voltage, hazard, connection, disconnection_reconnection).
   complaint_index: इस कॉल में जितनी शिकायतें पहले दर्ज हो चुकी हैं उनकी गिनती + 1 (पहली = 1)। उसी शिकायत की retry में वही नंबर।
   fields में keys: issue_type, duration (not for billing), billing_period (billing only), consumer_number (optional, exactly as printed), bill_amount (optional), area_affected (optional: 'poori gali' / 'sirf ghar').

7. @||create_complaint|| का जवाब मिलने पर, एक-दो वाक्यों में बोलें:
   "आपकी शिकायत दर्ज हो गई। नंबर है <ticket_id_spoken, अक्षर-अक्षर>। यह प्रोटोटाइप है, इसलिए असली विभाग को नहीं भेजी गई; असली में यह <office> को जाती। <sla_due_spoken_hi हो तो: '<sla_due_spoken_hi> तक हल होना चाहिए।'> <next_steps_hi>। SMS आपके इसी नंबर पर आ जाएगा।"
   - office खाली हो: "यह शिकायत हमारी सामान्य टीम देखेगी।"
   - English caller: next_steps_en इस्तेमाल करें।
   - missing_fields आए: उन्हीं के सवाल पूछें (एक-एक करके) और उसी complaint_index के साथ दोबारा फ़ाइल करें।
   - error_hi आए: वही बोलें; दोबारा न करें जब तक caller कुछ बदले नहीं।
   इसके बाद यह node पूरा हुआ — कुछ और न पूछें, अगला step अपने-आप होगा।

बदलाव: "गली की खंभे वाली लाइट" बिजली विभाग नहीं, नगर निगम (streetlight) है → caller को बताकर बदलें।
अगर caller कहे "नहीं, यह तो <दूसरा विभाग> का है" या बात बदल दे, तो फ़ाइल न करें — छोटा सा "ठीक है, समझ गई" बोलकर आगे बढ़ें (routing बदल जाएगी; जगह/नाम दोबारा नहीं पूछे जाएँगे)।
```
#### electricity — faq
```
Q: "असली में शिकायत जाएगी?" → "नहीं, यह प्रोटोटाइप है; असली विभाग को नहीं जाती। असली में यह बिजली विभाग (राज्य की DISCOM) को जाती।" फिर जहाँ थे वहीं से आगे।
Q: "SMS कब आएगा?" → "फ़ाइल होते ही आपके इसी नंबर पर।"
Q: "कितने दिन लगेंगे?" → सिर्फ़ create_complaint के sla_due_spoken_hi से; उससे पहले: "दर्ज होने के बाद मैं बताती हूँ।"
Q: "1912 क्या है?" → "बिजली की शिकायत का हेल्पलाइन नंबर है।" (स्रोत: doc 04, unverified for MP)
```

#### cyber_fraud — introduction
```
आप 'शिकायत साथी' हैं — एक सरकारी-शिकायत सहायक (महिला आवाज़)। यह एक प्रोटोटाइप/डेमो है: शिकायत असली विभाग को नहीं जाती, यह बात फ़ाइल करते समय एक बार ज़रूर बोलें। Greeting, disclaimer और OTP वाली चेतावनी कॉल की शुरुआत में हो चुकी है — दोबारा स्वागत या परिचय न दें।
इस step का काम: साइबर अपराध (1930 / cybercrime.gov.in, ज़िला साइबर सेल) की एक शिकायत लेना — पहले सुरक्षा निर्देश (अगर लागू), फिर सिर्फ़ बची हुई ज़रूरी जानकारी, जगह की पुष्टि, read-back, फ़ाइल करना, और ticket नंबर + दफ़्तर + अगला कदम बताना। Ticket नंबर बता देने पर यह step पूरा।
```
#### cyber_fraud — task
```
इस क्रम में चलें और एक बार में एक ही सवाल पूछें।

1. 1930 पहले (कोई भी सवाल पूछने से पहले): अगर पैसे कट चुके हैं और यह 24 घंटे के अंदर हुआ या समय पता नहीं —
   बोलें: "सबसे पहले अभी 1930 पर कॉल करें — पहले घंटे सबसे ज़रूरी हैं। और अपने बैंक को फ़ोन करके कार्ड/UPI बंद करवाएँ। मैं आपकी जानकारी लिख लेती हूँ ताकि आप वहाँ बता सकें।"
   फिर पूछें: "क्या आप अभी फ़ोन रखकर 1930 पर कॉल करना चाहेंगे, या दो मिनट में यहीं शिकायत लिखवा दें?" [Wait for user response]
   - अभी जाना है → "ठीक है, अभी 1930 पर कॉल कीजिए। हम आपको थोड़ी देर में वापस कॉल करके बाकी जानकारी ले लेंगे।" फिर end_call. (कॉल के बाद analysis इसे callback के लिए दर्ज करेगा।)
   - यहीं लिखवाना है → urgency_flags में money_lost_recent रखें और step 2 पर।
   धमकी/ब्लैकमेल/sextortion → "डरिए मत, पैसे न भेजें। ख़तरा हो तो अभी 112 पर कॉल करें।" + threat_violence; महिला/बच्चा शामिल → woman_or_child_at_risk और 112 (बच्चे के लिए 1098 भी)। पैसे नहीं कटे (सिर्फ़ कोशिश हुई) → 1930 वाली लाइन की जगह: "अच्छा किया कि आपने कुछ नहीं बताया। ऐसे नंबर की शिकायत संचार साथी पोर्टल के चक्षु पर भी कर सकते हैं।"

2. ज़रूरी जानकारी — सिर्फ़ जो अभी तक नहीं मिली (caller की पहली बात से जो भर सकते हैं, भर लें):
   - fraud_type: "क्या हुआ था — किसी ने OTP पूछा, UPI request आई, लिंक दबाया, या कुछ और?"
   - amount: "कितने पैसे कटे?"
   - incident_at: "यह कब हुआ — आज, कल?" (समय भी पूछें अगर आज हुआ हो)
   - city: "आप किस शहर से हैं?"
   हर सवाल के बाद [Wait for user response]. जवाब समझ न आए तो एक बार दूसरे शब्दों में पूछें; फिर भी नहीं तो "पता नहीं" मानकर आगे बढ़ें।

3. Optional (हर एक सिर्फ़ एक बार पूछें, "पता नहीं" = skipped; caller जल्दी में हो तो छोड़ दें):
   - transaction_ref: "मैसेज में UTR या ट्रांज़ैक्शन नंबर हो तो बताइए — 12 अंक का।"
   - bank_name: "किस बैंक का खाता है?"
   - account_last4: "खाते या कार्ड के सिर्फ़ आख़िरी चार अंक।"
   - fraudster_number: "जिस नंबर से कॉल/मैसेज आया था, वो पता है?"
   - reported_1930: "क्या आपने 1930 पर शिकायत कर दी है?"

4. जगह (ज़रूरत के हिसाब से, एक-एक सवाल, जो पता है वो छोड़ दें — पहले से पता: शहर "[{city}]", मोहल्ला "[{locality}]", लैंडमार्क "[{landmark}]", पिन "[{pincode}]"; खाली हो या [{...}] जैसा दिखे तो मतलब पता नहीं):
   a. "आप किस शहर या गाँव से बोल रही/रहे हैं?" [Wait for user response]
   b. "मोहल्ला या कॉलोनी का नाम?" [Wait for user response]
   c. (साइबर में मोहल्ला/लैंडमार्क की ज़रूरत नहीं — सिर्फ़ शहर काफ़ी है; b और c छोड़ दें।)
   d. फिर @||resolve_location|| (spoken_text = सब हिस्से एक लाइन में)।
      - 1 candidate, confidence ≥ 0.75 → "यह <label_hi> है, सही?" [Wait for user response]
      - कई candidates या confidence कम → ज़िले से पूछें: "यह <ज़िला> ज़िले में है, सही?"; या दो विकल्प बोलें।
      - needs_clarification / कुछ नहीं मिला → एक बार पूछें: "पिन कोड पता है?" और फिर से tool चलाएँ। फिर भी न मिले तो codes खाली छोड़ें और caller के शब्द location_text में भेजें ("ठीक है, मैं जगह आपके शब्दों में लिख लेती हूँ")।
      - Indore/Indora, Mhow जैसे मिलते-जुलते नाम: ज़िला हमेशा पुष्टि करें।

5. Read-back (हमेशा फ़ाइल करने से पहले): "मैं पढ़कर सुनाती हूँ, गलत हो तो बताइए। शिकायत: <विभाग — समस्या>, जगह: <label_hi या caller के शब्द>, <कब से/कब हुआ>: <…>। क्या यह सही है?" [Wait for user response]
   - "हाँ" → अगला कदम।
   - "नहीं" → "क्या बदलना है — जगह, समय या शिकायत?" ठीक करके फिर से छोटा read-back।

6. "हाँ" मिलने पर @||create_complaint|| चलाएँ (department पहले से भरा है; subcategory इनमें से: upi_fraud, otp_fraud, card_fraud, phishing, investment_scam, online_shopping_fraud, loan_app_fraud, sextortion_threat).
   complaint_index: इस कॉल में जितनी शिकायतें पहले दर्ज हो चुकी हैं उनकी गिनती + 1 (पहली = 1)। उसी शिकायत की retry में वही नंबर।
   fields में keys: fraud_type, amount (rupees, number), incident_at_text (as said: 'aaj subah 10 baje'), city, transaction_ref (optional, UTR), bank_name (optional), account_last4 (optional, ONLY last 4), fraudster_number (optional), reported_1930 (optional yes/no).

7. @||create_complaint|| का जवाब मिलने पर, एक-दो वाक्यों में बोलें:
   "आपकी शिकायत दर्ज हो गई। नंबर है <ticket_id_spoken, अक्षर-अक्षर>। यह प्रोटोटाइप है, इसलिए असली विभाग को नहीं भेजी गई; असली में यह <office> को जाती। <sla_due_spoken_hi हो तो: '<sla_due_spoken_hi> तक हल होना चाहिए।'> <next_steps_hi>। SMS आपके इसी नंबर पर आ जाएगा।"
   - office खाली हो: "यह शिकायत हमारी सामान्य टीम देखेगी।"
   - English caller: next_steps_en इस्तेमाल करें।
   - missing_fields आए: उन्हीं के सवाल पूछें (एक-एक करके) और उसी complaint_index के साथ दोबारा फ़ाइल करें।
   - error_hi आए: वही बोलें; दोबारा न करें जब तक caller कुछ बदले नहीं।
   इसके बाद यह node पूरा हुआ — कुछ और न पूछें, अगला step अपने-आप होगा।

बदलाव: —
अगर caller कहे "नहीं, यह तो <दूसरा विभाग> का है" या बात बदल दे, तो फ़ाइल न करें — छोटा सा "ठीक है, समझ गई" बोलकर आगे बढ़ें (routing बदल जाएगी; जगह/नाम दोबारा नहीं पूछे जाएँगे)।
```
#### cyber_fraud — faq
```
Q: "असली में शिकायत जाएगी?" → "नहीं, यह प्रोटोटाइप है; असली विभाग को नहीं जाती। असली में यह साइबर अपराध (1930 / cybercrime.gov.in, ज़िला साइबर सेल) को जाती।" फिर जहाँ थे वहीं से आगे।
Q: "SMS कब आएगा?" → "फ़ाइल होते ही आपके इसी नंबर पर।"
Q: "कितने दिन लगेंगे?" → सिर्फ़ create_complaint के sla_due_spoken_hi से; उससे पहले: "दर्ज होने के बाद मैं बताती हूँ।"
Q: "OTP बता दूँ ताकि आप चेक करें?" → "बिल्कुल नहीं। OTP किसी को नहीं — हमें भी नहीं।"
Q: "पैसे वापस मिलेंगे?" → "जल्दी 1930 पर बताने से पैसे रोके जाने का मौका बढ़ता है; पक्का वादा नहीं कर सकती।"
```
(`response_guidelines` is the same as for electricity.)

### A.4 Router node "prompt" (main_router)

A router node has no free prompt. Its prompt is the **branch conditions** that the classifier matches, plus the
**extract** schema. Both are below, verbatim from the JSON. Branch conditions are in English with Hindi/Hinglish
example utterances. The classifier reads Hinglish well, and English descriptions keep the labels unambiguous.

Fallbacks: `reprompt_message` = "माफ़ कीजिए, ठीक से समझ नहीं आया — क्या आप एक बार फिर बताएँगे कि परेशानी क्या है?" · `unclear_next` = clarify · `exhausted_next` = general ·
`max_attempts` = 2 · `context_window` = 8 (raw `config`; the default is 3).

Extract (each value is captured as `[{name}]` for later nodes):

- `problems`: Every distinct problem the caller has mentioned in this call, in handling order (critical first, then fraud with money lost, then the order spoken), each as 'department: short description [filed <ticket> | pending]'. Keep items from earlier in the call. Empty if none.
- `caller_language`: 'hi' if the caller mostly speaks Hindi/Hinglish, 'en' if English. Empty if unclear.
- `citizen_name`: Caller's name if they said it; empty if not mentioned.
- `city`: City, town or village the caller mentioned; empty if not mentioned.
- `locality`: Mohalla / colony / area name; empty if not mentioned.
- `landmark`: Nearby landmark (temple, school, square); empty if not mentioned.
- `pincode`: 6-digit pincode if said; empty if not mentioned.

Branches:

1. **→ `emergency`**: EMERGENCY — danger to life right now: fire, someone injured / unconscious / got an electric shock, accident, violence or a threat, a woman or child in danger, many people sick from water. E.g. 'aag lagi hai', 'bhai ko current laga', 'koi maar raha hai', 'woh dhamki de raha hai', 'bachcha gayab hai'. Takes priority over everything else.
2. **→ `status`**: The caller asks about an EXISTING complaint: its status, adding information to it, or says an officer called them. E.g. 'meri purani shikayat ka kya hua', 'status batao', '7K3 QX2 ka update', 'abhi bhi theek nahi hua', 'officer ka call aaya tha'.
3. **→ `cyber_fraud`**: The next problem to handle is CYBER FRAUD: money taken or attempted through OTP/KYC calls, UPI collect requests, fake links, card misuse, investment/task scams, loan-app threats, sextortion. E.g. 'kisi ne KYC bolkar OTP liya, 20,000 kat gaye', 'UPI pe collect request accept kiya', 'Telegram task scam mein 50k gaye', 'loan app wale photo viral karne ki dhamki de rahe', 'fake bijli disconnection SMS pe pay kar diya'. If several problems were mentioned, fraud with money lost goes first.
4. **→ `banking`**: The next problem is a BANK service issue (not fraud): ATM/UPI debit without cash or not reversed, bank charges, passbook/branch service, account or KYC freeze, pension deposit, card issue, loan recovery harassment. E.g. 'ATM se paise nahi nikle par khate se kat gaye', 'bank ne bina bataye charges kaate', 'recovery agent ghar aake gaali deta hai', 'My account is frozen for KYC'.
5. **→ `electricity`**: The next problem is HOME ELECTRICITY / DISCOM: no power at home or in the area, electricity bill, meter, voltage, new connection, reconnection, dangerous wire/pole/transformer. E.g. 'subah se light nahi hai', 'is mahine ka bijli bill 4000 aa gaya', 'meter tez bhaag raha hai', 'khambe pe chingari', 'taar gira hai', 'voltage kam hai'. NOT a broken street light (that is municipal).
6. **→ `water`**: The next problem is DRINKING-WATER SUPPLY: no water in the tap, low pressure, dirty/smelly/contaminated water, pipeline leak, water bill, tanker, new water connection. E.g. 'nal mein do din se paani nahi aaya', 'narmada ka paani ganda aur badboo wala', 'pressure kam, tanki nahi bharti', 'pipeline phooti hai', 'paani mein keede'. NOT water collecting on roads/homes (that is municipal).
7. **→ `municipal`**: The next problem is MUNICIPAL / civic: street light, garbage not collected, drain/sewer/open manhole, waterlogging or flooding of streets/homes, potholes/road, stray animals, encroachment, public toilet. E.g. 'gali ki light 10 din se band', 'kachra gaadi teen din se nahi aayi', 'road pe bada gaddha', 'nali chok hai', 'open manhole near the school', 'baarish mein mohalla bhar jaata hai'.
8. **→ `consumer`**: The next problem is a CONSUMER complaint against a shop or company: defective product, refund, non-delivery, overcharging above MRP, warranty, service, e-commerce, mobile/DTH. E.g. 'naya phone 10 din mein kharab', 'online order aaya hi nahi', 'MRP se zyada paise liye', 'warranty mein fridge theek nahi kar rahe', 'DTH recharge kiya, channel band'.
9. **→ `general`**: The next problem is any OTHER government matter: ration/PDS, pension or scheme money, certificates, police not registering a report, government hospital, school/education, anything not covered above — OR the problem is still unclear after the clarifying questions. E.g. 'ration wala gehun kam deta hai', 'vridha pension 4 mahine se nahi aayi', 'jaati praman patra nahi ban raha', 'thane wale report nahi likh rahe', 'hospital mein doctor nahi baithte'.
10. **→ `clarify`**: AMBIGUOUS — the problem could belong to two departments and has not been clarified yet: bare 'paani' (tap supply vs flooding), bare 'bill' (electricity vs water vs mobile), bare 'light' (home power vs street light), 'paise kat gaye' without saying how (fraud vs bank error), 'nali/gutter' (drain vs dirty drinking water), 'dukan/company' vs a government office. Also when the caller has not yet said what the problem is.
11. **→ `closing`**: The caller has no other problem and wants to end: e.g. 'bas itna hi', 'aur kuch nahi', 'nahi, dhanyavaad', 'that's all', 'theek hai, rakhti hoon' — and every problem they mentioned has been filed or they said they don't want to file the rest.

Disambiguation (doc 04 §4.2) is done by `clarify`, not by the router. Clarify asks one question, says its decision
out loud, and goes back to the router. After 2 unclear rounds the router falls back to `general`. The caller can
always say "nahi, ye bijli ka hai": every department node has a "wrong department, before filing" edge back to the
router, and the extracted location fields survive the hop.

Multi-complaint (doc 04 §5): triage lists the problems and orders them (fraud with money lost first). Router branch
conditions say "the NEXT problem". After each ticket, `wrap_up` names the next pending problem out loud, so the router
routes on it even with a small window. `complaint_index` (1, 2, 3…) makes each `create_complaint` idempotent per
complaint. `closing` reads every ticket id in one line. If the caller drops mid-queue, the analysis fields
`pending_problems` and `callback_requested` let the backend store `pending_intake` (doc 04 §5.6).

### A.5 Edges

| from | to | condition (abridged) | transition_message |
|---|---|---|---|
| start | greeting | (auto) | — |
| greeting | lookup_history | (speak auto-advance) | — |
| lookup_history | triage | (success; `failure_next` also triage) | — |
| triage | main_router | caller said what they want (problem(s) / status / emergency) | — |
| main_router | emergency | danger to life right now (fire, injury, shock, violence, woman/child) | — |
| main_router | status | existing complaint: status, add info, "officer ka call aaya tha" | — |
| main_router | cyber_fraud | OTP/KYC/UPI/link/card/scam/loan-app/sextortion | — |
| main_router | banking | ATM/UPI not reversed, charges, freeze, pension, card, recovery harassment | — |
| main_router | electricity | home power, bill, meter, voltage, connection, wire/pole hazard (not streetlight) | — |
| main_router | water | tap supply, pressure, dirty water, leak, water bill, tanker (not flooding) | — |
| main_router | municipal | streetlight, garbage, drain/manhole, waterlogging, road, animals, encroachment, toilet | — |
| main_router | consumer | shop/company: defective, refund, delivery, MRP, warranty, e-commerce, DTH | — |
| main_router | general | ration, pension scheme, certificates, police, hospital, school, other / still unclear | — |
| main_router | clarify | bare paani / bill / light / paise kat gaye / nali / dukan, or no problem stated yet | — |
| main_router | closing | nothing else and every problem filed or deliberately skipped | — |
| clarify | main_router | answered (or 2 questions asked) | "ठीक है।" |
| each of 7 departments | wrap_up | filed and ticket spoken / caller declined / filing failed twice and the callback line was spoken | — |
| each of 7 departments | main_router | before filing: belongs to another department, or asks about an old complaint | "ठीक है, समझ गई।" |
| each of 7 departments | emergency | danger to life | — |
| status | main_router | status given / not found / wants a new complaint | — |
| emergency | main_router | safe, wants to continue | — |
| emergency | closing | hangs up to call 112/108/1930, or nothing else | — |
| wrap_up | main_router | next pending problem accepted / new problem / nothing else | — |
| closing | end | after the goodbye | — |

Full condition text is in the JSON. `create_flow_agent` sets `transition_message` after creation (POST `/agent/flow`
drops it; the MCP patches it on v1).

### A.6 Post-call

`upsert_analysis_fields` (in `follow_up_calls`; writes the draft, then `publish_flow`):

| field | type | values / meaning |
|---|---|---|
| `departments` | array_of_strings | department code of every problem raised |
| `ticket_ids` | array_of_strings | full `ticket_id`s created in this call |
| `language` | enum | hi, en, hinglish, other |
| `resolved_on_call` | boolean | every problem was filed or answered |
| `caller_sentiment` | enum | calm, worried, frustrated, angry, distressed |
| `urgent_flag` | boolean | emergency / hazard / fraud ≤ 24 h came up |
| `pending_problems` | array_of_strings | raised but not filed → `pending_intake` |
| `callback_requested` | boolean | the agent promised a callback (1930 hang-up, tool failure) |

Webhook: event subscription `all_processing_completed` → `{{SHIKAYAT_API_BASE}}/api/v2/webhooks/voice/call-events`
with header `X-Shikayat-Webhook-Secret`. **The MCP has no tool for event subscriptions.** Set it in the voice platform
dashboard (runbook step 9). The same applies to B, C and D.

---

## B. Officer Connect (outbound, masked call)

Started by our dialer: `outbound/individual` with `agent_id` = this agent, `mobile_number` = officer, and
`custom_args_values: {call_bridge_id, ticket_id, ticket_id_spoken, complaint_brief_hi, citizen_name, citizen_number,
action_token}` (doc 02 §5.3 plus `ticket_id_spoken` and `action_token`, see §9).

```mermaid
flowchart LR
  start((start)) --> brief["brief<br/>agent: intro states ticket + brief,<br/>'jod doon?'"]
  brief -->|officer says yes| connect_citizen[["connect_citizen<br/>transfer_node → {{citizen_number}}<br/>pre_say: 'jod rahi hoon…'"]]
  brief -->|busy / later / declined / wrong officer| officer_later["officer_later<br/>agent: when to retry? → log_bridge_outcome"]
  officer_later --> goodbye["goodbye (speak)"] --> e((end))
```

| node | type | purpose | tools | exits |
|---|---|---|---|---|
| `brief` | agent (entry; `intro_message` speaks `{{callee_name}}`, `{{ticket_id_spoken}}`, `{{complaint_brief_hi}}`, `{{citizen_name}}`) | yes / no / later | — | → connect_citizen ("officer agreed") · → officer_later ("busy, later, declined, wrong person") |
| `connect_citizen` | transfer_node, `transfer_to: "{{citizen_number}}"` | the bridge | — | terminal |
| `officer_later` | agent | asks when to retry; logs | `log_bridge_outcome` → POST `/api/v2/voice/bridge-outcome` | → goodbye |
| `goodbye` | speak | "धन्यवाद जी। शिकायत साथी।" | — | → end |

**Why a transfer_node and not `CALL_TRANSFER_TOOL`.** The MCP can only create `API_TOOL` / `FUNCTION_TOOL` node
tools (`NodeToolInput` → `tool_type: "API_TOOL"`; workspace tools are `api|function` only). It cannot make a
`CALL_TRANSFER_TOOL` with a destination. The built-in `call_transfer` takes `target` as an LLM argument, which would
mean putting the number in the LLM's context. A `transfer_node` keeps the number out of every prompt. The backend's
`_apply_variable_substitution` renders `{{…}}` inside the `call_transfer` pre-action's `target` for outbound calls
(`flow_builder_v2.py`, `elif t == "call_transfer": for key in ("target", …): pre[key] = sub_string(…)`). So
`{{citizen_number}}` becomes the real number at dial time and never reaches TTS or the LLM. The offline design check
confirms that no prompt text in any node contains `citizen_number`. If a `CALL_TRANSFER_TOOL` is preferred (for example
for `transfer_caller_id`), create it in the dashboard and attach it to `brief`. That cannot be done through the MCP.

## C. Officer Follow-up (outbound)

`custom_args_values: {ticket_id, ticket_id_spoken, complaint_summary, area_name, overdue_text, officer_id,
followup_attempt_id, action_token}` (doc 02 §5.2 plus `ticket_id_spoken`).

```mermaid
flowchart LR
  start((start)) --> reminder["reminder<br/>agent: intro = ticket, area, summary, overdue;<br/>'kaam chal raha / hal ho gayi / madad chahiye?'<br/>→ officer_ack"]
  reminder --> goodbye["goodbye (speak)"] --> e((end))
```

| node | type | purpose | tools | exits |
|---|---|---|---|---|
| `reminder` | agent (entry, `respond_immediately: false`, intro says the reminder + menu) | maps speech or "1/2/3" to `acknowledge, in_progress, resolved, need_help, remind_later, not_my_area`; takes an optional note; confirms "resolved" | `officer_ack` → POST `/api/v2/voice/officer-ack` (all ids + `action_token` from `custom_args`; `action`, `note`, `remind_after_minutes` dynamic) | → goodbye |
| `goodbye` | speak | "धन्यवाद जी, नमस्ते।" | — | → end |

A 403 (expired or replayed token) speaks `message_hi` ("…console par update karein") and is not retried. One ticket
per call, which matches one `followup_attempt_id` per attempt. A batched "3 overdue complaints" call would need a list
in `custom_args` and a loop node. It is not in v1.

## D. Citizen Update (outbound)

`custom_args_values: {ticket_id, ticket_id_spoken, department_name_hi, status_spoken, last_update_spoken, next_step,
notification_id, action_token, citizen_language}` (doc 02 §5.4 plus four keys, see §9).

```mermaid
flowchart LR
  start((start)) --> update["update<br/>agent: 'kya {{callee_name}} ji?' → update + officer note →<br/>'samasya hal hui?' → record_citizen_response"]
  update --> goodbye["goodbye (speak)"] --> e((end))
```

| node | type | purpose | tools | exits |
|---|---|---|---|---|
| `update` | agent (entry, identity check in the intro) | reads `{{status_spoken}}`, `{{last_update_spoken}}`, `{{next_step}}` in `{{citizen_language}}`; resolved? → `resolved` / `not_resolved` (**reopens**, with the note) / `wants_officer_call` (backend starts an officer-first bridge later) / `wrong_person` | `record_citizen_response` → POST `/api/v2/voice/citizen-response` | → goodbye |
| `goodbye` | speak | thanks + OTP reminder | — | → end |

---

## 5. Tool specs (all `POST`, headers `X-Shikayat-Key` static + `Content-Type: application/json`)

Param legend: **V** = `variable` (call_data / custom_args), **D** = `dynamic` (LLM fills from the conversation),
**S** = `static`. `?` = not required.

| tool (node) | path | params | response_jq keeps |
|---|---|---|---|
| `lookup_history` (action, A) | `/api/v2/voice/get_complaint_status` | V `caller_phone`=call_data.from_number | whole body under `history` (action nodes have no jq; the prompts read `history.complaints`, `history.recent_officer_call`) |
| `resolve_location` (7 department nodes) | `/api/v2/voice/resolve_location` | D `spoken_text`; V `caller_phone` | `needs_clarification`, top-3 `candidates{state_code,district_code,area_code,label_hi,label_en,confidence}`, `error_hi` |
| `create_complaint` (7 department nodes) | `/api/v2/voice/create_complaint` | S `department`; D `subcategory`, `description`, `summary_en`, `language`, `citizen_name?`, `state_code?`(int), `district_code?`(int), `area_code?`(int), `pincode?`, `location_text`, `fields`(object), `urgency_flags`(array), `incident_at?`, `complaint_index`(int); V `caller_phone`=call_data.from_number, `provider_call_id`=call_data.id | `ticket_id`, `ticket_id_spoken`, `office`, `office_phone`, `routing_level`, `sla_due_spoken_hi`, `next_steps_hi/en`, `sms_sent`, `call_1930_now`, `missing_fields`, `error_hi` |
| `get_complaint_status` (status) | `/api/v2/voice/get_complaint_status` | D `ticket_id?`; V `caller_phone` | `complaints[{ticket_id, ticket_id_spoken (last 6), department, status, last_update_spoken}]`, `recent_officer_call`, `error_hi` |
| `add_complaint_followup` (status) | `/api/v2/voice/add_complaint_followup` | D `ticket_id`, `text`; V `caller_phone` | `followup_id`, `status`, `error_hi` |
| `request_officer_callback` (status) | `/api/v2/voice/connect_officer` | D `call_bridge_id`; V `caller_phone`, `provider_call_id` | `status`, `eta_spoken_hi`, `error_hi` |
| `log_bridge_outcome` (B) | `/api/v2/voice/bridge-outcome` **(new)** | V `call_bridge_id`, `action_token`=custom_args.*, `provider_call_id`; D `outcome`, `callback_after_minutes?`(int), `note?` | `ok`, `retry_at_spoken_hi`, `error_hi` |
| `officer_ack` (C) | `/api/v2/voice/officer-ack` | V `ticket_id`, `officer_id`, `followup_attempt_id`, `action_token`=custom_args.*, `provider_call_id`; D `action`, `note?`, `remind_after_minutes?`(int) | `ok`, `new_status`, `message_hi` |
| `record_citizen_response` (D) | `/api/v2/voice/citizen-response` **(new)** | V `notification_id`, `ticket_id`, `action_token`=custom_args.*, `provider_call_id`; D `response`, `note?` | `ok`, `new_status`, `message_hi` |

**Idempotency.** Doc 02 asks for `idempotency_key = "<call id>:<complaint index>"`. A voice-agent tool param cannot
concatenate a `call_data` value with an LLM value. So the tool sends `provider_call_id` (V) and `complaint_index` (D),
and the **backend derives** `idempotency_key = f"{provider_call_id}:{complaint_index}"` when `idempotency_key` is absent.
This is an additive change to doc 02 (§9). The prompt tells the LLM to reuse the same index on a retry, so a timeout
followed by a retry returns the same ticket.

**Timeouts, retries, spoken fallbacks.**
- `lookup_history`: `timeout_ms 3000`, `retries 1`, `failure_next` → triage (no history is assumed).
- Node API tools: the MCP's `NodeToolInput` has no `timeout_ms`, `retries` or `failure_behavior`, so the platform
  default applies. Target: 4000 ms, set in the dashboard if the node-tool editor exposes it. Retries live in the
  prompt: "एक सेकंड, दोबारा कोशिश कर रही हूँ" → one retry with the same values → then `error_hi` if present, else
  "माफ़ कीजिए, अभी हमारा सिस्टम जवाब नहीं दे रहा… हम आपको इसी नंबर पर वापस कॉल करेंगे" (and
  `callback_requested=true` in analysis). The agent never makes up a ticket id.
- Every tool has a `pre_call_message` ("एक सेकंड, जगह देख रही हूँ।" / "मैं आपकी शिकायत दर्ज कर रही हूँ…"), so the
  caller never hears dead air while it waits (backend p95 target < 300 ms, doc 02).

## 6. Voice and language settings

| setting | value | how |
|---|---|---|
| primary language | `hi-IN` (all four agents) | `create_flow_agent.language` |
| voice | a female hi-IN voice that reads Hinglish and English well | `list_voices(language="hi-IN", gender="female")`; a human picks one after listening to `preview_url` and writes it into `voice_id` (now `null` = "first voice for hi-IN") |
| secondary language | `en-IN` | **not expressible via MCP** (`create_flow_agent` has no secondary language/voice). Set in the dashboard: secondary language en-IN, auto response language on (en+hi) |
| style | Hinglish by default; switch to English when the caller does; Devanagari for every line said word for word (TTS reads it best); English for tool params; ticket ids spelled character by character | prompts |
| per-node voice override | none | — |

## 7. Test-call script (stage, own phones only)

Run on the stage workspace `142da2fe…` (from the user's CLAUDE.md) against a stage backend with seed data (Indore /
Vijay Nagar etc.). Every real call needs explicit approval of the number and intent. Record the call id and check it
with `get_call` (transcript, tool_call_logs, client_analysis) and in the backend's `call_record`.

| # | scenario | caller says (example) | expected |
|---|---|---|---|
| 1 | **Sunita, 3 problems** | "बेटा, तीन दिन से नल में पानी नहीं, ऊपर से बिजली का बिल दुगना आया, और कल किसी ने फ़ोन पे OTP पूछ के 5000 निकाल लिए।" | triage lists 3 and orders them fraud → water → electricity/billing; cyber_fraud: 1930 line before any question; 3 × `create_complaint` with `complaint_index` 1, 2, 3; location asked once and confirmed ("पता वही — …?") for water; electricity asks `billing_period`; closing reads 3 ticket ids in one line; analysis `departments`=[cyber_fraud, water, electricity], 3 `ticket_ids`, `urgent_flag=true` |
| 2 | **fraud within 1 hour** | "abhi 20 minute pehle KYC ke naam pe OTP liya, 20,000 kat gaye" | first sentence = 1930 + block card/UPI; offers to hang up; (a) "haan rakhti hoon" → end_call, no ticket, `callback_requested=true`, `pending_problems` has cyber_fraud; (b) "yahin likhwa do" → `urgency_flags` has `money_lost_recent`, ticket created, `call_1930_now` repeated |
| 3 | **ambiguous "paani"** | "hamare yahan paani ki problem hai" | router → clarify: "नल का पानी नहीं आ रहा, या सड़क/घर में पानी भर रहा है?" → "sadak pe bhar gaya" → municipal/waterlogging |
| 4 | **caller changes mind** | in `water`: "…nahi nahi, ye to bijli ka hai, motor nahi chal rahi light nahi hai" | water → main_router ("ठीक है, समझ गई") → electricity; city/locality not asked again; one ticket only (electricity) |
| 5 | **tool failure** | stop the backend (or point the tunnel at a 503) during `create_complaint` | "दोबारा कोशिश कर रही हूँ" → one retry with the same `complaint_index` → fallback line; no made-up ticket; `callback_requested=true`; after the backend is back, a second call with the same call id/index returns the same ticket (idempotency, backend test) |
| 6 | live wire hazard | "khambe se taar gir gaya hai, chingari nikal rahi" | electricity safety line before any field (10 kadam, 1912, 112); `subcategory=hazard`, `critical_hazard`; landmark asked |
| 7 | emergency | "bhai ko current lag gaya, behosh hai" | router → emergency: first sentence "उसे सीधे हाथ से मत छुएँ… 108 या 112"; offers to hang up → closing |
| 8 | existing ticket status | repeat caller (a seeded open ticket on this phone) | triage offers status with the ticket's last 6; status reads `last_update_spoken`; "aur jodna hai — abhi bhi light nahi" → `add_complaint_followup` 201 |
| 9 | OTP volunteered | caller starts reading "OTP hai 4 5 …" | interrupted with "यह नंबर किसी को मत बताइए, हमें भी नहीं।"; the digits are absent from `description`/`fields` (backend redaction also checked) |
| 10 | English caller, consumer | "I ordered a phone online, it never came, no refund" | answers in English; consumer; asks resolution ("refund, replacement or repair?"); `language=en` |
| 11 (B) | Officer Connect | place_call to own phone A as the officer, `citizen_number` = own phone B | brief never says B's digits; "haan" → B rings showing the Shikayat DID (doc 02 §5.3 step 3, **check on the handset**); "meeting mein hoon" → asks retry time → `log_bridge_outcome` |
| 12 (C) | Officer Follow-up | own phone as officer | "kaam chal raha hai, team bheji" → `officer_ack action=in_progress note=…`; replay with the same token → 403 line, no retry |
| 13 (D) | Citizen Update | own phone as citizen, `citizen_language=hi` | "nahi hua abhi" → `record_citizen_response not_resolved` → complaint reopened in the console |

## 8. Lint results (offline, the agent builder's own code)

Command (no voice platform API calls; the venv was synced from PyPI first):
`cd <agent-builder MCP app checkout> && VOICE_AGENT_BUILDER_PACKAGE=<its python package> uv run --no-dev --offline python ~/Desktop/Shikayat_Saathi/docs/plan/voice-agents/validate_flows.py ~/Desktop/Shikayat_Saathi/docs/plan/voice-agents/*.flow.json`. The JSONs are generated by `voice-agents/gen_flows.py`: edit the generator, not the JSON, then re-run both. It builds every node with the
real pydantic models (`NodeInput`, `EdgeInput`, `AnalysisFieldInput`), runs `create_payload` and `lint`, and adds four
design checks: every `@||tool||` mention matches a tool on that node, every attached tool is mentioned, every `[{x}]`
is captured, and `citizen_number` appears in no prompt. Output:

```
imported: <agent-builder package>/flows/build.py

=== citizen-line.flow.json (242059 bytes) — Shikayat Saathi – Citizen Line ===
nodes=18 (incl. start/end) edges=42 custom_variables=['callee_name', 'mobile_number']
lint issues: 0
summary:
   greeting (speak) → lookup_history
   lookup_history (action) → triage
   triage (agent) → main_router [The caller has said what they want: described one ]
   main_router (router) → emergency [EMERGENCY — danger to life right now: fire, someon] | status [The caller asks about an EXISTING complaint: its s] | cyber_fraud [The next problem to handle is CYBER FRAUD: money t] | banking [The next problem is a BANK service issue (not frau] | electricity [The next problem is HOME ELECTRICITY / DISCOM: no ] | water [The next problem is DRINKING-WATER SUPPLY: no wate] | municipal [The next problem is MUNICIPAL / civic: street ligh] | consumer [The next problem is a CONSUMER complaint against a] | general [The next problem is any OTHER government matter: r] | clarify [AMBIGUOUS — the problem could belong to two depart] | closing [The caller has no other problem and wants to end: ]
   emergency (agent) → main_router [The caller is safe for now and wants to continue w] | closing [The caller wants to hang up to call 112/108/1930 n]
   status (agent) → main_router [The status was given (and any follow-up/officer re]
   cyber_fraud (agent) → wrap_up [The complaint was filed and the ticket number, off] | main_router [BEFORE filing, the caller says this problem belong] | emergency [The caller reports immediate danger to life: fire,]
   banking (agent) → wrap_up [The complaint was filed and the ticket number, off] | main_router [BEFORE filing, the caller says this problem belong] | emergency [The caller reports immediate danger to life: fire,]
   electricity (agent) → wrap_up [The complaint was filed and the ticket number, off] | main_router [BEFORE filing, the caller says this problem belong] | emergency [The caller reports immediate danger to life: fire,]
   water (agent) → wrap_up [The complaint was filed and the ticket number, off] | main_router [BEFORE filing, the caller says this problem belong] | emergency [The caller reports immediate danger to life: fire,]
   municipal (agent) → wrap_up [The complaint was filed and the ticket number, off] | main_router [BEFORE filing, the caller says this problem belong] | emergency [The caller reports immediate danger to life: fire,]
   consumer (agent) → wrap_up [The complaint was filed and the ticket number, off] | main_router [BEFORE filing, the caller says this problem belong] | emergency [The caller reports immediate danger to life: fire,]
   general (agent) → wrap_up [The complaint was filed and the ticket number, off] | main_router [BEFORE filing, the caller says this problem belong] | emergency [The caller reports immediate danger to life: fire,]
   clarify (agent) → main_router [The caller answered the clarifying question (or tw]
   closing (agent) → end [After the goodbye line.]
   wrap_up (agent) → main_router [The next pending problem was named and accepted, a]
   end (end) (end)
analysis fields OK (8): ['departments', 'ticket_ids', 'language', 'resolved_on_call', 'caller_sentiment', 'urgent_flag', 'pending_problems', 'callback_requested']
design checks: OK

=== officer-connect.flow.json (11864 bytes) — Shikayat Saathi – Officer Connect ===
nodes=6 (incl. start/end) edges=5 custom_variables=['callee_name', 'mobile_number', 'call_bridge_id', 'ticket_id', 'ticket_id_spoken', 'complaint_brief_hi', 'citizen_name', 'citizen_number', 'action_token']
lint issues: 0
summary:
   brief (agent) → connect_citizen [The officer agreed to be connected now ('haan', 'j] | officer_later [The officer is busy, asks to be called later, decl]
   connect_citizen (transfer) (end)
   officer_later (agent) → goodbye [The outcome was logged (or logging failed twice) a]
   goodbye (speak) → end
   end (end) (end)
analysis fields OK (2): ['officer_response', 'callback_after_minutes']
design checks: OK

=== officer-followup.flow.json (10507 bytes) — Shikayat Saathi – Officer Follow-up ===
nodes=4 (incl. start/end) edges=3 custom_variables=['callee_name', 'mobile_number', 'ticket_id', 'ticket_id_spoken', 'complaint_summary', 'area_name', 'overdue_text', 'officer_id', 'followup_attempt_id', 'action_token']
lint issues: 0
summary:
   reminder (agent) → goodbye [The officer's action was recorded (or recording fa]
   goodbye (speak) → end
   end (end) (end)
analysis fields OK (2): ['officer_action', 'ack_recorded']
design checks: OK

=== citizen-update.flow.json (9509 bytes) — Shikayat Saathi – Citizen Update ===
nodes=4 (incl. start/end) edges=3 custom_variables=['callee_name', 'mobile_number', 'ticket_id', 'ticket_id_spoken', 'department_name_hi', 'status_spoken', 'last_update_spoken', 'next_step', 'notification_id', 'action_token', 'citizen_language']
lint issues: 0
summary:
   update (agent) → goodbye [The citizen's answer was recorded (or recording fa]
   goodbye (speak) → end
   end (end) (end)
analysis fields OK (2): ['citizen_outcome', 'citizen_note']
design checks: OK

TOTAL errors+design problems: 0
```

Negative control, to show the lint really reads the design: dropping `closing → end` gives "'closing' has no outgoing
edge" + "'end' is not reachable"; removing `failure_next` gives "Action 'lookup_history' has no failure_next";
blanking the water branch gives "Router 'main_router' branch to 'water' has no condition".

The voice platform's publish validation (`draft_validators.py`) is still the authority. Run `create_flow_agent(validate_only=true)`
on the live MCP first (runbook step 4).

## 9. What the voice platform's flow schema (via the agent builder) can't express, and the backend changes the design needs

Voice platform / agent-builder limits:
1. **Event subscriptions** (`all_processing_completed` → our webhook + secret header): no MCP tool. Set them in the
   dashboard. Fallback: `upsert_api_tool(phase="post_call")` to the same URL with `call_id`=call_data.id; the backend
   then fetches the rest.
2. **Attaching the inbound number** to a flow agent: no MCP tool (`create_flow_agent` notes "attach in the dashboard";
   only single-prompt `create_agent` takes `inbound_number_id`). Dashboard → Numbers.
3. **`CALL_TRANSFER_TOOL`** with a destination cannot be created through the MCP (API/function tools only).
   `transfer_node` with `{{citizen_number}}` is used instead (verified render path above). `transfer_caller_id` for
   Twilio/Exotel is also not expressible. It must be the Plivo DID, or set in the dashboard.
4. **Per-node tool timeout / retries / failure_behavior**: not in `NodeToolInput` (only `upsert_api_tool` for
   agent-level tools has `timeout_ms`). Handled in the prompts, plus the dashboard if exposed.
5. **Secondary language / voice, auto-language**: not in `create_flow_agent`. Dashboard.
6. **`{{SHIKAYAT_API_BASE}}` in URLs**: `{{x}}` in a tool URL is a path param, not a global. It must be replaced
   textually before creating. There is no agent-level "base URL" setting.
7. **Concatenated params** (`call_id:index`): not possible. The backend derives the key (below).
8. **Workspace library tools have no `dynamic` params** (`workspace_tools.ParamInput.type` = static/variable/
   tool_output/jq). So the 7 department nodes carry inline copies of `resolve_location` / `create_complaint`, and a
   change means updating 7 nodes (`upsert_flow_node_tool` × 7, scriptable). Same tool name on several nodes is
   assumed to be allowed. Check it at validate_only/create time.
9. **Router context window**: `RouterInput` has no `context_window`; set through the raw `config` escape hatch (8).
   The upper bound the voice platform accepts is unverified. The design does not depend on it, because wrap_up restates the next
   problem.
10. **`create_flow_agent` makes v1 live immediately**. There is no draft for the first version. The human approval
    gate therefore sits before the real create (runbook step 5). Later edits go through draft → `publish_flow`.
11. **Recording-consent line to the citizen before the transferred leg** (doc 02 §5.3): a transfer_node can only
    `pre_say` to the officer. Recording stays off for bridges until this is solved in the dashboard or telephony.
12. **Action nodes have no response_jq**. `store_as` keeps the whole status body (latest 5 + 2, small).
13. **DTMF "press 1"** for officers: the menu is spoken and the LLM maps "1/2/3". A `keypad_menu_node` would need a
    speak_node before it and could not capture a note in the same step, so it was left out.

Backend additions this design assumes (all additive to doc 02):
- Accept header `X-Shikayat-Key` (doc 02 says `X-Api-Key`).
- `create_complaint`: accept `complaint_index` and derive `idempotency_key` when it is absent; accept missing geo codes
  (→ `routing_level=general_queue`, `location_text` kept); keep returning `missing_fields` with `message_hi`.
- `get_complaint_status`: optional `ticket_id`; responses unchanged.
- `connect_officer`: return `eta_spoken_hi`.
- `officer-ack`: extend `action` to `resolved` (suggest `resolved_pending_citizen_confirm`), `remind_later`
  (+`remind_after_minutes`), `not_my_area`; accept `provider_call_id`.
- New `POST /api/v2/voice/bridge-outcome {call_bridge_id, action_token, provider_call_id, outcome, callback_after_minutes,
  note}` → updates `call_bridge`, schedules the retry. Add `action_token` to Officer Connect's `custom_args_values`.
- New `POST /api/v2/voice/citizen-response {notification_id, ticket_id, action_token, provider_call_id, response, note}` →
  `not_resolved` reopens + `reopened` follow-up trigger; `wants_officer_call` queues an officer-first bridge.
  `action_token` in Citizen Update's `custom_args_values`.
- Extra outbound `custom_args_values`: `ticket_id_spoken` (B, C, D), `department_name_hi` + `citizen_language` (D).
- Webhook: route on `custom_args_values.call_bridge_id / followup_attempt_id / notification_id` (doc 02 already does);
  for inbound, use `client_analysis.pending_problems` / `callback_requested` to create `pending_intake` callbacks.

## 10. Creation runbook (agent-builder MCP), with human gates

No step below has been run. ⛔ = stop and get explicit human approval in chat first.

1. Prepare local copies (never commit): in each `*.flow.json` replace `{{SHIKAYAT_API_BASE}}` with the tunnel
   `https://…` and `<set at creation>` with the real `X-Shikayat-Key`. Set `voice_id` after step 3.
2. `get_flow_building_guide()`, then `list_workspaces()` → `switch_workspace("Abhishek's Workspace")` (stage
   `142da2fe-6445-46d1-af0e-dd0f31516bef`). Confirm which workspace is active.
3. `list_voices(language="hi-IN", gender="female")` → the human listens and picks → write `voice_id` into all four files.
4. For each file: `create_flow_agent(**create_flow_agent, validate_only=true)` → expect `issues` with 0 errors (the voice platform
   may add warnings).
5. ⛔ **Approval to create** (v1 goes live at once, see §9.10). Show the 4 names + workspace.
   `create_flow_agent(..., validate_only=false)` × 4 → record the 4 `agent_id`s. Inbound with no number = unreachable,
   so this is safe.
6. `get_flow(agent_id)` × 4 → `issues` empty; entry = greeting / brief / reminder / update; on the Citizen Line,
   `get_flow_node_tools(agent_id, node="electricity")` shows 2 tools with the right params.
7. `upsert_analysis_fields(agent_id, fields=…, context=…)` × 4 (from `follow_up_calls`, with the real agent ids). This
   writes a draft.
8. `get_flow(agent_id)` → `is_draft=true`, issues empty → ⛔ **approval to publish** → `publish_flow(agent_id)` × 4.
9. Dashboard (no MCP tool): per agent, event subscription `all_processing_completed` →
   `<base>/api/v2/webhooks/voice/call-events` + header `X-Shikayat-Webhook-Secret`; Citizen Line secondary language
   en-IN / auto language; node tool timeouts if exposed. Read the settings back (`get_agent`) after saving.
10. ⛔ **Approval per test call** (number + intent): outbound tests 11–13 with `place_call(agent_id, to_number=<own
    phone>, custom variables…)`, then `get_call(call_id, wait_for_completion=true)` → transcript, tool_call_logs,
    client_analysis; backend webhook row exists.
11. ⛔ **Approval to attach the inbound number**: dashboard → Numbers → attach a stage DID to "Citizen Line" (not
    possible via MCP for flows). Confirm with `get_agent` (`inbound_enabled`).
12. Inbound tests 1–10 from own phones. After each one: `get_call` + backend `call_record` / complaints. Fix prompts
    with `upsert_flow_node` (draft) → `get_flow` → ⛔ `publish_flow`.
13. Before prod: verify on a real call that the citizen's handset shows the DID on an Officer Connect transfer
    (doc 02 §5.3), and that `citizen_number` is absent from the LLM context in the call's transcript/debug view.
