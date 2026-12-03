/* ————— جسرٌ بلا مقبس —————
 *
 * على الحاسوب: خادمٌ حقيقي، و`fetch` تعمل كما هي — وهذا الملف لا يفعل شيئاً.
 * على الجوال: لا خادمَ ولا منفذ، فيُبدَّل `fetch` بنداءٍ يمرّ إلى بايثون في
 * العملية نفسها (انظر `zubair/android_boot.py`).
 *
 * ولماذا `fetch` وحدها: الواجهة كلُّها تمرّ بها — لا نموذجَ HTML واحداً في
 * القوالب. فموضعُ التبديل واحد، وapp.js لا يعلم بشيء من هذا.
 *
 * والنداء غيرُ متزامن بقصد: `@JavascriptInterface` يُنفَّذ على خيط جافاسكربت،
 * فلو انتظر الجوابَ لتجمّدت الصفحة ولم تظهر فقاعةُ «يفكّر…» أصلاً. فيُرسَل
 * الطلب برقمٍ، ويُوقَظ الوعدُ حين يعود الجواب.
 */
(function () {
  'use strict';

  var bridge = window.ZubairBridge;
  if (!bridge) return;

  var pending = new Map();
  var counter = 0;

  /** يُنادى من Kotlin. والحمولتان base64 كي لا يُفلَت نصٌّ داخل نصّ. */
  window.__zubairSettle = function (id, status, headersB64, bodyB64) {
    var settle = pending.get(id);
    if (!settle) return;
    pending.delete(id);
    settle(status, headersB64, bodyB64);
  };

  function decode(b64) {
    var binary = atob(b64);
    var out = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
    return out;
  }

  function encode(buffer) {
    var view = new Uint8Array(buffer);
    var binary = '';
    /* قِطَعٌ لا دفعةً واحدة: `apply` على مصفوفةٍ كبيرة يتجاوز حدّ المعاملات. */
    var CHUNK = 0x8000;
    for (var i = 0; i < view.length; i += CHUNK) {
      binary += String.fromCharCode.apply(null, view.subarray(i, i + CHUNK));
    }
    return btoa(binary);
  }

  function text(bytes) {
    return new TextDecoder('utf-8').decode(bytes);
  }

  window.fetch = function (input, init) {
    var request = new Request(input, init);
    var method = request.method.toUpperCase();
    var carries = method !== 'GET' && method !== 'HEAD';

    /* `Request.arrayBuffer` هو الذي يُصرّف FormData إلى multipart بحدوده —
     * فالمتصفّح يُصرّفها لا نحن، ويبقى الخادم يقرأ ما كان يقرأ. */
    var packed = carries ? request.arrayBuffer() : Promise.resolve(null);

    return packed.then(function (buffer) {
      var id = ++counter;
      var answer = new Promise(function (resolve) {
        pending.set(id, function (status, headersB64, bodyB64) {
          var headers = JSON.parse(text(decode(headersB64)));
          /* ترويسةُ الطول تصف الجسدَ المُرسَل، وهنا الجسدُ حاضرٌ كاملاً —
           * فبقاؤها يُوقع تعارضاً في بعض المتصفّحات. */
          delete headers['content-length'];
          delete headers['content-encoding'];
          var body = status === 204 || status === 304 ? null : decode(bodyB64);
          resolve(new Response(body, { status: status, headers: headers }));
        });
      });
      bridge.request(
        id,
        method,
        request.url,
        carries ? request.headers.get('content-type') || '' : '',
        buffer ? encode(buffer) : ''
      );
      return answer;
    });
  };
})();
