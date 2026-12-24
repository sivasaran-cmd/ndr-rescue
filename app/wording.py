"""Every sentence the agent can say, in chat and on a call, with its translations side by side.

Fixed sentences are what stop the agent from promising a refund or inventing a delivery time.
Words in {braces} are filled in. *Stars* make text bold, as in WhatsApp.
"""
from datetime import date

CHAT = {
    "hello": {
        "en": "Hi{name}! I'm the delivery assistant for {brand}. We tried to deliver your order {order}, but couldn't.\nTo stop these messages, reply STOP at any time.",
        "hinglish": "Namaste{name}! Yeh {brand} ka delivery assistant hai. Humne aapka order {order} deliver karne ki koshish ki, par ho nahi paya.\nMessages band karne ke liye kabhi bhi STOP likhein.",
        "hi": "नमस्ते{name}! यह {brand} का डिलीवरी असिस्टेंट है। हमने आपका ऑर्डर {order} पहुँचाने की कोशिश की, पर हो नहीं पाया।\nमैसेज बंद करने के लिए कभी भी STOP लिखें।",
        "ta": "வணக்கம்{name}! இது {brand} டெலிவரி உதவியாளர். உங்கள் ஆர்டர் {order} டெலிவரி செய்ய முயன்றோம், ஆனால் முடியவில்லை.\nமெசேஜ்களை நிறுத்த எப்போது வேண்டுமானாலும் STOP என அனுப்பவும்.",
    },
    # Why the delivery failed. The first question follows in the same message.
    "why_unreachable": {
        "en": "We couldn't reach you.",
        "hinglish": "Us samay aapse contact nahi ho paya.",
        "hi": "उस समय आपसे संपर्क नहीं हो पाया।",
        "ta": "அப்போது உங்களை தொடர்பு கொள்ள முடியவில்லை.",
    },
    "why_later": {
        "en": "You asked us to come another time.",
        "hinglish": "Aapne kisi aur samay aane ko kaha tha.",
        "hi": "आपने किसी और समय आने को कहा था।",
        "ta": "வேறு நேரத்தில் வரும்படி கேட்டிருந்தீர்கள்.",
    },
    "why_refused": {
        "en": "The courier told us the parcel was refused.",
        "hinglish": "Courier ne bataya ki parcel lene se mana kiya gaya.",
        "hi": "कूरियर ने बताया कि पार्सल लेने से मना किया गया।",
        "ta": "பார்சல் வாங்க மறுக்கப்பட்டதாக கூரியர் தெரிவித்தார்.",
    },
    "why_not_ordered": {
        "en": "The courier told us you didn't place this order.",
        "hinglish": "Courier ne bataya ki yeh order aapne nahi kiya.",
        "hi": "कूरियर ने बताया कि यह ऑर्डर आपने नहीं किया।",
        "ta": "இந்த ஆர்டரை நீங்கள் செய்யவில்லை என்று கூரியர் தெரிவித்தார்.",
    },
    "why_cash": {
        "en": "The cash wasn't ready at the door.",
        "hinglish": "Us samay cash ready nahi tha.",
        "hi": "उस समय नकद तैयार नहीं था।",
        "ta": "அப்போது பணம் தயாராக இல்லை.",
    },
    "why_address": {
        "en": "Our courier couldn't find your address.",
        "hinglish": "Courier ko aapka address nahi mila.",
        "hi": "कूरियर को आपका पता नहीं मिला।",
        "ta": "கூரியருக்கு உங்கள் முகவரி கிடைக்கவில்லை.",
    },
    "why_address_pincode": {
        "en": "The pincode doesn't match your address.",
        "hinglish": "Pincode aapke address se match nahi karta.",
        "hi": "पिनकोड आपके पते से मेल नहीं खाता।",
        "ta": "பின்கோடு உங்கள் முகவரியுடன் பொருந்தவில்லை.",
    },
    "why_address_house": {
        "en": "The house number is missing from your address.",
        "hinglish": "Aapke address mein ghar ka number nahi hai.",
        "hi": "आपके पते में मकान नंबर नहीं है।",
        "ta": "உங்கள் முகவரியில் வீட்டு எண் இல்லை.",
    },
    "why_address_landmark": {
        "en": "Our courier couldn't find the place and needs a landmark.",
        "hinglish": "Courier ko jagah nahi mili, ek landmark chahiye.",
        "hi": "कूरियर को जगह नहीं मिली, एक लैंडमार्क चाहिए।",
        "ta": "கூரியருக்கு இடம் கிடைக்கவில்லை, ஒரு அடையாள இடம் தேவை.",
    },
    # Questions
    "ask_day": {
        "en": "When should we come? We can deliver on {days}. Please also say morning, afternoon or evening.",
        "hinglish": "Hum kab aayein? Hum {days} ko aa sakte hain. Subah, dopahar ya shaam bhi batayein.",
        "hi": "हम कब आएँ? हम {days} को आ सकते हैं। सुबह, दोपहर या शाम भी बताएँ।",
        "ta": "எப்போது வரலாம்? நாங்கள் வரக்கூடிய நாட்கள்: {days}. காலை, மதியம் அல்லது மாலை என்றும் சொல்லுங்கள்.",
    },
    "ask_slot": {
        "en": "{day}: morning, afternoon or evening?",
        "hinglish": "{day}: subah, dopahar ya shaam?",
        "hi": "{day}: सुबह, दोपहर या शाम?",
        "ta": "{day}: காலை, மதியம் அல்லது மாலை?",
    },
    "ask_want": {
        "en": "Do you still want it? Reply YES or NO.",
        "hinglish": "Kya aapko yeh abhi bhi chahiye? YES ya NO likhein.",
        "hi": "क्या आपको यह अब भी चाहिए? हाँ या नहीं लिखें।",
        "ta": "உங்களுக்கு இது இன்னும் வேண்டுமா? ஆம் அல்லது இல்லை என அனுப்பவும்.",
    },
    "ask_cash": {
        "en": "Would you like to pay online instead? Reply YES for a payment link, or tell me a day to bring it again.",
        "hinglish": "Kya aap online pay karna chahenge? Payment link ke liye YES likhein, ya batayein ki dobara kis din aayein.",
        "hi": "क्या आप ऑनलाइन भुगतान करना चाहेंगे? पेमेंट लिंक के लिए हाँ लिखें, या बताएँ कि दोबारा किस दिन आएँ।",
        "ta": "ஆன்லைனில் செலுத்த விரும்புகிறீர்களா? பேமெண்ட் லிங்க் வேண்டுமென்றால் ஆம் என அனுப்பவும், அல்லது மீண்டும் எந்த நாள் வரலாம் என்று சொல்லுங்கள்.",
    },
    "ask_address": {
        "en": "Please send the full address: house number, street and area, with the 6-digit pincode and a landmark nearby.",
        "hinglish": "Please poora address bhejein: ghar number, gali aur area, saath mein 6-digit pincode aur paas ka landmark.",
        "hi": "कृपया पूरा पता भेजें: मकान नंबर, गली और इलाका, साथ में 6 अंकों का पिनकोड और पास का लैंडमार्क।",
        "ta": "முழு முகவரியை அனுப்பவும்: வீட்டு எண், தெரு, பகுதி, 6 இலக்க பின்கோடு மற்றும் அருகிலுள்ள அடையாள இடம்.",
    },
    "ask_pincode": {
        "en": "What is the 6-digit pincode for this address?",
        "hinglish": "Is address ka 6-digit pincode kya hai?",
        "hi": "इस पते का 6 अंकों का पिनकोड क्या है?",
        "ta": "இந்த முகவரியின் 6 இலக்க பின்கோடு என்ன?",
    },
    "ask_change": {
        "en": "No problem. What should I change?",
        "hinglish": "Koi baat nahi. Kya badalna hai?",
        "hi": "कोई बात नहीं। क्या बदलना है?",
        "ta": "பரவாயில்லை. எதை மாற்ற வேண்டும்?",
    },
    "ask_confirm": {
        "en": "Please check:\n{summary}\n\nIs this correct? Reply YES or NO.",
        "hinglish": "Please check karein:\n{summary}\n\nKya yeh sahi hai? YES ya NO likhein.",
        "hi": "कृपया जाँच लें:\n{summary}\n\nक्या यह सही है? हाँ या नहीं लिखें।",
        "ta": "சரிபார்க்கவும்:\n{summary}\n\nஇது சரியா? ஆம் அல்லது இல்லை என அனுப்பவும்.",
    },
    "add_landmark": {
        "en": "If there is a landmark nearby, send that too.",
        "hinglish": "Paas mein koi landmark ho to woh bhi bhejein.",
        "hi": "पास में कोई लैंडमार्क हो तो वह भी भेजें।",
        "ta": "அருகில் அடையாள இடம் இருந்தால் அதையும் அனுப்பவும்.",
    },
    "ask_confirm_return": {
        "en": "I'll cancel the delivery and send the parcel back to {brand}. Are you sure? Reply YES or NO.",
        "hinglish": "Delivery cancel hogi aur parcel {brand} ko wapas jayega. Pakka? YES ya NO likhein.",
        "hi": "डिलीवरी रद्द होगी और पार्सल {brand} को वापस जाएगा। क्या यह पक्का है? हाँ या नहीं लिखें।",
        "ta": "டெலிவரி ரத்து செய்யப்பட்டு பார்சல் {brand}-க்கு திருப்பி அனுப்பப்படும். உறுதியா? ஆம் அல்லது இல்லை என அனுப்பவும்.",
    },
    # Problems with what they sent
    "bad_day": {
        "en": "Sorry, we can't deliver then.",
        "hinglish": "Sorry, us samay delivery nahi ho sakti.",
        "hi": "माफ़ कीजिए, उस समय डिलीवरी नहीं हो सकती।",
        "ta": "மன்னிக்கவும், அப்போது டெலிவரி செய்ய முடியாது.",
    },
    "bad_pincode": {
        "en": "Sorry, we don't deliver to {pincode}. Please check the pincode and send it again.",
        "hinglish": "Sorry, hum {pincode} par delivery nahi karte. Please pincode check karke dobara bhejein.",
        "hi": "माफ़ कीजिए, हम {pincode} पर डिलीवरी नहीं करते। कृपया पिनकोड जाँचकर दोबारा भेजें।",
        "ta": "மன்னிக்கவும், {pincode} பகுதிக்கு நாங்கள் டெலிவரி செய்வதில்லை. பின்கோடை சரிபார்த்து மீண்டும் அனுப்பவும்.",
    },
    "typo_pincode": {
        "en": "That pincode doesn't look right. A pincode has 6 digits. Please send it again.",
        "hinglish": "Yeh pincode sahi nahi lagta. Pincode mein 6 digit hote hain. Please dobara bhejein.",
        "hi": "यह पिनकोड सही नहीं लगता। पिनकोड में 6 अंक होते हैं। कृपया दोबारा भेजें।",
        "ta": "இந்த பின்கோடு சரியாக இல்லை. பின்கோடில் 6 இலக்கங்கள் இருக்கும். மீண்டும் அனுப்பவும்.",
    },
    # Results
    "saved": {
        "en": "✅ Done. This is saved:\n{summary}",
        "hinglish": "✅ Ho gaya. Yeh save ho gaya hai:\n{summary}",
        "hi": "✅ हो गया। यह सेव हो गया है:\n{summary}",
        "ta": "✅ முடிந்தது. இது பதிவாகியுள்ளது:\n{summary}",
    },
    "pay_link": {
        "en": "Pay here: {link}",
        "hinglish": "Yahan pay karein: {link}",
        "hi": "यहाँ भुगतान करें: {link}",
        "ta": "இங்கே செலுத்தவும்: {link}",
    },
    "returned": {
        "en": "✅ Done. The parcel will go back to {brand}. Thank you for telling us.",
        "hinglish": "✅ Ho gaya. Parcel {brand} ko wapas jayega. Batane ke liye dhanyavaad.",
        "hi": "✅ हो गया। पार्सल {brand} को वापस जाएगा। बताने के लिए धन्यवाद।",
        "ta": "✅ முடிந்தது. பார்சல் {brand}-க்கு திரும்ப அனுப்பப்படும். தெரிவித்ததற்கு நன்றி.",
    },
    "all_set": {
        "en": "You're all set. We'll come on {day}: {slot}.",
        "hinglish": "Sab set hai. Hum {day} ko aayenge: {slot}.",
        "hi": "सब तय है। हम {day} को आएँगे: {slot}।",
        "ta": "எல்லாம் தயார். நாங்கள் {day} வருவோம்: {slot}.",
    },
    "going_back": {
        "en": "This parcel is already booked to go back to {brand}.",
        "hinglish": "Yeh parcel {brand} ko wapas jaane ke liye book ho chuka hai.",
        "hi": "यह पार्सल {brand} को वापस जाने के लिए बुक हो चुका है।",
        "ta": "இந்த பார்சல் {brand}-க்கு திரும்ப அனுப்ப ஏற்கனவே பதிவாகியுள்ளது.",
    },
    "not_saved_yet": {
        "en": "Thank you, I've noted this. Our system hasn't confirmed it yet. I'll tell you here as soon as it does.",
        "hinglish": "Dhanyavaad, note kar liya hai. System ne abhi confirm nahi kiya. Confirm hote hi yahin batayenge.",
        "hi": "धन्यवाद, नोट कर लिया है। सिस्टम ने अभी पुष्टि नहीं की है। होते ही यहीं बताएँगे।",
        "ta": "நன்றி, குறித்துக்கொண்டோம். சிஸ்டம் இன்னும் உறுதி செய்யவில்லை. உறுதியானதும் இங்கேயே சொல்கிறோம்.",
    },
    # Everything else
    "no_promises": {
        "en": "I can't offer or promise refunds or discounts. I can bring the parcel again or send it back.",
        "hinglish": "Hum refund ya discount ka vaada nahi kar sakte. Parcel dobara la sakte hain ya wapas bhej sakte hain.",
        "hi": "हम रिफंड या छूट का वादा नहीं कर सकते। पार्सल दोबारा ला सकते हैं या वापस भेज सकते हैं।",
        "ta": "ரீஃபண்ட் அல்லது தள்ளுபடி பற்றி எங்களால் உறுதி அளிக்க முடியாது. பார்சலை மீண்டும் கொண்டு வரலாம் அல்லது திருப்பி அனுப்பலாம்.",
    },
    "order_info": {
        "en": "I'm an automatic assistant for {brand} deliveries. This is about your order {order}.",
        "hinglish": "Yeh {brand} deliveries ka automatic assistant hai. Baat aapke order {order} ki hai.",
        "hi": "यह {brand} डिलीवरी का ऑटोमैटिक असिस्टेंट है। बात आपके ऑर्डर {order} की है।",
        "ta": "இது {brand} டெலிவரிக்கான தானியங்கி உதவியாளர். உங்கள் ஆர்டர் {order} பற்றி பேசுகிறோம்.",
    },
    "person": {
        "en": "I'm passing this to our team. A person will reply to you here.",
        "hinglish": "Yeh hum apni team ko de rahe hain. Koi aapko yahin reply karega.",
        "hi": "यह हम अपनी टीम को दे रहे हैं। कोई आपको यहीं जवाब देगा।",
        "ta": "இதை எங்கள் குழுவிடம் ஒப்படைக்கிறோம். ஒருவர் இங்கேயே பதில் அளிப்பார்.",
    },
    "sorry_bye": {
        "en": "I'm sorry for the trouble. I'll end this chat here. If you need us, reply HELP and a person from our team will answer.",
        "hinglish": "Pareshani ke liye maaf kijiye. Yeh chat yahin khatam karte hain. Zaroorat ho to HELP likhein, hamari team jawab degi.",
        "hi": "परेशानी के लिए माफ़ कीजिए। यह चैट यहीं समाप्त करते हैं। ज़रूरत हो तो HELP लिखें, हमारी टीम जवाब देगी।",
        "ta": "சிரமத்திற்கு மன்னிக்கவும். இந்த சாட்டை இங்கே முடிக்கிறோம். உதவி தேவைப்பட்டால் HELP என அனுப்பவும், எங்கள் குழு பதில் அளிக்கும்.",
    },
    "stopped": {
        "en": "Done. You won't get any more messages from us.",
        "hinglish": "Ho gaya. Ab hamari taraf se aur message nahi aayenge.",
        "hi": "हो गया। अब हमारी ओर से और मैसेज नहीं आएँगे।",
        "ta": "முடிந்தது. இனி எங்களிடமிருந்து மெசேஜ் வராது.",
    },
    "not_understood": {
        "en": "Sorry, I didn't get that. I can only help with this delivery.",
        "hinglish": "Sorry, yeh samajh nahi aaya. Hum sirf is delivery mein madad kar sakte hain.",
        "hi": "माफ़ कीजिए, यह समझ नहीं आया। हम सिर्फ़ इस डिलीवरी में मदद कर सकते हैं।",
        "ta": "மன்னிக்கவும், புரியவில்லை. இந்த டெலிவரி பற்றி மட்டுமே எங்களால் உதவ முடியும்.",
    },
    "reminder": {
        "en": "Reminder: your {brand} order {awb} is waiting for your reply.",
        "hinglish": "Reminder: aapke {brand} order {awb} ke liye aapke reply ka intezaar hai.",
        "hi": "याद दिला दें: आपके {brand} ऑर्डर {awb} के लिए आपके जवाब का इंतज़ार है।",
        "ta": "நினைவூட்டல்: உங்கள் {brand} ஆர்டர் {awb}-க்கு உங்கள் பதிலுக்காக காத்திருக்கிறோம்.",
    },
}

# Single words: labels in a summary, times of day, and the tap-to-reply buttons.
WORDS = {
    "address": {"en": "Address", "hinglish": "Address", "hi": "पता", "ta": "முகவரி"},
    "landmark": {"en": "Landmark", "hinglish": "Landmark", "hi": "लैंडमार्क", "ta": "அடையாள இடம்"},
    "pincode": {"en": "Pincode", "hinglish": "Pincode", "hi": "पिनकोड", "ta": "பின்கோடு"},
    "date": {"en": "Day", "hinglish": "Din", "hi": "दिन", "ta": "நாள்"},
    "slot": {"en": "Time", "hinglish": "Time", "hi": "समय", "ta": "நேரம்"},
    "payment": {"en": "Payment", "hinglish": "Payment", "hi": "भुगतान", "ta": "கட்டணம்"},
    "online": {"en": "Pay online", "hinglish": "Online pay", "hi": "ऑनलाइन भुगतान", "ta": "ஆன்லைனில் செலுத்துதல்"},
    "morning": {"en": "Morning", "hinglish": "Subah", "hi": "सुबह", "ta": "காலை"},
    "afternoon": {"en": "Afternoon", "hinglish": "Dopahar", "hi": "दोपहर", "ta": "மதியம்"},
    "evening": {"en": "Evening", "hinglish": "Shaam", "hi": "शाम", "ta": "மாலை"},
    "yes": {"en": "Yes", "hinglish": "Haan", "hi": "हाँ", "ta": "ஆம்"},
    "no": {"en": "No", "hinglish": "Nahi", "hi": "नहीं", "ta": "இல்லை"},
    "or": {"en": "or", "hinglish": "ya", "hi": "या", "ta": "அல்லது"},
}
DAYS = {
    "en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(),
    "hinglish": "Somvaar Mangalvaar Budhvaar Guruvaar Shukravaar Shanivaar Ravivaar".split(),
    "hi": "सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split(),
    "ta": "திங்கட்கிழமை செவ்வாய்க்கிழமை புதன்கிழமை வியாழக்கிழமை வெள்ளிக்கிழமை சனிக்கிழமை ஞாயிற்றுக்கிழமை".split(),
}
_ENGLISH_MONTHS = "January February March April May June July August September October November December".split()
MONTHS = {
    "en": _ENGLISH_MONTHS, "hinglish": _ENGLISH_MONTHS,
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "ta": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split(),
}

# The voice call. Hinglish is a way of writing; spoken, it is Hindi. No address or phone number is ever read out.
CALL = {
    "hello": {
        "en": "Hello. This is the delivery assistant for your {brand} order.",
        "hi": "नमस्ते। यह आपके {brand} ऑर्डर का डिलीवरी असिस्टेंट है।",
        "ta": "வணக்கம். இது உங்கள் {brand} ஆர்டருக்கான டெலிவரி உதவியாளர்.",
    },
    "day": {
        "en": "For delivery on {day}, press 1.",
        "hi": "{day} को डिलीवरी के लिए 1 दबाएँ।",
        "ta": "{day} டெலிவரிக்கு 1 அழுத்தவும்.",
    },
    "pay": {
        "en": "To pay online instead of cash, press 2.",
        "hi": "नकद की जगह ऑनलाइन भुगतान के लिए 2 दबाएँ।",
        "ta": "பணத்திற்கு பதிலாக ஆன்லைனில் செலுத்த 2 அழுத்தவும்.",
    },
    "cancel": {
        "en": "To cancel the order, press 3.",
        "hi": "ऑर्डर रद्द करने के लिए 3 दबाएँ।",
        "ta": "ஆர்டரை ரத்து செய்ய 3 அழுத்தவும்.",
    },
    "person": {
        "en": "To get help from a person, press 9.",
        "hi": "हमारी टीम से मदद के लिए 9 दबाएँ।",
        "ta": "எங்கள் குழுவின் உதவிக்கு 9 அழுத்தவும்.",
    },
    "stop": {
        "en": "To stop all calls and messages, press 0.",
        "hi": "सभी कॉल और मैसेज बंद करने के लिए 0 दबाएँ।",
        "ta": "எல்லா அழைப்புகளையும் மெசேஜ்களையும் நிறுத்த 0 அழுத்தவும்.",
    },
    "address": {
        "en": "We need your full address. Please send it in the chat after this call.",
        "hi": "हमें आपका पूरा पता चाहिए। कृपया इस कॉल के बाद उसे चैट में भेजें।",
        "ta": "உங்கள் முழு முகவரி தேவை. இந்த அழைப்பிற்கு பிறகு அதை சாட்டில் அனுப்பவும்.",
    },
    "slot": {
        "en": "For morning, press 1. For afternoon, press 2. For evening, press 3.",
        "hi": "सुबह के लिए 1, दोपहर के लिए 2, शाम के लिए 3 दबाएँ।",
        "ta": "காலைக்கு 1, மதியத்திற்கு 2, மாலைக்கு 3 அழுத்தவும்.",
    },
    "got_address": {
        "en": "You sent us a new address in the chat.",
        "hi": "आपने चैट में नया पता भेजा है।",
        "ta": "சாட்டில் புதிய முகவரி அனுப்பியுள்ளீர்கள்.",
    },
    "got_pay": {
        "en": "You want to pay online.",
        "hi": "आप ऑनलाइन भुगतान करना चाहते हैं।",
        "ta": "ஆன்லைனில் செலுத்த விரும்புகிறீர்கள்.",
    },
    "got_day": {
        "en": "You want delivery on {day}. Time: {slot}.",
        "hi": "आप {day} को डिलीवरी चाहते हैं। समय: {slot}।",
        "ta": "{day} டெலிவரி வேண்டும் என்று கேட்டுள்ளீர்கள். நேரம்: {slot}.",
    },
    "got_return": {
        "en": "You want to cancel this order and send it back.",
        "hi": "आप यह ऑर्डर रद्द करके वापस भेजना चाहते हैं।",
        "ta": "இந்த ஆர்டரை ரத்து செய்து திருப்பி அனுப்ப விரும்புகிறீர்கள்.",
    },
    "yes_no": {
        "en": "If this is correct, press 1. If not, press 2.",
        "hi": "सही है तो 1 दबाएँ। नहीं तो 2 दबाएँ।",
        "ta": "சரி என்றால் 1 அழுத்தவும். இல்லையென்றால் 2 அழுத்தவும்.",
    },
    "saved": {
        "en": "That is saved.",
        "hi": "यह सेव हो गया।",
        "ta": "இது பதிவாகியுள்ளது.",
    },
    "wrong_key": {
        "en": "That key does not work here.",
        "hi": "यह बटन यहाँ काम नहीं करता।",
        "ta": "அந்த எண் இங்கே வேலை செய்யாது.",
    },
    "bye_done": {
        "en": "Thank you. It is done, and the details are in the chat. Goodbye.",
        "hi": "धन्यवाद। काम हो गया है, और जानकारी चैट में है। नमस्ते।",
        "ta": "நன்றி. முடிந்தது, விவரங்கள் சாட்டில் உள்ளன. வணக்கம்.",
    },
    "bye_pending": {
        "en": "Thank you. We have noted it, but it is not confirmed yet. We will tell you in the chat. Goodbye.",
        "hi": "धन्यवाद। हमने नोट कर लिया है, पर अभी पुष्टि नहीं हुई है। चैट में बताएँगे। नमस्ते।",
        "ta": "நன்றி. குறித்துக்கொண்டோம், ஆனால் இன்னும் உறுதியாகவில்லை. சாட்டில் சொல்கிறோம். வணக்கம்.",
    },
    "bye_person": {
        "en": "A person from our team will reply to you in the chat. Goodbye.",
        "hi": "हमारी टीम से कोई आपको चैट में जवाब देगा। नमस्ते।",
        "ta": "எங்கள் குழுவில் ஒருவர் சாட்டில் பதில் அளிப்பார். வணக்கம்.",
    },
    "bye_stopped": {
        "en": "We will not call or message you again. Goodbye.",
        "hi": "हम आपको दोबारा कॉल या मैसेज नहीं करेंगे। नमस्ते।",
        "ta": "இனி உங்களை அழைக்கவோ மெசேஜ் அனுப்பவோ மாட்டோம். வணக்கம்.",
    },
}


def say(language: str, key: str, **values) -> str:
    return CHAT[key][language].format(**values)


def word(language: str, key: str) -> str:
    return WORDS[key][language]


def day_text(language: str, day: str | date) -> str:
    """Such as "Thursday, 24 December"."""
    day = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{DAYS[language][day.weekday()]}, {day.day} {MONTHS[language][day.month - 1]}"


def days_text(language: str, days: list[date]) -> str:
    names = [day_text(language, d) for d in days]
    return names[0] if len(names) == 1 else f"{'; '.join(names[:-1])} {word(language, 'or')} {names[-1]}"


def order_text(parcel: dict) -> str:
    """The parcel as the customer knows it, such as "DLV123 (Kurta, ₹749)"."""
    details = [parcel["item"]] + ([f"₹{parcel['amount']}"] if parcel["cash"] and parcel["amount"] else [])
    return f"{parcel['awb']} ({', '.join(details)})"


def summary(language: str, details: dict) -> str:
    """What was agreed, one line each."""
    lines = []
    for field in ("address", "landmark", "pincode", "date", "slot"):
        value = details.get(field)
        if value:
            value = day_text(language, value) if field == "date" else word(language, value) if field == "slot" else value
            lines.append(f"*{word(language, field)}:* {value}")
    if details.get("prepaid"):
        lines.append(f"*{word(language, 'payment')}:* {word(language, 'online')}")
    return "\n".join(lines)
