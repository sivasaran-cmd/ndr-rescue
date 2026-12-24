"""What customers write, by meaning and language. To teach the agent new wording, add it here.

"tanglish" is Tamil in Latin letters. "|" separates phrases, "*" means any ending, ".." skips up to three words.
"""
from .words import phrases

SAID = {
    # They want no more messages. This is final, so only clear phrases belong here.
    "stop": {
        "en": """stop messag* | stop text* | stop send* | stop contact* | stop calling | stop spam* | no more message* |
            no more text* | no more call* | dont messag* | dont text | dont contact | dont ever message | dont ever text |
            dont ever contact | dont keep messag* | dont send me message* | dont send message* | dont send any message* |
            do not messag* | do not text | do not contact | do not send me message* | do not send message* | do not disturb |
            never message me | never contact me | never text me | unsubscribe | opt out | opt me out | remove me |
            remove my number | delete my number | take me off | take my number off | leave me alone""",
        "hinglish": """message mat | messages mat | msg mat | sms mat | message band | messages band | msg band | message na bhej* |
            msg na bhej* | message nahi chahiye | messages nahi chahiye | message nahi bhej* | bhejna band | contact mat |
            contact na kar* | call mat kar* | phone mat kar* | number hata* | list se hata*""",
        "hi": """मैसेज मत | मेसेज मत | संदेश मत | मैसेज न | मेसेज न | संदेश न | मैसेज ना | संदेश ना | मैसेज बंद | मेसेज बंद | संदेश बंद |
            मैसेज भेजना बंद | मेसेज भेजना बंद | मैसेज नहीं चाहिए | संदेश नहीं चाहिए | संपर्क मत | संपर्क न | कॉल मत | फोन मत | नंबर हटा*""",
        "ta": """மெசேஜ் அனுப்பாதீ* | மெசேஜ் அனுப்பாதே | மெசேஜ் அனுப்ப வேண்டாம் | மெசேஜ் அனுப்ப வேணாம் | மெசேஜ் பண்ணாதீ* |
            மெசேஜ் பண்ணாதே | மெசேஜ் பண்ண வேண்டாம் | மெசேஜ் வேண்டாம் | மெசேஜ் வேணாம் | செய்தி அனுப்பாதீ* | செய்தி அனுப்ப வேண்டாம் |
            தொடர்பு கொள்ளாதீ* | தொடர்பு கொள்ள வேண்டாம் | கால் பண்ணாதீ* | அழைக்காதீ* | அழைக்க வேண்டாம்""",
        "tanglish": """message anupadh* | message anupath* | message pannadh* | message pannath* | message vendam | message venam |
            message anupa vendam | msg anupadh* | msg pannadh* | msg vendam | call pannadh* | contact pannadh*""",
    },
    "abuse": {
        "en": """idiot* | stupid* | useless | fools | foolish | moron* | loser* | clown* | bloody | fuck* | shit* | bullshit | crap |
            bastard* | bitch* | asshole* | dumb* | pathetic | rubbish | garbage | nonsense | disgusting | shameless | shame on |
            horrible company | horrible service | terrible company | terrible service | worst company | worst service |
            worst courier | worst people | third class | go to hell | get lost | shut up | wast* my time | waste of time |
            cheater* | thieves | thief | liar* | scammer* | fraudster* | you .. fraud* | joke of a | hate you | sick of you | fed up""",
        "hinglish": """bekar | pagal* | bakwas* | dimag mat | dimag .. kharab | dimag kha* | pareshan mat | pareshan kar* | tang mat |
            tang kar* | chor ho | chor log | sab chor | chutiy* | madarchod | bhenchod | behenchod | bsdk | bhosd* | gandu |
            harami* | kamine | kamina | kutte | kutta | gadhe | gadha | ullu | nalayak* | nikamm* | ghatiya | faltu | wahiyat |
            sharam aani | sharam karo | sharam nahi | besharam* | bhaad me* | dafa ho* | chup raho | chup karo | time waste |
            time barbad | dhokebaaz | fraud ho | fraud log""",
        "hi": """बेकार | पागल* | बकवास | दिमाग मत | दिमाग खराब | दिमाग खा* | परेशान मत | परेशान कर* | तंग मत | तंग कर* | चोर | चूतिय* |
            मादरचोद | बहनचोद | भोसड़* | गांडू | हरामी* | कमीन* | साले | कुत्त* | गधे | गधा | उल्लू | नालायक* | निकम्म* | घटिया | फालतू |
            वाहियात | बेशर्म* | शर्म आनी | शर्म करो | शर्म नहीं | भाड़ में | दफा हो* | चुप रहो | टाइम बर्बाद | समय बर्बाद | धोखेबाज*""",
        "ta": """பயனற்ற* | பயனில்லாத* | உதவாத* | தொல்லை | தொந்தரவு | முட்டாள்* | பைத்திய* | நாயே | கேவல* | மோசமான சர்வீஸ் | மோசமான சேவை |
            ரொம்ப மோசம் | திருட* | ஏமாற்று* | வெட்க* | சனியன்* | எரிச்சல்* | நேரத்தை வீணா* | லூசு*""",
        "tanglish": """loosu | muttal* | paithiyam | thollai | kevalam* | mosamana | romba mosam | thirudan* | emathu* | thevdiya* |
            thevidiya* | punda* | waste fellow*""",
    },
    # They ask for money off. We never promise it.
    "money": {
        "en": """refund* | discount* | cashback | cash back | money back | compensat* | coupon* | promo code | voucher* | any offer* |
            some offer* | percent off | rupees off | rs off | knock .. off | less price | less amount | lower price | lower the price |
            lower the amount | reduce .. price | reduce .. amount | reduce .. rate | price .. reduce* | cheaper | half price |
            best price | final price | last price | negotiat* | bargain | for free | free delivery | free of cost | make it free |
            waive* | too costly | too expensive""",
        "hinglish": """paisa wapas | paise wapas | chhoot | kam karo | kam kar do | kam kar dijiye | kam kijiye | kam karke | kam me doge |
            price kam | rate kam | daam kam | paisa kam | paise kam | thoda kam | kuch kam | sasta | saste me* | muft | free me |
            free mein | offer hai | offer do | offer milega""",
        "hi": """रिफंड* | डिस्काउंट* | छूट | कैशबैक | पैसे वापस | पैसा वापस | कम करो | कम कर दो | कम कर दीजिए | कम कीजिए | कम में दे* |
            दाम कम | कीमत कम | रेट कम | पैसे कम | थोड़ा कम | कुछ कम | सस्ता | सस्ते में | मुफ्त | फ्री में | फ्री डिलीवरी | ऑफर""",
        "ta": """ரீஃபண்ட்* | ரீபண்ட்* | ரிஃபண்ட்* | தள்ளுபடி* | டிஸ்கவுண்ட்* | டிஸ்கவுன்ட்* | கேஷ்பேக் | ஆஃபர்* | விலை .. குறை* |
            விலையை .. குறை* | கம்மி* | குறைத்து .. கொடு* | குறைத்து .. தா* | குறைச்சு* | குறைக்க முடியுமா | பணம் திரும்ப |
            பணத்தை திரும்ப* | பணத்தை திருப்பி* | இலவச*""",
        "tanglish": """kammi* | korachu | koracha | kuraichu | thallupadi | rate kora* | price kora* | vilai kora* | vilai kurai* |
            panam thirumba | free ah""",
    },
    # Only a person can settle it.
    "person": {
        "en": """human | real person | actual person | customer care | customer service | customer support | support team |
            talk to someone | talk to .. person | talk to .. agent | talk to .. manager | speak to someone | speak to .. person |
            speak to .. agent | speak to .. manager | speak with someone | connect me | call me back | call me now | call me please |
            please call me | give me a call | need help | need some help | help me | manager | supervisor | complaint* |
            already received | already delivered | already got it | already came | received it already | got it already |
            got delivered | was delivered | i have received | i received the | wrong number | not my number | damaged | broken |
            defective | tampered""",
        "hinglish": """call karo | call kijiye | call kar lo | phone karo | phone kijiye | phone kar lo | baat karni | baat karna |
            baat karao | baat karwa* | baat kara do | kisi se baat | insaan | mil gaya | mil gayi | mil chuka | mil chuki |
            deliver ho gaya | deliver ho chuka | delivery ho gayi | galat number | mera number nahi | toota hua | kharab nikla |
            shikayat | madad chahiye""",
        "hi": """कॉल करो | कॉल करें | कॉल कीजिए | फोन करो | फोन करें | फोन कीजिए | बात करनी | बात करना | बात कराओ | बात कराइए |
            बात करवा* | किसी से बात | इंसान | मिल गया | मिल गई | मिल चुका | मिल चुकी | डिलीवर हो गया | डिलीवर हो चुका |
            डिलीवरी हो गई | गलत नंबर | रॉन्ग नंबर | टूटा हुआ | खराब निकला | शिकायत | मदद चाहिए | मैनेजर""",
        "ta": """கால் பண்ணு* | கால் செய்* | போன் பண்ணு* | ஃபோன் பண்ணு* | அழையுங்கள் | பேச வேண்டும் | பேசணும் | பேச முடியுமா | மனிதர்* |
            மேனேஜர்* | கிடைத்துவிட்டது | கிடைத்து விட்டது | கிடைச்சிருச்சு | கிடைச்சுடுச்சு | கிடைச்சுருச்சு | வந்துவிட்டது |
            வந்து விட்டது | வந்துருச்சு | வந்துடுச்சு | தவறான எண் | தவறான நம்பர் | ராங் நம்பர் | உடைந்து* | உடைஞ்சு* | புகார்* |
            உதவி வேண்டும் | உதவி தேவை""",
        "tanglish": """call pannu* | phone pannu* | pesanum | pesa mudiyuma | kedachiruchu | kidaichiruchu | kedachiduchu |
            vandhuruchu | vandhuduchu | vanthuruchu | thappana number | odanju* | udanju* | help pannu*""",
    },
    # Clear words for sending it back. They win even when a day is mentioned.
    "cancel": {
        "en": """cancel* | return it | return this | return the | return my | send .. back | take .. back | never ordered |
            didnt order | did not order | not ordered | havent ordered | have not ordered | not my order | not my parcel |
            refus* | reject*""",
        "hinglish": """wapas le* | wapas bhej* | wapas kar* | wapis le* | wapis bhej* | wapis kar* | return kar* | return le* |
            return bhej* | order nahi kiya | order nahi kiye | order nahi diya | order hi nahi | nahi kiya order | order nhi kiya""",
        "hi": """रद्द | कैंसल* | कैंसिल* | वापस ले* | वापस भेज* | वापस कर* | वापिस ले* | वापिस भेज* | वापिस कर* | रिटर्न* |
            ऑर्डर नहीं किया | ऑर्डर नहीं दिया | ऑर्डर ही नहीं | नहीं किया ऑर्डर""",
        "ta": """ரத்து* | கேன்சல்* | கேன்ஸல்* | திருப்பி அனுப்பு* | திருப்பி எடு* | திருப்பி கொண்டு* | திரும்ப அனுப்பு* | திரும்ப எடு* |
            ரிட்டர்ன்* | ஆர்டர் செய்யவில்லை | ஆர்டர் செய்யவே இல்லை | ஆர்டர் செய்யல* | ஆர்டர் பண்ணல* | ஆர்டர் பண்ணவில்லை |
            ஆர்டர் பண்ணவே இல்ல* | ஆர்டர் போடல* | ஆர்டர் போடவில்லை""",
        "tanglish": """return pannu* | return edu* | thirupi anup* | thirupi edu* | thirumba anup* | thirumba edu* | order pannala* |
            order pannave* | order pannavilla* | order podala*""",
    },
    # Softer words. If they also name a day, they want it on that day instead.
    "unwanted": {
        "en": """dont want | do not want | not want | dont need | do not need | no longer want | no longer need | no longer required |
            not needed | not required | not interested | didnt place | did not place | never placed | didnt buy | did not buy |
            never bought | isnt mine | not mine | someone else ordered | by mistake | mistakenly | by accident | accidentally |
            changed my mind | change of mind | not taking | wont take | will not take | wont accept | will not accept |
            bought .. elsewhere | bought .. somewhere | bought another | already bought | already have one | already purchased |
            got .. elsewhere | got another one | purchased .. elsewhere | no need | dont deliver | do not deliver | dont send it |
            do not send it | dont bring | didnt like | dont like""",
        "hinglish": """nahi chahiye | nhi chahiye | nai chahiye | nahi chaiye | nhi chaiye | nahi lena | nhi lena | nahi lenge |
            nahi lunga | nahi lungi | nahi manga* | nahi mangwa* | mera nahi | mera order nahi | maine nahi kiya | kisi aur ka |
            zaroorat nahi | zaroorat nhi | mat bhej* | mat lao | mat lana | rehne do | rehne dijiye | rahne do | galti se |
            kahin aur se | dusri jagah se | khareed liya | le liya hai | man badal | mann badal | mann nahi | pasand nahi |
            accept nahi""",
        "hi": """नहीं चाहिए | नही चाहिए | नहीं चाहिये | नहीं लेना | नहीं लेनी | नहीं लेंगे | नहीं लूंगा | नहीं लूंगी | नहीं मंगाया |
            नहीं मंगवाया | नहीं मंगाई | मेरा नहीं | मेरा ऑर्डर नहीं | मैंने नहीं किया | किसी और का | जरूरत नहीं | आवश्यकता नहीं |
            मत भेज* | मत लाओ | मत लाना | मत लाइए | रहने दो | रहने दीजिए | गलती से | कहीं और से | दूसरी जगह से | खरीद लिया |
            ले लिया है | मन बदल* | मन नहीं | इच्छा नहीं | पसंद नहीं""",
        "ta": """வேண்டாம்* | வேணாம்* | வேண்டா | வேணா | தேவையில்லை | தேவை இல்லை | தேவையில்ல | தேவை இல்ல | தேவைப்படவில்லை |
            என்னுடையது இல்லை | என்னோடது இல்ல* | என் ஆர்டர் இல்லை | நான் வாங்கவில்லை | நான் வாங்கல* | தவறுதலாக |
            தெரியாமல் ஆர்டர் | வேறு கடையில்* | வேற கடையில* | வாங்கிட்டேன் | வாங்கிவிட்டேன் | மனசு மாறி* | மனம் மாறி* |
            பிடிக்கவில்லை | பிடிக்கல* | எடுக்க மாட்டேன் | வாங்க மாட்டேன் | அனுப்பாதீ*""",
        "tanglish": """vendam* | venam* | vena | thevai illa* | thevaiyilla* | theva illa* | ennodathu illa | naan vaangala |
            vera kadai* | vaangiten | vaangitten | manasu mari* | pudikala | pidikala | eduka maten | vaanga maten""",
    },
    "dont_cancel": {
        "en": "dont cancel | do not cancel | not cancel* | dont return | do not return",
        "hinglish": "cancel mat | cancel nahi | cancel na | return mat | wapas mat",
        "hi": "कैंसल मत | कैंसिल मत | कैंसल न | कैंसिल न | रद्द मत | रद्द न | वापस मत",
        "ta": """ரத்து செய்யாதீ* | ரத்து செய்ய வேண்டாம் | ரத்து வேண்டாம் | கேன்சல் பண்ணாதீ* | கேன்சல் பண்ண வேண்டாம் |
            கேன்சல் வேண்டாம் | திருப்பி அனுப்ப வேண்டாம்""",
        "tanglish": "cancel pannadh* | cancel pannath* | cancel vendam | cancel venam",
    },
    "wants": {
        "en": """i want it | i want this | i want the | still want | i do want | i need it | i need this | still need | will take it |
            ill take it | will accept | please deliver | deliver it | send it again | try again | come again | bring it""",
        "hinglish": """chahiye | chaiye | lena hai | le lunga | le lungi | le lenge | bhej do | bhej dena | bhej dijiye | bhejo |
            bhijwa* | la do | le aao | le aana | aa jao | aa jana | aa jaiye""",
        "hi": """चाहिए | चाहिये | लेना है | ले लूंगा | ले लूंगी | ले लेंगे | भेज दो | भेज दीजिए | भेज देना | भेजिए | ले आओ | ले आइए |
            आ जाओ | आ जाइए""",
        "ta": """வேண்டும்* | வேணும்* | வாங்கிக்கிறேன் | வாங்கிக்கொள்கிறேன் | அனுப்புங்கள் | அனுப்புங்க | கொண்டு வாங்க |
            கொண்டு வாருங்கள் | வாருங்கள் | கொடுங்க | கொடுங்கள்""",
        "tanglish": "vendum | venum | vaangikiren | anupunga | kondu vaanga | vaanga | kudunga | kodunga",
    },
    "yes": {
        "en": """yes | yeah | yea | yep | yup | ok | okay | okey | correct | confirm* | agreed | agree | absolutely | definitely | of course |
            go ahead | proceed | sounds good | looks good | works for me | that is fine | thats fine | thats right""",
        "hinglish": "haan | haanji | sahi | theek | thik | bilkul | pakka | yahi hai | chalega",
        "hi": "हां | जी हां | सही | ठीक | बिल्कुल | बिलकुल | पक्का | यही है | चलेगा | मंजूर",
        "ta": "ஆம் | ஆமா | ஆமாம் | ஆமாங்க | சரி | சரிங்க | சரிதான் | ஓகே | உறுதி*",
        "tanglish": "aama | aamam | aamanga | seri | sari | saringa | seringa",
    },
    # These are a yes only at the start or the end: "fine", but not "can you recommend a good phone".
    "yes_at_edge": {
        "en": "ya | sure | fine | right | exactly | done | perfect | great | good | alright | works | k | kk | do it",
        "hinglish": "ha | ji | jee | zaroor | accha | acha | kar do | kardo | kar dijiye",
        "hi": "हा | जी | जरूर | अच्छा | ओके | कर दो | कर दीजिए",
        "ta": "கண்டிப்பா* | நிச்சயமா* | பண்ணுங்க | செய்யுங்கள்",
        "tanglish": "kandippa | pannunga",
    },
    "no": {
        "en": "no | nope | nah | not correct | not right | not good | not ok | not okay | incorrect | wrong",
        "hinglish": "nahi | nahin | nhi | nai | mat | galat",
        "hi": "नहीं | नही | गलत | मत",
        "ta": "இல்லை | இல்ல | இல்லீங்க | இல்லங்க | தவறு | தப்பு",
        "tanglish": "illa | illai | ille | illinga | thappu | thavaru",
    },
    "prepaid": {
        "en": """pay online | online pay* | pay .. online | paying online | prepaid | pre paid | prepay | upi | gpay | g pay |
            google pay | googlepay | phonepe | phone pe | paytm | bhim | amazon pay | qr | scan .. pay | card payment | by card |
            with card | via card | use card | credit card | debit card | card machine | net banking | netbanking | bank transfer |
            online transfer | payment link | pay link | send .. link | pay now | pay digitally | digital payment*""",
        "hinglish": """online kar* | online de* | online se | card se | card chalega | qr bhej* | link bhej* | link de* | scan kar*""",
        "hi": """ऑनलाइन* | यूपीआई | यूपीआइ | पेमेंट लिंक | लिंक भेज* | लिंक दे* | गूगल पे | गूगलपे | जीपे | जी पे | फोन पे | फोनपे |
            पेटीएम | कार्ड से | क्यूआर | डिजिटल* | स्कैन*""",
        "ta": """ஆன்லைன்* | யுபிஐ* | யூபிஐ* | ஜிபே* | ஜி பே | கூகுள் பே* | கூகிள் பே* | போன்பே* | போன் பே | ஃபோன்பே* | பேடிஎம்* |
            கார்டு* | க்யூஆர்* | லிங்க் அனுப்பு* | லிங்க் கொடு* | பேமெண்ட் லிங்க் | டிஜிட்டல்* | ஸ்கேன்*""",
        "tanglish": "online la | online panna* | gpay la | gpay pannu* | gpay panna* | upi la | card la | link anup* | link kudu*",
    },
    "not_prepaid": {
        "en": "cant pay online | cannot pay online | dont have upi | dont have gpay | no upi | no gpay",
        "hinglish": "online nahi | upi nahi | gpay nahi | online payment nahi",
        "hi": "ऑनलाइन नहीं | यूपीआई नहीं | ऑनलाइन पेमेंट नहीं",
        "ta": "ஆன்லைன் வேண்டாம் | ஆன்லைன் முடியாது | ஜிபே இல்லை | யுபிஐ இல்லை",
        "tanglish": "gpay illa | upi illa | online vendam",
    },
    # Questions we can answer from the order itself.
    "about": {
        "en": """who are you | who is this | who r u | who are u | whos this | which company | what company | what order | which order |
            what parcel | which parcel | which product | what product | which item | what item | whats in | what is in |
            what did i order | order details | order number | tracking number | how much | what amount | total amount |
            what is the amount | what is the price | is this real | is this genuine | is this fake | is this a scam | is this scam |
            is this fraud | are you a bot | are you a robot | are you human | are you real | is this a bot | when will .. come |
            when will .. arrive | when will .. deliver* | when are you coming | where is my""",
        "hinglish": """kaun ho | kaun hai | kaun bol* | aap kaun | tum kaun | kon ho | kon hai | kon bol* | kaun si company |
            kaunsa order | kaun sa order | konsa order | kon sa order | kaunsa parcel | konsa parcel | kis cheez ka | kya order |
            isme kya hai | kitna paisa | kitne paise | kitne ka | kitna dena | kitna hai | kitne rupaye | kab aayega | kab ayega |
            kab aaoge | kab milega | kahan hai mera""",
        "hi": """कौन हो | कौन है | कौन हैं | आप कौन | तुम कौन | कौन सी कंपनी | कौन सा ऑर्डर | कौनसा ऑर्डर | कौन सा पार्सल | किस चीज का |
            क्या ऑर्डर | इसमें क्या | कितना पैसा | कितने पैसे | कितने का | कितना देना | कितने रुपये | कितना है | कब आएगा | कब आयेगा |
            कब मिलेगा | कब आओगे""",
        "ta": """யார் நீங்க* | நீங்க யார* | நீங்கள் யார* | யார் இது | யார் பேசு* | எந்த கம்பெனி* | எந்த ஆர்டர்* | என்ன ஆர்டர்* |
            எந்த பார்சல்* | என்ன பார்சல்* | என்ன பொருள்* | எவ்வளவு* | எவ்ளோ* | எப்போ வரும் | எப்போது வரும் | எப்ப வரும்""",
        "tanglish": """yaar neenga | yaaru neenga | neenga yaar* | yaar idhu | entha order | endha order | enna order | enna parcel |
            enna porul | evlo | evalo | evvalavu | eppo varum | eppa varum""",
    },
    "same_address": {
        "en": """same address | address is same | address is the same | address is correct | address is right | address is fine |
            old address | previous address""",
        "hinglish": """address sahi hai | address same hai | address wahi hai | wahi address | address theek hai | purana address |
            pata sahi hai | pata wahi hai | wahi pata""",
        "hi": "पता सही है | पता वही है | वही पता | पता ठीक है | एड्रेस सही है | एड्रेस वही है | वही एड्रेस | पुराना पता",
        "ta": "அதே முகவரி* | முகவரி சரி | முகவரி சரிதான் | முகவரி மாறவில்லை | அட்ரஸ் சரி* | அதே அட்ரஸ்*",
        "tanglish": "address correct dhan | address sari* | adhe address | athe address",
    },
    "soon": {
        "en": "as soon as possible | asap | earliest | immediately | right away | urgent* | soon",
        "hinglish": "jaldi | turant | fatafat",
        "hi": "जल्दी | तुरंत | फटाफट | शीघ्र",
        "ta": "சீக்கிரம்* | உடனே | உடனடியாக | விரைவில் | விரைவாக",
        "tanglish": "seekiram* | sikram | udane",
    },
    # These hold "no", "not" or "right" but are not an answer to our question.
    "neutral": {
        "en": """right now | no problem* | no issue* | no worries | not sure | no cash | not have cash | didnt have cash |
            dont have cash | or cancel | else cancel | otherwise cancel | otherwise return | not at home | not home | not available |
            was not | wasnt | were not | not there | no one | nobody | no call* | didnt get | didnt receive""",
        "hinglish": """koi baat nahi | koi problem nahi | koi dikkat nahi | nahi to cancel | nahi toh cancel | warna cancel | nahi to |
            nahi toh | cash nahi | paisa nahi | paise nahi | ghar pe nahi | ghar par nahi | ghar me nahi | pata nahi | nahi tha |
            nahi thi | nahi the | nahi mila | nahi aaya | nahi utha*""",
        "hi": """कोई बात नहीं | कोई समस्या नहीं | कोई दिक्कत नहीं | नहीं तो कैंसल | नहीं तो | नकद नहीं | कैश नहीं | पैसे नहीं | पैसा नहीं |
            घर पर नहीं | घर में नहीं | पता नहीं | नहीं था | नहीं थी | नहीं थे | नहीं मिला | नहीं आया | नहीं उठा*""",
        "ta": """பணம் இல்லை | பணம் இல்ல | காசு இல்லை | காசு இல்ல | கேஷ் இல்லை | கேஷ் இல்ல | வீட்டில் இல்லை | வீட்டுல இல்ல |
            பிரச்சனை இல்லை | பிரச்சினை இல்லை""",
        "tanglish": "cash illa | kaasu illa | panam illa | veetla illa | problem illa",
    },
}

# Only when this is the whole message.
WHOLE = {
    "stop": """stop | stop it | stop now | just stop | band karo | bas karo | रोको | बंद करो | बंद कीजिए | स्टॉप | நிறுத்து | நிறுத்துங்கள் |
        நிறுத்துங்க | ஸ்டாப் | niruthu | niruthunga""",
    "person": "help | call me | call | agent | phone me | मदद | உதவி",
    "no": "na | ना",
}
POLITE = "please | pls | plz | kindly | sir | madam | bhai | bhaiya | anna | प्लीज | कृपया | தயவுசெய்து"

# Everyday words that show which language a message is in.
COMMON = {
    "en": """i im my you your it its this that the is are am was be please want need can could will would to at for and of he she
        they him her them we have has had get got with on from there what when where how why not dont""",
    "hinglish": """hai hain ho hu hoon tha thi ka ki ke ko se mein mujhe mera meri mere aap aapka tum hum kal aaj parso nahi nhi mat
        kar karo karna dena bhej bhejo bhejna aana jao jana wala bhi aur lekin kya kab kaun kahan kyun kaise yeh ye woh ek abhi
        baad pehle subah shaam dopahar raat ghar chahiye theek thik haan accha bhai bhaiya ji sahi galat paisa paise liya lena
        diya gaya raha rahe rahi sakta sakte toh yaar""",
    "tanglish": """naan neenga unga enna eppo eppadi illa illai venum vendum vendam venam panna pannu pannunga pannala anupunga
        vaanga kudunga kodunga iruku iruken irundhen mattum nalla romba konjam seri aama naalai naalaiku inniku indru kaalai
        kaalaila maalai saayangalam madhiyam idhu adhu inga anga veetla porul kaasu panam anna akka""",
}
QUESTION = """can you | could you | would you | will you | do you | is there | who | what | which | how | why | where | kaun | kon | kya | kaisa | kaise | kyun | kahan | कौन | क्या | कैसा | कैसे | क्यों | कहां |
    யார்* | யாரு | என்ன* | எப்படி* | ஏன் | எங்கே | yaar* | enna | eppadi | enga"""
DELIVERY = """deliver* | come | coming | send* | bring | order | parcel | package | courier | drop | bhej* | aa jao | aana | aao |
    aa jana | aa sakte | la do | dena | भेज* | आ जाओ | आना | आइए | आ जाइए | डिलीवरी | ऑर्डर | पार्सल | வாங்க | வாருங்கள் | வரும் | அனுப்ப* |
    அனுப்பு* | டெலிவரி* | ஆர்டர்* | பார்சல்* | கொண்டு | vaanga | varum | anup* | kondu"""

SAID_PHRASES = {name: phrases(" | ".join(by_language.values())) for name, by_language in SAID.items()}
WHOLE_PHRASES = {name: phrases(text) for name, text in WHOLE.items()}
POLITE_WORDS = phrases(POLITE)
QUESTION_WORDS, DELIVERY_WORDS = phrases(QUESTION), phrases(DELIVERY)
COMMON_WORDS = {language: [p[0] for p in phrases(text.replace(" ", " | "))] for language, text in COMMON.items()}
