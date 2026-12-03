/* ————— الجسر إلى الخادم، لا أكثر —————
 *
 * لا منطق واجهة هنا: كل لوحةٍ تُبنى في بايثون وتصل جاهزة، وهذا الملف يُبدّلها
 * ويُرسل ما ضغطه الأب. والسبب أن منطق العرض إن انقسم بين لسانين افترق النصفان
 * — كما تفترق كلُّ قائمةٍ كُتبت مرّتين في هذا المشروع.
 *
 * مصدره هنا TypeScript (`static-src/app.ts`)، ويُترجَم إلى `static/app.js` —
 * انظر `static-src/README.md`. الأنواع فقط تحرس الحدود (استجابات الخادم،
 * عناصر DOM)؛ لا منطق جديد ولا تجريد أضافه النقل.
 */

interface HeaderData {
  vocab?: string;
  facts?: string;
  unit?: string;
  mood_heat?: number;
  mood_face?: string;
  mood_name?: string;
  deep_running?: boolean;
}

interface ApplyData {
  panel?: string;
  header?: HeaderData;
  goto?: string;
  toast?: string;
  bad?: boolean;
  wonder?: string;
  /** ملفٌّ ممسوح ينظر إليه الآن: كم صفحةً يفكّها المتصفّح ويردّها، ورمزُ هذا الملفّ بعينه يُردّ مع كلّ صفحة. */
  scan?: { pages: number; token: string } | null;
  progress?: string;
  /** صفحةٌ أُرسلت من ملفٍّ حلّ محلَّه ملفٌّ أحدث: لم تُقرأ، وحلقتُها تقف بصمت. */
  stale?: boolean;
}

const panel = (): HTMLElement => document.getElementById('panel') as HTMLElement;

/** يُبدّل اللوحة ويُحدّث الترويسة بما عاد من الخادم. */
function apply(data: ApplyData): void {
  if (data.panel) panel().innerHTML = data.panel;
  if (data.header) header(data.header);
  if (data.goto) select(data.goto);
  if (data.toast) toast(data.toast, data.bad);
  bind();
}

/** ————— الترويسة تتغيّر حقلاً حقلاً —————
 *
 * أرقامُه في شاراتها، وشعورُه في المصباح: الهالة تتّسع بشدّته، والوجه شارةٌ
 * على حافّتها. فالأب يرى أن ابنه انفعل قبل أن يفتح تبويب «نموّه».
 */
function header(data: HeaderData): void {
  /* شاراتُ الكلمات والحقائق والوحدة أُزيلت من الترويسة (2026-09-20): أرقامُه في تبويب «نموّه»، وخادمُنا ما زال
     يُرسل `vocab/facts/unit` مع كلّ ردّ فلا يلزم تعديلُه لمن أراد إعادتَها. */
  const lamp = document.getElementById('lamp');
  const mood = document.getElementById('lamp-mood');
  const heat = data.mood_heat || 0;
  if (lamp) lamp.style.setProperty('--heat', String(heat));
  if (mood) {
    mood.textContent = data.mood_face || '';
    mood.style.setProperty('--heat', String(heat));
    mood.title = data.mood_name || '';
    mood.setAttribute('aria-label', data.mood_name || '');
  }
  /* نقطة «جوعه» النابضة: تُرى من أيّ تبويب ما دام يذهب بعيداً في الخلفية —
     لا يقين عندها غير `deep_running` القادم مع كل ردّ، فلا حالة ثانية تُخزَّن
     في جافاسكربت نفسه. */
  const liveDot = document.getElementById('hunger-live');
  if (liveDot) liveDot.hidden = !data.deep_running;
}

/** التبويب المختار: رابطٌ حقيقي، فيعمل بالرجوع للخلف وبلا جافاسكربت. */
function select(tab: string): void {
  for (const link of document.querySelectorAll<HTMLAnchorElement>('.tab')) {
    link.setAttribute('aria-selected', link.getAttribute('href')!.endsWith(tab) ? 'true' : 'false');
  }
  history.replaceState(null, '', `/?tab=${tab}`);
}

let toastTimer: ReturnType<typeof setTimeout> | null = null;
function toast(text: string, bad?: boolean): void {
  const old = document.querySelector('.toast');
  if (old) old.remove();
  const box = document.createElement('div');
  box.className = bad ? 'toast bad' : 'toast';
  box.textContent = text;
  document.body.appendChild(box);
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.remove(), 4000);
}

/* ————— الحوار يلتصق بآخره، ويبقى ملتصقاً وهو يتقلّص —————
 *
 * العلّةُ التي رآها الأب: يُرسل فلا ينزل الحوار إلى آخره، ويبقى أعلى فتُحجَب رسالتُه. وهي **ليست** أنّ التمرير لم
 * يُطلَب — كان يُطلَب مرّةً واحدة بعد الإطار (انظر `bind`). بل أنّ ارتفاع الحوار **يتغيّر بعد ذلك**:
 *
 *   ١) الضغطُ على «قل» ثم تبديلُ `innerHTML` يُتلف حقلَ الكتابة المركَّز، فيُغلق الكيبورد ويطول الحوار؛
 *   ٢) ثم `draft.focus()` يُعيد فتحَه فيقصر الحوارُ ثانيةً (`visualViewport` يتقلّص — انظر `fit` أدناه)؛
 *
 * فيبقى `scrollTop` حيث كان وقد نقص المرئيُّ، فتقع آخرُ الرسائل تحت الحافّة. ومرّةٌ واحدة لا تكفي لأن الحجم
 * يستقرّ **بعدها** بأجزاء الثانية. فيُفتَح للتمرير «نافذةُ التصاق»: كلُّ تغيّرٍ في الحجم داخلها يُعيد النزول. ولا
 * تُفتَح إلا حين يُرسل الأب أو يضغط الحقل أو تُبدَّل اللوحة — فمن صعد يقرأ ما سبق لا يُسحَب من يده. */
let stuckUntil = 0;
function toEnd(): void {
  const stream = document.getElementById('stream');
  if (stream) stream.scrollTop = stream.scrollHeight;
}
function stickToEnd(ms = 1600): void {
  stuckUntil = Date.now() + ms;
  toEnd();
  requestAnimationFrame(toEnd);
}
function followEnd(): void {
  if (Date.now() < stuckUntil) toEnd();
}

/** «يفكّر…»: فقاعةٌ مؤقّتة تحلّ محلّ الصمت بين السؤال والجواب. */
function thinking(): void {
  const stream = document.getElementById('stream');
  if (!stream) return;
  const turn = document.createElement('div');
  turn.className = 'turn child';
  turn.innerHTML = '<div class="bubble thinking"><i></i><i></i><i></i></div>';
  stream.appendChild(turn);
  turn.scrollIntoView({ block: 'end' });
  stickToEnd();
}

/** فقاعةٌ تقول ما يفعله الآن — بدل صمتٍ بين طلبٍ طويل وجوابه. وتُرجِع الفقاعة ليُبدَّل نصُّها. */
function working(text: string): HTMLElement | null {
  const stream = document.getElementById('stream');
  if (!stream) return null;
  const turn = document.createElement('div');
  turn.className = 'turn child';
  const bubble = document.createElement('div');
  bubble.className = 'bubble thinking wide';
  bubble.textContent = text;
  turn.appendChild(bubble);
  stream.appendChild(turn);
  turn.scrollIntoView({ block: 'end' });
  return bubble;
}

/** «يدوّر…»: يسأل الشبكة عن كلمةٍ وقف عندها. */
function searching(word: string): void {
  working(`يدوّر على «${word}»…`);
}

/* العطبُ يُقال كما هو: «لم يستجب الخادم» لا تدلّ على شيء، ولا تُصلَح بها علّة.
   فيُعرَض رمزُ الحال وأوّلُ سطرٍ من جواب الخادم — وهو موضعُ الرسالة العربية. */
async function post<T = ApplyData>(url: string, body: BodyInit): Promise<T | null> {
  let response: Response;
  try {
    response = await fetch(url, { method: 'POST', body });
  } catch (error) {
    toast('ما وصل الطلب: ' + (error && (error as Error).message ? (error as Error).message : String(error)), true);
    return null;
  }
  if (!response.ok) {
    let detail = '';
    try {
      detail = (await response.text()).slice(0, 160).trim();
    } catch (error) {
      detail = '';
    }
    toast('الحال ' + response.status + (detail ? ' — ' + detail : ''), true);
    return null;
  }
  try {
    return (await response.json()) as T;
  } catch (error) {
    toast('جوابٌ غير مفهوم من الدماغ', true);
    return null;
  }
}

function form(pairs: Record<string, string | number>): FormData {
  const data = new FormData();
  for (const [key, value] of Object.entries(pairs)) data.append(key, String(value));
  return data;
}

/* ضِعفُ الشبكية: تُصغَّر إليه هنا، ثم تتوسّط الشبكيةُ ما بقي — كما تفعل الخلايا
   العقدية حقاً. ولو أُرسل بمقاسها تماماً لنسخت بكسلاً بكسل ولم تتوسّط شيئاً. */
const RETINA_PIXELS = 64;

/** يصغّر صورةً إلى مقاس الشبكية ويُخرج بكسلاتها RGBA مُرمَّزةً base64. */
function retina(image: HTMLImageElement): string | null {
  const canvas = document.createElement('canvas');
  canvas.width = RETINA_PIXELS;
  canvas.height = RETINA_PIXELS;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;
  ctx.drawImage(image, 0, 0, RETINA_PIXELS, RETINA_PIXELS);
  let pixels: Uint8ClampedArray;
  try {
    /* يرمي إن كانت الصورة من أصلٍ آخر. ولا تكون: خادمُنا يُسلّمها في
       `/api/see/picture` بعد أن يجلبها هو — ولهذا وُجد ذلك المسار. */
    pixels = ctx.getImageData(0, 0, RETINA_PIXELS, RETINA_PIXELS).data;
  } catch (error) {
    toast('ما قدرت أقرأ بكسلات الصورة', true);
    return null;
  }
  /* قِطَعٌ لا دفعةً واحدة: `apply` على مصفوفةٍ كبيرة يتجاوز حدّ المعاملات —
     كما في `bridge.js` سواء. */
  let binary = '';
  const CHUNK = 0x8000;
  for (let i = 0; i < pixels.length; i += CHUNK) {
    binary += String.fromCharCode.apply(null, Array.from(pixels.subarray(i, i + CHUNK)));
  }
  return btoa(binary);
}

/* ————— ربط ما في اللوحة الحاضرة ————— */

function bind(): void {
  const draft = document.getElementById('draft') as HTMLTextAreaElement | HTMLInputElement | null;
  const say = document.getElementById('say') as HTMLButtonElement | null;
  if (draft && say) {
    const send = async (): Promise<void> => {
      const text = draft.value.trim();
      if (!text || say.disabled) return;
      draft.value = '';
      say.disabled = true;
      thinking();
      const data = await post('/api/say', form({ text }));
      say.disabled = false;
      if (data) apply(data);
      const again = document.getElementById('draft');
      if (again) again.focus();
      // والتركيزُ يُعيد فتح الكيبورد فيقصر الحوار: تُجدَّد نافذةُ الالتصاق بعده لا قبله
      stickToEnd();
      /* وقف عند كلمةٍ لا يعرفها؟ يذهب يسأل عنها بعد أن يقرأ الأب جوابه — طلبٌ
         ثانٍ لا واحد، فلا تُحبَس فقاعتُه اثنتي عشرة ثانيةً على شبكةٍ بطيئة. */
      if (data && data.wonder) {
        searching(data.wonder);
        const found = await post('/api/say/lookup', form({ word: data.wonder }));
        if (found) apply(found);
      }
    };
    say.onclick = send;
    // الضغطُ على «قل» لا يسرق التركيزَ من الحقل: على الجوال يُغلق فقدُه الكيبورد فيتحرّك الزرّ تحت الإصبع قبل أن
    // يكتمل النقر فلا يصله (شكوى الأب 2026-09-20: «زر الإرسال لا يعمل من أول مرة» — والثانيةُ تنجح لأنّ التركيز زال).
    // و`mousedown` هو الذي يُنقل به التركيز، وهو يُطلَق على اللمس أيضاً بعد رفع الإصبع وقبل `click`، فمنعُه لا يمنع النقر.
    say.onmousedown = (event: MouseEvent) => { event.preventDefault(); };
    draft.onkeydown = (event: KeyboardEvent) => { if (event.key === 'Enter') send(); };
    // النزول إلى آخر الحوار: أب يبحث عن كلام ابنه بالتمرير أب مُتعَب
    //
    // ————— لماذا بعد الإطار لا فوراً —————
    //
    // كانت `stream.scrollTop = stream.scrollHeight` هنا مباشرةً، فسقطت على
    // الجوال (WebView أندرويد) تحديداً: بعد تبديل `innerHTML` بلوحةٍ جديدة،
    // `scrollHeight` يُقرأ أحياناً قبل أن يُتمّ WebView قياس اللوحة الجديدة
    // فعلياً (خطٌّ عائم يتأخّر إطاراً واحداً)، فيتوقّف التمرير عند ارتفاعٍ أقصر
    // مما ينبغي — والحاسوب لا يُظهر هذا لأن محرّكه يُعيد القياس فوراً غالباً.
    // فيُؤجَّل القياس والتمرير معاً إلى الإطار التالي، بعد أن يستقرّ التخطيط.
    //
    // وهذا وحده لم يكفِ: الحجمُ يتغيّر بعده (الكيبورد يُغلق ثم يُفتح) فيُبقي `scrollTop` القديم — انظر
    // `stickToEnd` أعلاه؛ ولا نُقِل التمريرُ الأوّل من هنا بل صار من نافذةٍ تتبع الحجمَ حتى يستقرّ.
    stickToEnd();
    // وضغطُ الحقل يفتح الكيبورد فيحجب آخرَ الرسائل: كلُّ تطبيقِ محادثةٍ يُنزِل الحوارَ حينئذٍ
    draft.onfocus = () => stickToEnd(1200);
  }

  /* ————— عينُه: المتصفّح شبكيتُه، لا مكتبةَ في بايثون —————
   *
   * فكُّ JPEG في بايثون يحتاج امتداداً أصلياً لا عجلةَ له لأندرويد، وقد سقط
   * بناءُ التطبيق من قبلُ على مثله. والمتصفّح يفكّها بلا مكتبة، ويصغّرها على
   * `canvas` بمقاس شبكيته، فيمضي إلى بايثون **أرقامٌ لا صورة**.
   *
   * وبلا ضغطة: الأب طلب أن يتعلّم تلقائياً. وحدُّه أن الخادم يضع `data-done`
   * بعد أن ينظر، وإلا لعاد ينظر مع كل إعادة رسمٍ للوحة بلا نهاية. */
  const eye = document.getElementById('eye') as HTMLImageElement | null;
  if (eye && !eye.dataset.done) {
    const look = async (): Promise<void> => {
      if (eye.dataset.done) return;
      eye.dataset.done = '1';
      const pixels = retina(eye);
      if (!pixels) return;
      const data = await post('/api/see', form({
        name: eye.dataset.see ?? '',
        width: RETINA_PIXELS,
        height: RETINA_PIXELS,
        pixels,
      }));
      if (data) apply(data);
    };
    if (eye.complete && eye.naturalWidth > 0) look();
    else eye.onload = look;
  }

  /* جملةٌ جاهزة تُضغَط فتنزل في الشريط — ولا تُرسَل: يراها الأب قبل أن تمضي،
     فيبدّل فيها إن شاء. وهي تُري الشريطَ لمن لم يعرف بعدُ أين يكتب. */
  for (const chip of document.querySelectorAll<HTMLElement>('[data-say]')) {
    chip.onclick = () => {
      const field = document.getElementById('draft') as HTMLInputElement | HTMLTextAreaElement | null;
      if (!field) return;
      field.value = chip.dataset.say ?? '';
      field.focus();
    };
  }

  /* ————— زرّا الحكم تحت الجواب المعلَّق (عادا 2026-10-16، المرحلة ١، بقرار الأب) —————
     «أحسنت» يحكم فوراً؛ و«خطأ» يفتح حقلَ الصواب، و«علّمه» (أو Enter) يرسل التصحيحَ — والحقلُ الفارغ تخطئةٌ بلا درس.
     ويستدعيان `/api/judge` الموجود؛ والحكمُ من الكلام باقٍ كما هو. */
  for (const button of document.querySelectorAll<HTMLButtonElement>('[data-judge]')) {
    button.onclick = async () => {
      const mode = button.dataset.judge;
      const turn = button.closest('.turn') as HTMLElement;
      if (mode === 'open') {
        const fix = turn.querySelector('.fix') as HTMLElement | null;
        if (fix) {
          fix.hidden = !fix.hidden;
          if (!fix.hidden) (fix.querySelector('input') as HTMLInputElement | null)?.focus();
        }
        return;
      }
      button.disabled = true;
      const field = turn.querySelector('[data-correction]') as HTMLInputElement | null;
      const data = await post('/api/judge', form({
        verdict: mode === 'praise' ? 'praise' : 'correct',
        correction: field ? field.value.trim() : '',
      }));
      if (data) apply(data);
      else button.disabled = false;
      stickToEnd();
    };
  }
  for (const field of document.querySelectorAll<HTMLInputElement>('[data-correction]')) {
    field.onkeydown = (event: KeyboardEvent) => {
      if (event.key !== 'Enter') return;
      const turn = field.closest('.turn') as HTMLElement;
      (turn.querySelector('[data-judge="correct"]') as HTMLElement).click();
    };
  }

  /* ما وجده بنفسه: يُحفَظ بإذنك أو يذهب. والزرّان في لوحة الحوار لا في القراءة،
     لأن الذي فتح الكتاب هنا هو لا أنت. */
  const learn = document.getElementById('learn') as HTMLButtonElement | null;
  const skip = document.getElementById('skip') as HTMLButtonElement | null;
  if (learn && skip) {
    const decide = async (keep: string): Promise<void> => {
      learn.disabled = true;
      skip.disabled = true;
      const data = await post('/api/say/learn', form({ keep }));
      if (data) apply(data);
    };
    learn.onclick = () => decide('1');
    skip.onclick = () => decide('0');
  }

  /* بابُه على الشبكة: مفتاحٌ واحد، وحالُه مكتوبٌ على الزرّ نفسه. */
  const curiousBtn = document.getElementById('curious') as HTMLButtonElement | null;
  if (curiousBtn) {
    curiousBtn.onclick = async () => {
      curiousBtn.disabled = true;
      const data = await post('/api/curious', form({}));
      if (data) apply(data);
    };
  }

  wire('restore-open', 'restore', '/api/restore');
  wire('pdf-open', 'pdf', '/api/say/pdf', 'يقرأ الملف…');
  bindRestoreAuto();

  const search = document.getElementById('search') as HTMLButtonElement | null;
  const query = document.getElementById('query') as HTMLInputElement | null;
  if (search && query) {
    const run = async (): Promise<void> => {
      const value = query.value.trim();
      if (!value) return;
      search.disabled = true;
      search.textContent = 'يجلب…';
      const data = await post('/api/read/search', form({ query: value }));
      if (data) apply(data);
    };
    search.onclick = run;
    query.onkeydown = (event: KeyboardEvent) => { if (event.key === 'Enter') run(); };
  }

  const study = document.getElementById('study') as HTMLButtonElement | null;
  const paste = document.getElementById('paste') as HTMLTextAreaElement | null;
  if (study && paste) {
    study.onclick = async () => {
      const text = paste.value.trim();
      if (!text) return;
      study.disabled = true;
      study.textContent = 'يقرأ…';
      const data = await post('/api/read/text', form({ text }));
      if (data) apply(data);
    };
  }

  for (const item of document.querySelectorAll<HTMLElement>('#facts li')) {
    const button = item.querySelector('[data-toggle]') as HTMLElement | null;
    if (!button) continue;
    button.onclick = async () => {
      const data = await post('/api/read/toggle', form({ index: item.dataset.index ?? '' }));
      if (data) apply(data);
    };
  }

  const absorb = document.getElementById('absorb') as HTMLButtonElement | null;
  if (absorb) {
    absorb.onclick = async () => {
      absorb.disabled = true;
      const data = await post('/api/read/absorb', form({}));
      if (data) apply(data);
    };
  }

  /* مكتبته: فتحُ ما قُرئ — ولا شبكةَ تُنتظَر — أو نسيانُه. */
  for (const item of document.querySelectorAll<HTMLElement>('#library li')) {
    const topic = item.dataset.topic ?? '';
    const open = item.querySelector('[data-open]') as HTMLElement | null;
    const forget = item.querySelector('[data-forget]') as HTMLElement | null;
    if (open) {
      open.onclick = async () => {
        const data = await post('/api/read/recall', form({ topic }));
        if (data) apply(data);
      };
    }
    if (forget) {
      forget.onclick = async () => {
        const data = await post('/api/read/forget', form({ topic }));
        if (data) apply(data);
      };
    }
  }

  const reset = document.getElementById('reset') as HTMLButtonElement | null;
  if (reset) {
    reset.onclick = async () => {
      const data = await post('/api/read/reset', form({}));
      if (data) apply(data);
    };
  }

  /* ————— جوعه —————
   * وأطولُ انتظارٍ في التطبيق كلِّه هنا: ثلاثةُ مواضيع، كلُّ واحدٍ منها طلبٌ
   * على الشبكة مهلتُه اثنتا عشرة ثانية. فيُقال للأب ما يجري بدل زرٍّ صامت.
   */
  const permitBtn = document.getElementById('permit') as HTMLButtonElement | null;
  if (permitBtn) {
    permitBtn.onclick = async () => {
      permitBtn.disabled = true;
      const data = await post('/api/hunger/permit', form({ allow: permitBtn.dataset.permit ?? '' }));
      if (data) apply(data);
    };
  }

  /* «اتركه يتعلّم وحده»: زرٌّ واحد يبدأ مهمّةً في الخلفية تستمرّ حتى «كفى» (لا شبع يقطعها منذ 2026-09-21).
   *
   * كان هنا ثلاثةُ أزرارٍ متداخلة (اتركه يبحث الآن، تعلّم، دعه يذهب بعيداً) وضغطةٌ ثانيةٌ تُعدّ الإذن (`arm`) — حُذفت كلُّها
   * بطلب الأب 2026-09-21. **ضغطةُ الزرّ هي الإذن**: نصُّه مكتوبٌ على البطاقة فوق الزرّ («وضغطُك على الزرّ هو إذنُك…»)، فلا يدخل
   * معرفتَه شيءٌ بلا قرارٍ صريحٍ منه. والخادمُ يختار المدوّنة المحلية (`mode: auto`) إن وُجدت وإلا الشبكة، ولا يرفع الإذنَ
   * إلا بعد أن يتحقّق أن المهمّة تستطيع البدء. */
  const roam = document.getElementById('roam-start') as HTMLButtonElement | null;
  if (roam) {
    roam.onclick = async () => {
      const permitted = roam.dataset.permitted === '1';
      roam.disabled = true;
      const data = await post('/api/hunger/deep_start', form(permitted ? { mode: 'auto' } : { mode: 'auto', allow: '1' }));
      if (data) apply(data);
      else roam.disabled = false;
    };
  }
  /* «ازحف على المواقع الآن»: زحفةٌ واحدة يقرأ بعدها ما وجد (`/api/hunger/crawl`). */
  const crawlNow = document.getElementById('crawl-now') as HTMLButtonElement | null;
  if (crawlNow) {
    crawlNow.onclick = async () => {
      crawlNow.disabled = true;
      const data = await post('/api/hunger/crawl', form({}));
      if (data) apply(data);
      else crawlNow.disabled = false;
    };
  }
  const deepStop = document.getElementById('deep-stop') as HTMLButtonElement | null;
  if (deepStop) {
    deepStop.onclick = async () => {
      deepStop.disabled = true;
      const data = await post('/api/hunger/deep_stop', form({}));
      if (data) apply(data);
    };
  }

  /* ما عُرض عليه بعد رعية: ضغطةٌ تحفظه بلا جلبٍ ثانٍ من الشبكة. */
  for (const item of document.querySelectorAll<HTMLElement>('#bites li')) {
    const button = item.querySelector('[data-keep]') as HTMLElement | null;
    if (!button) continue;
    button.onclick = async () => {
      const data = await post('/api/hunger/keep', form({ index: item.dataset.index ?? '' }));
      if (data) apply(data);
    };
  }

  /* فجوةٌ يضغطها الأب: يبحث عنها ويعرضها في «يقرأ» ليُجيز منها بيده. */
  for (const item of document.querySelectorAll<HTMLElement>('#wants li')) {
    const button = item.querySelector('[data-seek]') as HTMLButtonElement | null;
    if (!button) continue;
    button.onclick = async () => {
      button.disabled = true;
      const data = await post('/api/hunger/seek', form({ topic: item.dataset.topic ?? '' }));
      if (data) apply(data);
    };
  }

  const forgetMissed = document.getElementById('forget-missed') as HTMLButtonElement | null;
  if (forgetMissed) {
    forgetMissed.onclick = async () => {
      const data = await post('/api/hunger/forget', form({}));
      if (data) apply(data);
    };
  }

  bindSenses();
  bindVoice();
  bindLife();
  bindGlia();
  bindNerves();
}

/* ————— الدبقيّات: يراجع نفسه، ويُرجع ما حُجر خطأً (`core/glia.py`) —————
 *
 * «راجع نفسك الآن» مراجعةٌ كاملة تحت قفل الخادم (ثوانٍ: نسخةٌ من الدماغ وامتحانٌ عليها)، فيُقال في الزرّ أنه يعمل.
 * و«رجّعها»/«صح، احذفها» على كل بندٍ محجور برقمه في القائمة. واللوحةُ تعود مبنيّةً من بايثون كسائرها. */
function bindGlia(): void {
  const card = document.getElementById('glia-card');
  if (!card) return;
  const run = card.querySelector<HTMLButtonElement>('[data-glia="run"]');
  if (run) {
    run.onclick = async () => {
      run.disabled = true;
      run.textContent = 'يراجع نفسه…';
      const data = await post('/api/glia/run', form({}));
      if (data) apply(data);
      else {
        run.disabled = false;
        run.textContent = '🧹 راجع نفسك الآن';
      }
    };
  }
  for (const item of card.querySelectorAll<HTMLElement>('#quarantine li')) {
    for (const button of item.querySelectorAll<HTMLButtonElement>('[data-glia]')) {
      const which = button.dataset.glia ?? '';
      if (which !== 'restore' && which !== 'forget') continue;
      button.onclick = async () => {
        button.disabled = true;
        const data = await post(`/api/glia/${which}`, form({ index: item.dataset.index ?? '' }));
        if (data) apply(data);
        else button.disabled = false;
      };
    }
  }
}

/* ————— حياتُه على جوّالك (`core/environment.py`، `LifeService.kt`) —————
 *
 * مفتاحان يحفظهما بايثون (`/api/life/policy`) ويعيد اللوحةَ مبنيّة، وزرٌّ ثالث يفتح حوارَ إعفاء البطارية في
 * أندرويد عبر الجسر — فلا يظهر إلا داخل التطبيق، كبطاقة الحواسّ. وسطرا «الخدمة» و«الإعفاء» يعرفهما Kotlin وحده
 * (`ZubairBridge.lifeState`)، فيُقرآن منه عند الرسم ولا يُخمَّنان. */
interface LifeBridge {
  lifeState?: () => string;
  lifeAction?: (name: string) => void;
}

function bindLife(): void {
  const card = document.getElementById('life-card');
  if (!card) return;
  const bridge = (window as unknown as { ZubairBridge?: LifeBridge }).ZubairBridge;
  let state: { service?: boolean; exempt?: boolean } = {};
  if (bridge && typeof bridge.lifeState === 'function') {
    try {
      state = JSON.parse(bridge.lifeState()) as { service?: boolean; exempt?: boolean };
    } catch (error) {
      state = {};
    }
  }
  for (const button of card.querySelectorAll<HTMLButtonElement>('[data-life]')) {
    const which = button.dataset.life ?? '';
    if (which === 'battery') continue;
    button.onclick = async () => {
      button.disabled = true;
      const now = card.dataset[which] === '1';
      const data = await post('/api/life/policy', form({ [which]: now ? '0' : '1' }));
      // «يعيش دائماً» شُغِّلت والتطبيقُ غيرُ مُعفًى: يُفتَح حوارُ الإعفاء وحده بلا ضغطةٍ ثانية — بلاه يقتله أندرويد
      if (data && which === 'always' && !now && !state.exempt && bridge?.lifeAction) bridge.lifeAction('battery');
      if (data) apply(data);
      else button.disabled = false;
    };
  }
  if (!bridge || typeof bridge.lifeState !== 'function') return;
  const service = document.getElementById('life-service');
  if (service) {
    const value = service.querySelector('b');
    if (value) value.textContent = state.service ? 'تعمل' : 'لا تعمل';
  }
  const exempt = document.getElementById('life-exempt');
  if (exempt) {
    exempt.hidden = false;
    const value = exempt.querySelector('b');
    if (value) value.textContent = state.exempt ? 'نعم' : 'لا';
  }
  const battery = card.querySelector<HTMLButtonElement>('[data-life="battery"]');
  if (battery && !state.exempt) {
    battery.hidden = false;
    battery.onclick = () => {
      if (bridge.lifeAction) bridge.lifeAction('battery');
    };
  }
}

/* ————— جهازُه العصبي (`brain/nervous/`) —————
 *
 * زرٌّ لكل تجربة. والحسابُ في الخادم ثوانٍ (ليفُ الألم يحتاج ثانيةً ليصل النخاع)، فتُعطَّل الأزرارُ ويقول الزرُّ ما يجري
 * بدل صمت، ثم ينزل إلى التقرير. ولا منطقَ هنا: التقريرُ ورسومُه مبنيّةٌ في بايثون. */
function bindNerves(): void {
  const buttons = document.querySelectorAll<HTMLButtonElement>('[data-nerve]');
  for (const button of buttons) {
    button.onclick = async () => {
      for (const other of buttons) other.disabled = true;
      button.textContent = 'يحسب… (ثوانٍ)';
      const data = await post('/api/nerves/run', form({ key: button.dataset.nerve ?? '' }));
      if (data) apply(data);
      else for (const other of buttons) other.disabled = false;
      const report = document.getElementById('nerve-report');
      if (report) report.scrollIntoView({ block: 'start', behavior: 'smooth' });
    };
  }
}

/* ————— لسانُه (`core/voice.py`، `LocalSpeaker.kt`) —————
 *
 * أزرارُ بطاقة «لسانه» في «دماغه». والحذفُ ضغطتان كاسترجاع النسخة: تنزيلُه ثانيةً ٢٫٦ غيغابايت. وما دام يُنزَّل أو
 * يستيقظ (`data-voice-poll`) تُسأل حالُه كلَّ خمس ثوانٍ ما بقيت البطاقةُ على الشاشة — ويقف السؤالُ بمغادرتها. */
let voicePoll = 0;

function bindVoice(): void {
  const card = document.getElementById('voice-card');
  window.clearTimeout(voicePoll);
  voicePoll = 0;
  if (!card) return;
  const routes: Record<string, [string, Record<string, string>]> = {
    download: ['/api/voice/download', { cellular: '1' }],
    toggle: ['/api/voice/toggle', {}],
    forget: ['/api/voice/forget', {}],
    remove: ['/api/voice/remove', {}],
  };
  for (const button of card.querySelectorAll<HTMLButtonElement>('[data-voice]')) {
    const route = routes[button.dataset.voice ?? ''];
    if (!route) continue;
    const label = button.innerHTML;
    let armed = 0;
    button.onclick = async () => {
      if (button.dataset.voice === 'remove' && !armed) {
        button.textContent = 'اضغط مرّةً ثانية — تنزيلُه ثانيةً ٢٫٦ غيغابايت';
        armed = window.setTimeout(() => {
          armed = 0;
          button.innerHTML = label;
        }, 4000);
        return;
      }
      window.clearTimeout(armed);
      armed = 0;
      button.disabled = true;
      const data = await post(route[0], form(route[1]));
      if (data) apply(data);
      else button.disabled = false;
    };
  }
  if (card.dataset.voicePoll) {
    voicePoll = window.setTimeout(async () => {
      if (!document.getElementById('voice-card')) return;
      const data = await post('/api/voice/status', form({}));
      if (data && document.getElementById('voice-card')) apply(data);
    }, 5000);
  }
}

/* ————— استرجاعُ نسخةٍ تلقائية —————
 *
 * يستبدل الدماغَ الحاضر كلَّه، فلا يكفي ضغطةٌ عابرة: الأولى تُبدّل نصَّ الزرّ إلى «اضغط مرّةً ثانية للتأكيد»
 * وتنتظر أربع ثوانٍ، والثانيةُ داخل المهلة ترسل. وما بعدها يرجع الزرُّ كما كان. والخادمُ يحفظ الحاضرَ قبل أن
 * يبدّله (`BEFORE_RESTORE_KEY`)، فهذا الاحتراسُ ثانٍ لا وحيد. */
function bindRestoreAuto(): void {
  for (const button of document.querySelectorAll<HTMLButtonElement>('[data-restore-auto]')) {
    const label = button.innerHTML;
    let armed = 0;
    button.onclick = async () => {
      if (!armed) {
        button.innerHTML = '<b>؟</b><span>اضغط مرّةً ثانية للتأكيد — يستبدل دماغه الحاضر</span>';
        armed = window.setTimeout(() => {
          armed = 0;
          button.innerHTML = label;
        }, 4000);
        return;
      }
      window.clearTimeout(armed);
      armed = 0;
      button.disabled = true;
      const data = await post('/api/restore/auto', form({ date: button.dataset.restoreAuto ?? '' }));
      if (data) apply(data);
    };
  }
}

/* ————— حواسّه على الجوال —————
 *
 * الميكروفون ومقياس التسارع لا يبلغهما إلا `Senses.kt` عبر `ZubairBridge` (انظر
 * `android/README.md`)، فالبطاقة مخفيّةٌ في القالب وتُرفَع الإخفاءةُ هنا إن وُجد
 * الجسر. وحالةُ الحاسّتين يمسكها Kotlin لا هذا الملف: يردّها نصَّ JSON عند السؤال،
 * ويدفعها بنفسه عبر `__zubairSenses` حين تتبدّل — والتبدّلُ قد يتأخّر عن الضغطة
 * (حوارُ إذن الميكروفون يقطعها).
 */
interface SensesState {
  ear: boolean;
  body: boolean;
  earDenied?: boolean;
}

interface SensesBridge {
  sensesState?: () => string;
  setSense?: (name: string, on: boolean) => void;
}

const sensesBridge = (): SensesBridge | undefined =>
  (window as unknown as { ZubairBridge?: SensesBridge }).ZubairBridge;

function paintSenses(state: SensesState): void {
  for (const button of document.querySelectorAll<HTMLButtonElement>('[data-sense]')) {
    const on = state[button.dataset.sense === 'ear' ? 'ear' : 'body'] === true;
    button.classList.toggle('lit', on);
    const label = button.querySelector('.state');
    if (label) label.textContent = on ? 'شغّال' : 'مطفأ';
  }
  const denied = document.getElementById('senses-denied');
  if (denied) denied.hidden = !state.earDenied;
}

(window as unknown as { __zubairSenses?: (state: SensesState) => void }).__zubairSenses = paintSenses;

function bindSenses(): void {
  const card = document.getElementById('senses-card');
  const bridge = sensesBridge();
  if (!card || !bridge || typeof bridge.sensesState !== 'function') return;
  card.hidden = false;
  try {
    paintSenses(JSON.parse(bridge.sensesState()) as SensesState);
  } catch (error) {
    /* جسرٌ بلا حالةٍ مقروءة: تبقى الأزرار مطفأةً كما رُسمت */
  }
  for (const button of card.querySelectorAll<HTMLButtonElement>('[data-sense]')) {
    button.onclick = () => {
      const on = !button.classList.contains('lit');
      if (bridge.setSense) bridge.setSense(button.dataset.sense ?? '', on);
    };
  }
}

/** زرٌّ ظاهر يفتح حقلَ ملفٍّ مخفيّاً، ويرفع ما اختير — و`busy` ما يُقال في الحوار أثناء الرفع. */
function wire(openId: string, inputId: string, url: string, busy?: string): void {
  const open = document.getElementById(openId);
  const input = document.getElementById(inputId) as HTMLInputElement | null;
  if (!open || !input) return;
  open.onclick = () => input.click();
  input.onchange = async () => {
    const chosen = input.files && input.files[0];
    input.value = '';
    if (!chosen) return;
    const body = new FormData();
    body.append('file', chosen);
    if (busy) working(busy);
    const data = await post(url, body);
    if (!data) return;
    apply(data);
    /* ملفٌّ صفحاتُه صور: الخادم أخرجها، والمتصفّح هو الذي يفكّها — كما في `eyes.py`. */
    if (data.scan) await look(data.scan.pages, data.scan.token);
  };
}

/* ————— عينُه على الورق —————
 *
 * أكبرُ ضلعٍ يُرسَل: صفحةٌ ٣٠٠ نقطة في البوصة تبلغ ٣٥٠٠ بكسلاً، ولا يزيد الحرفُ
 * وضوحاً عن ٢٦٠٠ إلا ثِقلاً على الجوال. وتُضغَط (gzip) لأن الورق أبيضُ في أكثره:
 * ٨ ميغابايت رماديّة تصير بضع مئاتٍ من الكيلوبايت. */
const PAGE_MAX_SIDE = 2600;

/** يفكّ صورةَ صفحةٍ بالمتصفّح ويُخرج رماديَّها (٢٥٥=ورق) مضغوطاً. */
async function pageGray(url: string): Promise<{ width: number; height: number; pixels: Blob } | null> {
  const image = new Image();
  image.src = url;
  try {
    await image.decode();
  } catch (error) {
    return null;
  }
  const k = Math.min(1, PAGE_MAX_SIDE / Math.max(image.naturalWidth, image.naturalHeight));
  const width = Math.max(1, Math.round(image.naturalWidth * k));
  const height = Math.max(1, Math.round(image.naturalHeight * k));
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, width, height);
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(image, 0, 0, width, height);
  const rgba = ctx.getImageData(0, 0, width, height).data;
  const gray = new Uint8Array(width * height);
  for (let i = 0, j = 0; j < gray.length; i += 4, j++) {
    gray[j] = (rgba[i] * 77 + rgba[i + 1] * 150 + rgba[i + 2] * 29) >> 8;
  }
  /* متصفّحٌ بلا CompressionStream يُرسل الخامَ، والخادمُ يميّز الاثنين بأوّل بايتين. */
  if (typeof CompressionStream === 'undefined') {
    return { width, height, pixels: new Blob([gray]) };
  }
  const zipped = await new Response(new Blob([gray]).stream().pipeThrough(new CompressionStream('gzip'))).blob();
  return { width, height, pixels: zipped };
}

/* الملفُّ الذي تقرؤه الصفحةُ الآن. أُرفق ملفٌّ ثانٍ والأولُ يُقرأ: حلقةُ الأول تقف عند صفحتها التالية بدل أن ترسل
   صفحاتِه بأرقامها فتُقرأ في مكان صفحات الثاني. والخادمُ يحرس الشيءَ نفسَه برمزه (`scan_read`): هذا يُسكت الحلقةَ
   القديمة، وذاك يمنع الاختلاط ولو وصلت صفحتُها. */
let scanning = '';

/** يقرأ الصفحاتِ صفحةً صفحة: صورتُها تخرج له، والمتصفّح يفكّها، ورماديُّها يعود ليقرأه. */
async function look(pages: number, token: string): Promise<void> {
  scanning = token;
  const bubble = working('');
  for (let i = 0; i < pages; i++) {
    if (scanning !== token) return;
    const url = `/api/scan/page?i=${i}&t=${encodeURIComponent(token)}`;
    if (bubble) {
      bubble.textContent = `ينظر إلى الصفحة ${i + 1} من ${pages}…`;
      const glance = document.createElement('img');
      glance.className = 'glance';
      glance.src = url;
      glance.alt = `الصفحة ${i + 1}`;
      bubble.appendChild(glance);
      bubble.scrollIntoView({ block: 'end' });
    }
    const seen = await pageGray(url);
    if (scanning !== token) return;
    if (!seen) {
      toast('ما قدرت أفتح صورة الصفحة', true);
      return;
    }
    const body = new FormData();
    body.append('page', String(i));
    body.append('token', token);
    body.append('width', String(seen.width));
    body.append('height', String(seen.height));
    body.append('pixels', seen.pixels, 'page.gz');
    const data = await post('/api/scan/read', body);
    if (!data || data.stale) return;
    /* الوسيطة تردّ تقدّماً فقط. وما فيه لوحةٌ أو تنبيهٌ إمّا اكتمال القراءة أو عطبٌ — وفي الحالين ينتهي. */
    if (data.panel || data.toast) {
      apply(data);
      return;
    }
  }
}

/* ————— ليلٌ أو نهار، باختيار الأب —————
 *
 * والخيار يُحفَظ في الجهاز فيُقرأ في `index.html` قبل أوّل رسم — فلا تومض
 * الشاشة بلونٍ ثم تنقلب. وما لم يختر شيئاً بقي على تفضيل نظامه.
 */
const themeButton = document.getElementById('theme');
if (themeButton) {
  themeButton.onclick = () => {
    const root = document.documentElement;
    const now =
      root.getAttribute('data-theme') ||
      (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
    const next = now === 'dark' ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try {
      localStorage.setItem('zubair-theme', next);
    } catch (error) {
      /* متصفّحٌ يمنع التخزين: يبقى الاختيار لهذه الجلسة وحدها */
    }
    /* ترويستا اللون في `index.html` معلّقتان بتفضيل النظام، وقد صار الاختيار
       صريحاً — فتُبدَّلان بواحدةٍ تقول لونَ ما يُرى الآن. */
    for (const meta of document.querySelectorAll('meta[name="theme-color"]')) meta.remove();
    const meta = document.createElement('meta');
    meta.name = 'theme-color';
    meta.content = next === 'light' ? '#f3eee1' : '#0b0e15';
    document.head.appendChild(meta);
  };
}

/* التبويبات تُجلَب بلا إعادة تحميل، ويبقى الرابط صالحاً لمن فتحه مباشرة. */
document.addEventListener('click', async (event: MouseEvent) => {
  const link = (event.target as HTMLElement).closest('.tab') as HTMLAnchorElement | null;
  if (!link) return;
  event.preventDefault();
  const tab = new URL(link.href, location.origin).searchParams.get('tab') || 'chat';
  const response = await fetch(`/?tab=${tab}`);
  const html = await response.text();
  const parsed = new DOMParser().parseFromString(html, 'text/html');
  panel().innerHTML = (parsed.getElementById('panel') as HTMLElement).innerHTML;
  select(tab);
  // اللوحة القديمة أُتلفت بحقلها المركَّز، وقد لا يُطلَق `focusout` لعنصرٍ حُذف: فلا تبقى التبويباتُ مخفيّة
  syncTyping();
  bind();
});

/* ————— الكيبورد: يُقاس المرئي لا المُخطَّط —————
 *
 * هذا استثناءٌ من قاعدة الملفّ («لا منطق واجهة هنا») ولا حيلة فيه: العلّة لا
 * يُعبَّر عنها بـCSS أصلاً.
 *
 * قِيس على SM-S938B (أندرويد ١٦) والكيبورد مفتوح:
 *
 *     innerHeight              891   ← منفذ التخطيط: الشاشة كاملة
 *     visualViewport.height    485   ← ما فوق الكيبورد فعلاً
 *     visualViewport.offsetTop 407
 *     .app = 0..891     الترويسة = 0..105     docScrollTop = 0
 *
 * أي أن الصفحة **لم تُمرَّر**: WebView يُبقي منفذ التخطيط بكامل ارتفاع النافذة
 * ويُزيح «منفذ العرض المرئي» وحده ليُظهر حقل الكتابة. فيبقى `.app` بارتفاع
 * الشاشة كلِّها، وتقع ترويستُه (0..105) خارج النطاق المرئي (407..892) — فيرى
 * الأب فراغاً أسود مكان دماغ ابنه.
 *
 * ولا `100dvh` ولا `100%` ولا `overflow: hidden` يمسّ هذا: كلُّها تصف منفذ
 * التخطيط، والمُزاح غيرُه. فيُقاس المرئي ويُثبَّت الجسد عليه. */
const seen = window.visualViewport;
if (seen) {
  const fit = () => {
    document.body.style.height = `${seen.height}px`;
    document.body.style.top = `${seen.offsetTop}px`;
  };
  seen.addEventListener('resize', () => { fit(); followEnd(); });
  seen.addEventListener('scroll', fit);
  fit();
}
/* ————— الكيبورد مفتوحٌ فلا تبويبات: الحقلُ يلي الكيبورد مباشرةً —————
 *
 * `#panel` (وفيه شريطُ الكتابة) ثم `.tabs` بترتيب الشيفرة، فكان الكيبورد يفتح فيقع شريطُ التبويبات **بين** حقل
 * «كلّم زبير» والكيبورد، يأكل ستّين بكسلاً من شاشةٍ ضيّقة أصلاً ويدفع الحقلَ إلى الأعلى. والأبُ يكتب لا يتنقّل:
 * فمن التركيز على حقلٍ إلى فقدِه تُخفى التبويبات (`html.typing` في CSS). والقياسُ بالتركيز لا بحجم `visualViewport`
 * لأنه فوريٌّ وهو نفسُه على الحاسوب والجوال، ولا ينتظر أن يستقرّ حجمُ المنفذ. */
const isField = (node: EventTarget | null): boolean =>
  node instanceof HTMLTextAreaElement ||
  (node instanceof HTMLInputElement && !['checkbox', 'radio', 'file', 'button', 'submit', 'range'].includes(node.type));
const syncTyping = (): void => {
  document.documentElement.classList.toggle('typing', isField(document.activeElement));
};
document.addEventListener('focusin', () => { syncTyping(); followEnd(); });
/* بعد صفرٍ لا فوراً: عند الانتقال من حقلٍ إلى حقلٍ يمرّ لحظةٌ لا تركيزَ فيها ولا يجوز أن تُعاد التبويبات */
/* ولا تعود التبويباتُ **بين لمسةٍ ورفعِها**: ظهورُها يُقصّر اللوحةَ ويُزيح شريطَ الكتابة ستّين بكسلاً فتفوت النقرةُ زرَّها
   (وهذا كان عطبَ «زر الإرسال لا يعمل من أول مرة»). فما دام إصبعٌ على شريط الكتابة تُؤجَّل عودتُها إلى ما بعد رفعه. */
let pressingUntil = 0;
document.addEventListener('pointerdown', (event: PointerEvent) => {
  if ((event.target as Element | null)?.closest?.('.composer')) pressingUntil = Date.now() + 700;
}, true);
document.addEventListener('focusout', () => {
  setTimeout(syncTyping, Math.max(0, pressingUntil - Date.now()));
});

/* وتغيّرُ حجم اللوحة نفسِها (لا المنفذ وحده) يُتبَع كذلك: `#panel` يملأ ما بين الترويسة والتبويبات، فيتبدّل
   ارتفاعُه بتبدّل الجسد. ولا يُراقَب `#stream` نفسُه لأنه يُستبدَل مع كلّ ردّ فتنقطع مراقبتُه. */
if (typeof ResizeObserver !== 'undefined') new ResizeObserver(followEnd).observe(panel());
window.addEventListener('resize', followEnd);

/* ————— حياتُه: ما يقوله بمبادرته يصل وحده —————
 *
 * هو من يتكلّم أحياناً لا أنت (`core/will.py`). فالشاشةُ تسأل كلَّ عشرين ثانية — ما دامت ظاهرةً وتبويبُ الحوار
 * مفتوحاً — عمّا قاله بعد آخر دورٍ عندها، وتُلحقه بآخر الحوار بلا أن تمسّ ما تكتبه. والسؤالُ نفسُه يقول للخادم إنك
 * «معه» وإن سكتّ. ولا منطقَ هنا: الأدوارُ تصل مبنيّةً في بايثون (`_turn.html`) كسائر اللوحات. */
const LIFE_POLL_MS = 20_000;

interface LifeData {
  count: number;
  turns: string[];
}

async function listen(): Promise<void> {
  const stream = document.getElementById('stream');
  if (!stream || document.visibilityState !== 'visible') return;
  const count = stream.querySelectorAll('.turn[data-index]').length;
  let data: LifeData;
  try {
    const response = await fetch(`/api/life?count=${count}`);
    if (!response.ok) return;
    data = (await response.json()) as LifeData;
  } catch (error) {
    return;
  }
  if (!data.turns.length) return;
  /* وإن تبدّلت اللوحةُ أثناء السؤال (أرسلتَ أنت) فالأدوارُ وصلت معها: لا يُلحَق شيءٌ مرّتين */
  const now = document.getElementById('stream');
  if (!now || now.querySelectorAll('.turn[data-index]').length !== count) return;
  now.insertAdjacentHTML('beforeend', data.turns.join(''));
  stickToEnd();
}
setInterval(listen, LIFE_POLL_MS);

bind();
