/* ═══════════════════════════════════════════════
   SafePlace — Volume Boost (Web Audio)
   Amplifie le son des <video> et <audio> au-delà du
   plafond navigateur (100%). Un compresseur limite
   la saturation. Réglable via window.SP_VOLUME_BOOST.
   ═══════════════════════════════════════════════ */
(function () {
  'use strict';

  var BOOST = window.SP_VOLUME_BOOST || 2;
  var ctx = null;

  function getCtx() {
    if (!ctx) {
      var AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC();
    }
    return ctx;
  }

  function attach(el) {
    if (el.dataset.spBoosted) return;
    el.dataset.spBoosted = '1';
    var c = getCtx();
    if (!c) return;
    var src;
    try {
      src = c.createMediaElementSource(el);
    } catch (e) {
      return; /* déjà routé ailleurs */
    }
    var gain = c.createGain();
    gain.gain.value = BOOST;
    /* Compresseur : évite que l'amplification sature/crache */
    var comp = c.createDynamicsCompressor();
    comp.threshold.value = -10;
    comp.knee.value = 15;
    comp.ratio.value = 8;
    comp.attack.value = 0.003;
    comp.release.value = 0.25;
    src.connect(gain);
    gain.connect(comp);
    comp.connect(c.destination);
  }

  /* Au premier play (geste utilisateur → AudioContext autorisé) */
  document.addEventListener('play', function (e) {
    var t = e.target;
    if (!t || (t.tagName !== 'VIDEO' && t.tagName !== 'AUDIO')) return;
    if (t.srcObject) return; /* flux caméra/micro (studio) : ne pas toucher */
    var c = getCtx();
    if (c && c.state === 'suspended') c.resume();
    attach(t);
  }, true);
})();
