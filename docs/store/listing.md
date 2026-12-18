# Microsoft Store listing

Draft text for the Store listing of Sahh (Store ID `9NZ1MNM1587S`), in English and Arabic, to be
pasted into Partner Center under Store listings. Each field notes the Partner Center limit it
was written to. The listing describes release 0.1.0; the Arabic text is written for Arabic
readers, not translated word for word.

## English (en-us)

**Product name:** Sahh

### Short description

Fix broken Arabic text in any Windows app: text copied from PDFs that comes out reversed and in
separate letters, and text typed with the wrong keyboard layout. Sahh works offline from the
system tray and asks before it changes anything.

### Description

Arabic text often breaks on the way between programs. Copy a paragraph from a PDF and it pastes
reversed, with every letter in its isolated form. Type a sentence with the English layout still
on and you get "hgsghl ugd;l" instead of "السلام عليكم". Games and older programs show Arabic as
separate, left-to-right letters.

Sahh fixes all three from the system tray, in any application.

Clipboard repair notices broken Arabic as soon as you copy it. In Ask first mode, the default, a
small prompt offers Fix or Ignore and the clipboard stays as it is until you choose. Auto-fix
repairs at once and offers Undo. Ctrl+Alt+ذ repairs the clipboard on demand.

The wrong-layout fix converts the selected text through the keys you pressed: select it, press
Ctrl+ذ, and the text is replaced in place and the keyboard layout switches to the one you meant.

The input box shapes Arabic for programs that cannot: press Ctrl+Shift+ذ, type, and Sahh pastes
connected, correctly ordered letters into the program you were using.

Sahh repairs text only when the evidence is strong, so clean text is left alone. Recent fixes
keeps the last fixes in memory, with the original and the fixed text, until Sahh quits. Whatever
else was on the clipboard, such as an image or copied files, is put back after a conversion.

Sahh is private by design. It contains no network code, collects no data and keeps no copy of
your text: the log records which fixer ran, never what you copied. Settings stay on your device.

Sahh is open source under the MIT license.

### Features

Write one bullet per field; each stays under 200 characters.

1. Repairs Arabic copied from PDFs and design programs: reversed lines and isolated letter forms
   become normal, searchable text.
2. Ask first shows Fix or Ignore before the clipboard changes; Auto-fix repairs at once and
   offers Undo.
3. Converts text typed with the wrong keyboard layout with Ctrl+ذ and switches to the layout you
   meant.
4. Input box shapes Arabic for games and older programs that show it as separate letters.
5. Keeps images, files and rich text on the clipboard intact around every conversion.
6. Recent fixes lists the latest fixes, so you can copy the original or the fixed text again.
7. Works offline with no network code, no account and no data collection.
8. Hotkeys, repair thresholds and Start with Windows are all set in one settings window.

### Search terms

Up to seven terms, 21 words in all.

1. Arabic text fix
2. Arabic PDF copy
3. keyboard layout fix
4. reversed Arabic
5. Arabic shaping
6. إصلاح النص العربي
7. لوحة المفاتيح

### What's new in this version

First release of Sahh for the Microsoft Store: clipboard repair with Ask first, Auto-fix and Undo,
the wrong-layout fix with layout switching, the input box for programs without Arabic shaping,
Recent fixes, and a settings window. Sahh runs fully offline.

### Screenshots

Desktop screenshots, PNG, at least 1366 × 768 (3840 × 2160 or 2560 × 1440 preferred), up to ten,
in this order. Use the light Windows theme for 1 to 5 and the dark theme for 6 to 8, with
English text and captions.

1. **Ask first prompt.** A PDF open in a viewer, broken Arabic pasted into Notepad, and the Sahh
   prompt beside the tray with Fix and Ignore. Caption: "Broken Arabic from a PDF? Sahh offers
   to fix it."
2. **Before and after.** The same paragraph in Notepad before and after Fix, side by side.
   Caption: "Reversed, disconnected letters become normal Arabic."
3. **Wrong layout.** A chat or document with "hgsghl ugd;l" selected, then the result
   "السلام عليكم" after Ctrl+ذ, with the language indicator showing Arabic. Caption: "Typed in
   the wrong layout? Select it and press Ctrl+ذ."
4. **Input box.** The input box open over a game or an older program, with Arabic typed in it,
   and the shaped text pasted behind it. Caption: "Arabic for programs that cannot shape it."
5. **Auto-fix and Undo.** The Auto-fix notification with Undo. Caption: "Auto-fix repairs at
   once. Undo is one click away."
6. **Tray menu.** The menu open from the notification area, showing the hotkey, Fix clipboard and
   Recent fixes. Caption: "Everything from the system tray."
7. **Recent fixes.** The Recent fixes submenu with a few entries. Caption: "Your last fixes, kept
   in memory only."
8. **Settings.** The settings window with the clipboard repair section. Caption: "Choose the
   mode, the thresholds and the hotkeys."

Use made-up sample text only, such as the sentences in `tests/fixtures/documents`, never real
personal documents.

## العربية (ar)

**اسم المنتج:** Sahh - صح

### Short description

صح يصلح النص العربي المكسور في أي برنامج على ويندوز: النص المنسوخ من ملفات PDF حين يظهر
مقلوبًا وحروفه منفصلة، والنص المكتوب ولغة لوحة المفاتيح خطأ. يعمل من شريط المهام دون اتصال
بالإنترنت، ويستأذنك قبل أي تغيير.

### Description

كثيرًا ما يتلف النص العربي في الطريق بين البرامج. تنسخ فقرة من ملف PDF فتلصقها مقلوبة وكل حرف
فيها منفصل عن جاره. تكتب جملة ولوحة المفاتيح ما زالت على الإنجليزية فتظهر «hgsghl ugd;l» بدل
«السلام عليكم». وبعض الألعاب والبرامج القديمة تعرض العربية حروفًا متفرقة من اليسار إلى اليمين.

صح يعالج هذا كله من شريط المهام، وفي أي برنامج.

إصلاح الحافظة يلاحظ النص العربي المكسور بمجرد نسخه. في وضع «اسألني أولًا»، وهو الوضع
الافتراضي، تظهر نافذة صغيرة فيها «إصلاح» و«تجاهل»، ولا تتغير الحافظة حتى تختار. أما وضع
«الإصلاح التلقائي» فيصلح النص فورًا ويتيح لك التراجع. ويمكنك إصلاح الحافظة متى شئت بالاختصار
Ctrl+Alt+ذ.

إصلاح لغة لوحة المفاتيح يحوّل النص المحدد حسب المفاتيح التي ضغطتها فعلًا: حدّد النص واضغط
Ctrl+ذ، فيُستبدل في مكانه وتتحول لوحة المفاتيح إلى اللغة التي كنت تقصدها.

مربع الكتابة يجهّز العربية للبرامج التي لا تدعمها: اضغط Ctrl+Shift+ذ واكتب، ويلصق صح النص
بحروف متصلة وترتيب صحيح في البرنامج الذي كنت تعمل فيه.

لا يغيّر صح النص إلا حين يكون واثقًا من أنه مكسور، فالنص السليم يبقى كما هو. وقائمة «آخر
الإصلاحات» تحفظ آخر ما أصلحته، بالنص الأصلي والنص بعد الإصلاح، في الذاكرة فقط حتى تغلق
البرنامج. وأي شيء آخر كان في الحافظة، كصورة أو ملفات منسوخة، يعود كما كان بعد التحويل.

الخصوصية أساس في تصميم صح: لا يحتوي على أي شيفرة اتصال بالشبكة، ولا يجمع أي بيانات، ولا يحتفظ
بنسخة من نصوصك؛ فالسجل يذكر أي أداة إصلاح عملت، ولا يذكر أبدًا ما نسخته. وتبقى الإعدادات على
جهازك.

صح مفتوح المصدر بترخيص MIT.

### Features

1. يصلح العربية المنسوخة من ملفات PDF وبرامج التصميم: السطور المقلوبة والحروف المنفصلة تعود
   نصًا عاديًا يمكن البحث فيه.
2. «اسألني أولًا» يعرض «إصلاح» أو «تجاهل» قبل أن تتغير الحافظة، و«الإصلاح التلقائي» يصلح فورًا
   مع إمكانية التراجع.
3. يحوّل النص المكتوب بلغة لوحة المفاتيح الخطأ بالاختصار Ctrl+ذ ويبدّل اللغة إلى ما كنت تقصده.
4. مربع كتابة يجهّز العربية متصلة الحروف للألعاب والبرامج القديمة.
5. يحافظ على الصور والملفات والنص المنسّق في الحافظة مع كل تحويل.
6. «آخر الإصلاحات» تعرض أحدث ما أصلحته لتنسخ النص الأصلي أو المُصلَح مرة أخرى.
7. يعمل دون إنترنت، بلا شيفرة اتصال، وبلا حساب، وبلا جمع بيانات.
8. الاختصارات ودرجة الثقة المطلوبة للإصلاح والتشغيل مع ويندوز كلها في نافذة إعدادات واحدة.

### Search terms

1. إصلاح النص العربي
2. عربي مقلوب
3. نسخ من PDF
4. لوحة المفاتيح
5. تحويل اللغة
6. Arabic text fix
7. keyboard layout fix

### What's new in this version

أول إصدار من صح على Microsoft Store: إصلاح الحافظة مع «اسألني أولًا» و«الإصلاح التلقائي»
والتراجع، وإصلاح لغة لوحة المفاتيح مع تبديل اللغة تلقائيًا، ومربع الكتابة للبرامج التي لا
تدعم العربية، و«آخر الإصلاحات»، ونافذة للإعدادات. ويعمل صح دون أي اتصال بالإنترنت.

### Screenshots

اللقطات نفسها المذكورة في القسم الإنجليزي وبالترتيب نفسه، لكن مع ويندوز بالعربية ونصوص
توضيحية عربية:

1. «نص عربي مكسور من ملف PDF؟ صح يعرض عليك إصلاحه.»
2. «حروف مقلوبة ومنفصلة تعود عربية سليمة.»
3. «كتبت واللغة خطأ؟ حدّد النص واضغط Ctrl+ذ.»
4. «العربية للبرامج التي لا تدعمها.»
5. «الإصلاح التلقائي فوري، والتراجع بنقرة واحدة.»
6. «كل شيء من شريط المهام.»
7. «آخر إصلاحاتك، محفوظة في الذاكرة فقط.»
8. «اختر الوضع ودرجة الثقة والاختصارات.»
