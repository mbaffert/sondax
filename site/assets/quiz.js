/* Quiz d'affinité avec les candidats (site/quiz/).
 *
 * Tout se passe dans le navigateur : aucune requête, aucun stockage
 * (ni localStorage, ni sessionStorage, ni cookie), aucune réponse dans l'URL.
 * Données écrites au build par scripts/build_quiz.py dans <script id="quiz-data">.
 *
 * La logique (tirage, score, classement) est pure et exportée pour les tests
 * Node (scripts/test_quiz.mjs) ; l'interface ne démarre que dans un navigateur.
 */
(function (racine, fabrique) {
  var api = fabrique();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (typeof document !== 'undefined') {
    racine.QuizSondax = api;
    var go = function () { api.demarrer(document); };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go);
    else go();
  }
}(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var BAREME = [3, 2, 1];

  /* ------------------------------------------------------------ logique */

  /** Copie mélangée (Fisher-Yates). rng : fonction qui rend un réel de [0, 1). */
  function melanger(liste, rng) {
    rng = rng || Math.random;
    var a = liste.slice();
    for (var i = a.length - 1; i > 0; i--) {
      var j = Math.floor(rng() * (i + 1));
      var t = a[i]; a[i] = a[j]; a[j] = t;
    }
    return a;
  }

  /** Identifiants uniques des candidats qui portent une proposition. */
  function porteursDe(p) {
    var vus = {}, res = [];
    for (var i = 0; i < p.p.length; i++) {
      var c = p.p[i].c;
      if (!vus[c]) { vus[c] = 1; res.push(c); }
    }
    return res;
  }

  /** Ordre des thèmes : tiré au hasard à chaque visite. */
  function ordreThemes(themes, rng) { return melanger(themes, rng); }

  /**
   * Un écran de propositions pour un thème.
   * props : propositions jouables du thème. opts : {rng, max (10), eviter : ids à éviter si possible}.
   * Tour 1 : candidats dans un ordre aléatoire, une proposition chacun (une proposition à plusieurs
   * porteurs compte pour chacun d'eux), jusqu'à max ; avec plus de max candidats, cela revient à
   * tirer max candidats au hasard. Tour 2, seulement s'il y a moins de max candidats : une 2e
   * proposition pour des candidats tirés au hasard, puis on s'arrête.
   */
  function tirerEcran(props, opts) {
    opts = opts || {};
    var rng = opts.rng || Math.random, max = opts.max || 10;
    var eviter = {};
    (opts.eviter || []).forEach(function (id) { eviter[id] = 1; });
    var parCand = {}, cands = [];
    props.forEach(function (p) {
      porteursDe(p).forEach(function (c) {
        if (!parCand[c]) { parCand[c] = []; cands.push(c); }
        parCand[c].push(p);
      });
    });
    var compte = {}, pris = {}, ecran = [];

    function choisir(c, limite) {
      var possibles = parCand[c].filter(function (p) {
        return !pris[p.id] && porteursDe(p).every(function (x) { return (compte[x] || 0) < limite; });
      });
      if (!possibles.length) return;
      var frais = possibles.filter(function (p) { return !eviter[p.id]; });
      var lot = frais.length ? frais : possibles;
      var p = lot[Math.floor(rng() * lot.length)];
      pris[p.id] = 1;
      ecran.push(p);
      porteursDe(p).forEach(function (x) { compte[x] = (compte[x] || 0) + 1; });
    }

    var ordre = melanger(cands, rng);
    for (var i = 0; i < ordre.length && ecran.length < max; i++) {
      if (!compte[ordre[i]]) choisir(ordre[i], 1);
    }
    if (ecran.length < max && cands.length < max) {
      var ordre2 = melanger(cands, rng);
      for (var k = 0; k < ordre2.length && ecran.length < max; k++) {
        if ((compte[ordre2[k]] || 0) < 2) choisir(ordre2[k], 2);
      }
    }
    return melanger(ecran, rng);
  }

  /**
   * Score par candidat. manches : [{montres: [ids], classement: [id1, id2, id3]}].
   * Rend {candidat: {points, montres}} : points = 3/2/1 à chaque porteur ; montres = nombre de
   * propositions du candidat affichées sur les écrans retenus.
   */
  function calculerScores(manches, propsParId) {
    var s = {};
    function fiche(c) { return s[c] || (s[c] = {points: 0, montres: 0}); }
    manches.forEach(function (m) {
      m.montres.forEach(function (id) {
        porteursDe(propsParId[id]).forEach(function (c) { fiche(c).montres++; });
      });
      m.classement.forEach(function (id, rang) {
        porteursDe(propsParId[id]).forEach(function (c) { fiche(c).points += BAREME[rang] || 0; });
      });
    });
    return s;
  }

  /** Classement : points décroissants, puis le moins montré, puis ordre alphabétique (cle(c)). */
  function classer(scores, cle) {
    cle = cle || function (c) { return c; };
    return Object.keys(scores).map(function (c) {
      return {id: c, points: scores[c].points, montres: scores[c].montres};
    }).sort(function (a, b) {
      return (b.points - a.points) || (a.montres - b.montres) ||
        String(cle(a.id)).localeCompare(String(cle(b.id)), 'fr');
    });
  }

  /* ---------------------------------------------------------- interface */

  function esc(t) {
    return String(t).replace(/[&<>"']/g, function (ch) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch];
    });
  }

  var ICONES = {
    pouvoir_achat: '<circle cx="12" cy="12" r="8.5"/><path d="M15.5 8.6a4.2 4.2 0 1 0 0 6.8M6.5 11h6M6.5 13.5h6"/>',
    economie: '<path d="M4 19.5h16M6.5 16v-4M11 16V8M15.5 16v-6M20 5l-4 3"/>',
    immigration: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.6 2.4 3.8 5.2 3.8 8.5s-1.2 6.1-3.8 8.5c-2.6-2.4-3.8-5.2-3.8-8.5S9.4 5.9 12 3.5z"/>',
    securite: '<path d="M12 3.5l7 2.8v5.2c0 4.3-2.9 7.6-7 9-4.1-1.4-7-4.7-7-9V6.3z"/><path d="M9 12l2.2 2.2L15.3 10"/>',
    environnement: '<path d="M5 19c0-8 5-13 14-14 0 9-5 14-12 14"/><path d="M5 19c3-4 6-6.5 9-8"/>',
    international: '<path d="M5 20.5V4M5 4.5h11l-2 3.5 2 3.5H5"/>',
    institutions: '<path d="M3.5 9.5L12 4l8.5 5.5M5 20h14M6.5 10.5v7M10 10.5v7M14 10.5v7M17.5 10.5v7"/>',
    logement: '<path d="M4 11l8-6.5 8 6.5M6.5 9.5V19.5h11V9.5M10 19.5v-5h4v5"/>',
    education: '<path d="M2.5 9.5L12 5l9.5 4.5L12 14z"/><path d="M6.5 11.5v4.2c1.5 1.4 3.4 2.1 5.5 2.1s4-.7 5.5-2.1v-4.2M21.5 9.5v5"/>',
    sante: '<path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.4 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z"/><path d="M12 10.5v5M9.5 13h5"/>'
  };
  function icone(id) {
    return '<svg class="qz-ticon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" ' +
      'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' + (ICONES[id] || ICONES.economie) + '</svg>';
  }
  var ICO_MELANGE = '<svg class="qz-ico" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M3 7h3.5c4 0 6.5 10 11 10H21M3 17h3.5c1.6 0 2.9-1.6 4-3.6M13.5 9.6c1.1-1.5 2.4-2.6 4-2.6H21M18.5 4.5L21 7l-2.5 2.5M18.5 14.5L21 17l-2.5 2.5"/></svg>';
  var ICO_CADENAS = '<svg viewBox="0 0 24 24" aria-hidden="true" class="qz-ico"><rect x="5" y="10.5" width="14" height="10" rx="2.5" ' +
    'fill="none" stroke="currentColor" stroke-width="2"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" fill="none" ' +
    'stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  var ICO_EXT = '<svg class="qz-ext" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M9.5 3H13v3.5M13 3L7.5 8.5M12 9.5V13H3V4h3.5"/></svg>';

  function portrait(c, classe) {
    if (c.photo) return '<img class="' + classe + '" src="' + esc(c.photo) + '" alt="" loading="lazy" width="240" height="240">';
    return '<span class="' + classe + ' qz-init" aria-hidden="true">' + esc(c.init) + '</span>';
  }

  /**
   * Caricature « pop art » du candidat en tête : quatre vignettes contrastées sur fonds
   * vifs, façon sérigraphie. Rendu isolé dans .caric-pop (quiz.css). Mêmes couleurs,
   * même ordre pour tous les candidats.
   */
  var POP_FONDS = ['#FFE14D', '#FF6A4D', '#7FD3F7', '#9BE38A'];
  var ICO_POIGNEE = '<svg viewBox="0 0 12 18" width="12" height="18"><g fill="currentColor"><circle cx="3" cy="3" r="1.6"/><circle cx="9" cy="3" r="1.6"/><circle cx="3" cy="9" r="1.6"/><circle cx="9" cy="9" r="1.6"/><circle cx="3" cy="15" r="1.6"/><circle cx="9" cy="15" r="1.6"/></g></svg>';
  var ICO_HAUT = '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M4 10l4-4 4 4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var ICO_BAS = '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  function caricature(c) {
    var cases = POP_FONDS.map(function (f) {
      var dedans = c.photo ? '<img src="' + esc(c.photo) + '" alt="">' :
        '<span class="caric-pop__init">' + esc(c.init) + '</span>';
      return '<div class="caric-pop__case" style="background:' + f + '">' + dedans + '</div>';
    }).join('');
    return '<div class="caric-pop" role="img" aria-label="Portrait de ' + esc(c.nom) + ' façon pop art">' + cases + '</div>';
  }

  /* Mesure d'audience anonyme (Umami) : thèmes choisis, propositions classées et candidat final. */
  function suivre(nom, donnees) {
    try { if (typeof umami !== 'undefined' && umami.track) umami.track(nom, donnees); } catch (e) { /* bloqueur, hors ligne */ }
  }

  /* ---- partage du résultat ----
   * La page partagée est quiz/resultat/<id>.html (générée par scripts/partage_quiz.py) :
   * son aperçu (og:image) montre le candidat, puis elle renvoie vers quiz/?r=<id>. */
  var ICO_PARTAGE = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M10 13V3M6 7l4-4 4 4"/><path d="M4 11v5h12v-5"/></svg>';
  function lienResultat(id) { return new URL('resultat/' + encodeURIComponent(id) + '.html', location.href).href.split('?')[0]; }
  function texteResultat(nom) { return 'Selon le test Sondax, je suis le plus proche de ' + nom + '. Et toi, tu es plus proche de qui ?'; }
  /* Le partage est le cœur de l'écran final : l'image exacte qui part avec le lien, puis le gros bouton. */
  function blocPartage(id, nom) {
    var url = lienResultat(id), txt = texteResultat(nom), u = encodeURIComponent(url), t = encodeURIComponent(txt);
    var res = [
      ['whatsapp', 'WhatsApp', 'https://wa.me/?text=' + encodeURIComponent(txt + ' ' + url)],
      ['x', 'X', 'https://x.com/intent/post?text=' + t + '&url=' + u],
      ['bluesky', 'Bluesky', 'https://bsky.app/intent/compose?text=' + encodeURIComponent(txt + ' ' + url)],
      ['facebook', 'Facebook', 'https://www.facebook.com/sharer/sharer.php?u=' + u]
    ].map(function (r) {
      return '<a class="qz-reseau" data-canal="' + r[0] + '" href="' + esc(r[2]) + '" target="_blank" rel="noopener">' + r[1] +
        '<span class="qz-vh"> (nouvel onglet)</span></a>';
    }).join('');
    return '<figure class="qz-image-res">' +
        '<img src="resultat/' + esc(id) + '.jpg" width="1200" height="630" alt="Votre carte de résultat : « Selon le test Sondax, je suis le plus proche de ' + esc(nom) + '. Et toi ? »">' +
        '<span class="qz-sticker qz-sticker-match">Votre match&nbsp;!</span>' +
      '</figure>' +
      '<div class="qz-partage">' +
        '<p class="qz-partage-titre">Et vos amis, ils sont plus proches de qui&nbsp;?</p>' +
        '<p class="qz-partage-sous">Envoyez-leur votre carte&nbsp;: le lien les amène au test.</p>' +
        '<button type="button" class="qz-btn qz-btn-grand qz-btn-jaune" data-act="partager" data-id="' + esc(id) + '" data-nom="' + esc(nom) + '">' +
          ICO_PARTAGE + '<span>Partager mon résultat</span></button>' +
        '<div class="qz-reseaux">' + res +
          '<a class="qz-reseau" data-canal="image" href="resultat/' + esc(id) + '.jpg" download="quiz-sondax-' + esc(id) + '.jpg">Image</a></div>' +
      '</div>';
  }
  function partager(bouton) {
    var id = bouton.getAttribute('data-id'), nom = bouton.getAttribute('data-nom');
    var url = lienResultat(id), txt = texteResultat(nom), lib = bouton.querySelector('span');
    var natif = navigator.share && window.matchMedia && window.matchMedia('(pointer:coarse)').matches;
    function copier() {
      var fait = function () { lib.textContent = 'Lien copié, à vous de le coller\u00a0!'; };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt + ' ' + url).then(fait, function () { window.prompt('Copiez ce lien :', url); });
      } else { window.prompt('Copiez ce lien :', url); }
      suivre('quiz-partage', {candidat: nom, canal: 'lien'});
    }
    if (!natif) { copier(); return; }
    var data = {title: 'Pour qui voter en 2027 ? Le test Sondax', text: txt, url: url};
    var envoyer = function () {
      navigator.share(data).then(function () { suivre('quiz-partage', {candidat: nom, canal: data.files ? 'natif-image' : 'natif'}); },
        function (err) { if (!err || err.name !== 'AbortError') copier(); });
    };
    if (!window.fetch || !window.File || !navigator.canShare) { envoyer(); return; }
    fetch('resultat/' + encodeURIComponent(id) + '.jpg').then(function (r) { return r.ok ? r.blob() : null; }).then(function (b) {
      if (b) {
        var f = new File([b], 'quiz-sondax-' + id + '.jpg', {type: 'image/jpeg'});
        if (navigator.canShare({files: [f]})) data.files = [f];
      }
    }, function () {}).then(envoyer);
  }

  function demarrer(doc) {
    var noeud = doc.getElementById('quiz-data');
    if (noeud) jeu(doc, JSON.parse(noeud.textContent));
    var filtre = doc.getElementById('qz-filtre');
    if (filtre) initFiltre(doc, filtre);
  }

  /* Page « Toutes les propositions » : filtre par candidat. */
  function initFiltre(doc, select) {
    var cartes = [].slice.call(doc.querySelectorAll('.qz-pcard'));
    var sections = [].slice.call(doc.querySelectorAll('.qz-tsec'));
    var sortie = doc.getElementById('qz-filtre-nb');
    function appliquer() {
      var c = select.value, n = 0;
      cartes.forEach(function (li) {
        var ok = !c || (' ' + li.getAttribute('data-c') + ' ').indexOf(' ' + c + ' ') >= 0;
        li.hidden = !ok;
        if (ok) n++;
      });
      sections.forEach(function (s) {
        var vis = s.querySelectorAll('.qz-pcard:not([hidden])').length;
        s.hidden = !vis;
        var nb = s.querySelector('.qz-nb');
        if (nb) nb.textContent = vis;
      });
      if (sortie) sortie.textContent = c ? n + ' proposition' + (n > 1 ? 's' : '') : '';
    }
    select.addEventListener('change', appliquer);
    appliquer();
  }

  function jeu(doc, D) {
    var R = D.regles, NB_T = R.themes, NB_C = R.choix, NB_E = R.ecran;
    var parId = {}, parTheme = {}, nomTheme = {};
    D.props.forEach(function (p) { parId[p.id] = p; (parTheme[p.t] = parTheme[p.t] || []).push(p); });
    D.themes.forEach(function (t) { nomTheme[t.id] = t.nom; });
    var themesJouables = D.themes.filter(function (t) { return (parTheme[t.id] || []).length >= NB_C; });
    var reduit = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    var el = {
      accueil: doc.getElementById('qz-accueil'), themes: doc.getElementById('qz-themes'),
      jeu: doc.getElementById('qz-jeu'), resultat: doc.getElementById('qz-resultat'),
      annonce: doc.getElementById('qz-annonce')
    };
    var S;   // état de la partie, en mémoire seulement
    function nouvellePartie() {
      S = {ordre: ordreThemes(themesJouables), choisis: [], manches: {}, etape: 0};
    }
    nouvellePartie();

    function annoncer(t) { el.annonce.textContent = ''; setTimeout(function () { el.annonce.textContent = t; }, 30); }

    function montrer(cle, focusSel) {
      ['accueil', 'themes', 'jeu', 'resultat'].forEach(function (k) {
        var s = el[k];
        if (k === cle) {
          s.hidden = false;
          s.classList.remove('is-on');
          void s.offsetWidth;   // relance la transition
          s.classList.add('is-on');
        } else {
          s.hidden = true;
          s.classList.remove('is-on');
        }
      });
      var top = doc.getElementById('quiz').getBoundingClientRect().top + window.pageYOffset - 70;
      if (window.pageYOffset > top) window.scrollTo({top: Math.max(0, top), behavior: reduit ? 'auto' : 'smooth'});
      var f = focusSel && el[cle].querySelector(focusSel);
      if (f) f.focus({preventScroll: true});
    }

    /* ---- écran des thèmes ---- */

    /* ---- glisser-déposer (souris, doigt, stylet) ----
     * Sources [data-drag], cibles [data-drop]. Souris : le glissement démarre après 6 px.
     * Doigt : appui long (220 ms) sur les cartes de la liste, pour laisser défiler la page ;
     * départ immédiat dans les podiums (touch-action: none). Le toucher simple reste un clic. */
    var dnd = null, clicBloque = false;
    function cibleSous(x, y) {
      var e = document.elementFromPoint(x, y);
      return e ? e.closest('[data-drop]') : null;
    }
    function debutGlisse(d) {
      var r = d.src.getBoundingClientRect();
      var g = d.src.cloneNode(true);
      g.removeAttribute('id'); g.classList.add('qz-fantome'); g.setAttribute('aria-hidden', 'true');
      g.style.width = r.width + 'px'; g.style.left = r.left + 'px'; g.style.top = r.top + 'px';
      (document.querySelector('.quiz') || document.body).appendChild(g);
      d.g = g; d.dx = d.x0 - r.left; d.dy = d.y0 - r.top; d.actif = true;
      d.src.classList.add('is-source');
      if (navigator.vibrate) { try { navigator.vibrate(12); } catch (e) {} }
    }
    function bougeGlisse(x, y) {
      dnd.g.style.left = (x - dnd.dx) + 'px'; dnd.g.style.top = (y - dnd.dy) + 'px';
      var c = cibleSous(x, y);
      if (c !== dnd.cible) {
        if (dnd.cible) dnd.cible.classList.remove('is-cible');
        dnd.cible = c;
        if (c) c.classList.add('is-cible');
      }
      var h = window.innerHeight, v = y < 90 ? -14 : y > h - 90 ? 14 : 0;
      dnd.defil = v;
    }
    function defiler() {
      if (!dnd) return;
      if (dnd.actif && dnd.defil) window.scrollBy(0, dnd.defil);
      dnd.raf = requestAnimationFrame(defiler);
    }
    function finDnd(deposer) {
      var d = dnd; dnd = null;
      if (!d) return;
      clearTimeout(d.timer); cancelAnimationFrame(d.raf);
      if (!d.actif) return;
      clicBloque = true; setTimeout(function () { clicBloque = false; }, 0);
      if (d.g) d.g.remove();
      d.src.classList.remove('is-source');
      if (d.cible) d.cible.classList.remove('is-cible');
      if (deposer && d.cible) d.deposer(d.src.getAttribute('data-drag'), d.cible.getAttribute('data-drop'));
    }
    function activerGlisser(zone, deposer) {
      zone.addEventListener('pointerdown', function (ev) {
        if (ev.button > 0 || dnd) return;
        var src = ev.target.closest('[data-drag]');
        if (!src || ev.target.closest('.qz-mini')) return;
        var immediat = ev.pointerType === 'mouse' || src.matches('.qz-pod, .qz-tslot');
        dnd = {src: src, x0: ev.clientX, y0: ev.clientY, actif: false, cible: null, deposer: deposer, defil: 0,
          immediat: immediat, id: ev.pointerId, touche: ev.pointerType !== 'mouse'};
        if (!immediat) dnd.timer = setTimeout(function () {
          if (dnd && !dnd.actif) { debutGlisse(dnd); bougeGlisse(dnd.x0, dnd.y0); }
        }, 220);
        dnd.raf = requestAnimationFrame(defiler);
      });
      // Pendant un appui long sur mobile, empêcher le défilement une fois le glissement lancé.
      zone.addEventListener('touchmove', function (ev) { if (dnd && dnd.actif) ev.preventDefault(); }, {passive: false});
      zone.addEventListener('contextmenu', function (ev) { if (dnd) ev.preventDefault(); });
      zone.addEventListener('click', function (ev) {
        if (clicBloque) { ev.stopImmediatePropagation(); ev.preventDefault(); }
      }, true);
    }
    window.addEventListener('pointermove', function (ev) {
      if (!dnd || ev.pointerId !== dnd.id) return;
      var dist = Math.abs(ev.clientX - dnd.x0) + Math.abs(ev.clientY - dnd.y0);
      if (!dnd.actif) {
        if (dnd.immediat && dist > 6) debutGlisse(dnd);
        else if (!dnd.immediat && dist > 10) { finDnd(false); return; }   // l'utilisateur fait défiler
        else return;
      }
      ev.preventDefault();
      bougeGlisse(ev.clientX, ev.clientY);
    }, {passive: false});
    window.addEventListener('pointerup', function () { finDnd(true); });
    window.addEventListener('pointercancel', function () { finDnd(false); });

    function placer(liste, valeur, rang, max) {
      var i = liste.indexOf(valeur);
      if (i >= 0) liste.splice(i, 1);
      rang = Math.max(0, Math.min(rang, liste.length));
      liste.splice(rang, 0, valeur);
      if (liste.length > max) liste.splice(max);
    }

    function rendreThemes() {
      var n = S.choisis.length;
      var puces = S.ordre.map(function (t) {
        var on = S.choisis.indexOf(t.id) >= 0;
        var bloque = !on && n >= NB_T;
        return '<button type="button" class="qz-theme' + (on ? ' is-on' : '') + '" data-drag="t:' + t.id + '" data-t="' + t.id + '" aria-pressed="' + on + '"' +
          (bloque ? ' aria-disabled="true"' : '') + '>' + icone(t.id) + '<span>' + esc(t.nom) + '</span>' +
          '<i class="qz-coche" aria-hidden="true"></i></button>';
      }).join('');
      var cases = '';
      for (var k = 0; k < NB_T; k++) {
        var tk = S.choisis[k];
        cases += tk ? '<li class="qz-tslot is-on" data-drag="s:' + k + '" data-drop="s:' + k + '"><span class="qz-tnum">' + (k + 1) + '</span>' +
            icone(tk) + '<span class="qz-tslot-nom">' + esc(nomTheme[tk]) + '</span>' +
            '<button type="button" class="qz-mini qz-retire" data-t="' + tk + '" aria-label="Retirer ' + esc(nomTheme[tk]) + '">×</button></li>' :
          '<li class="qz-tslot is-vide" data-drop="s:' + k + '"><span class="qz-tnum">' + (k + 1) + '</span><span class="qz-tslot-nom">Glissez ou touchez un thème</span></li>';
      }
      el.themes.innerHTML =
        '<div class="qz-tete"><span class="qz-etape">Avant de jouer</span></div>' +
        '<h2 id="qz-themes-titre" tabindex="-1">Choisissez les thèmes <span class="qz-mark">les plus importants</span> pour vous</h2>' +
        '<div class="qz-podium qz-podium-t"><p class="qz-podtit">Vos priorités</p><ol class="qz-tslots">' + cases + '</ol></div>' +
        '<div class="qz-grille-themes" data-drop="tliste">' + puces + '</div>' +
        '<div class="qz-barre">' +
          '<button type="button" class="qz-btn qz-btn-ghost" data-act="accueil">Retour</button>' +
          '<span class="qz-compteur" aria-live="polite"><b>' + n + '</b>/' + NB_T + '<span class="qz-vh"> thèmes choisis</span></span>' +
          '<button type="button" class="qz-btn" data-act="go"' + (n === NB_T ? '' : ' disabled') + '>C\'est parti</button>' +
        '</div>' +
        '<p class="qz-aide" id="qz-aide-themes">' + (n >= NB_T ? 'Pour changer, retirez d\'abord un thème.' : '&nbsp;') + '</p>';
    }

    activerGlisser(el.themes, function (src, dst) {
      var t = src.slice(0, 2) === 't:' ? src.slice(2) : S.choisis[+src.slice(2)];
      if (!t) return;
      if (dst === 'tliste') { var i = S.choisis.indexOf(t); if (i >= 0) S.choisis.splice(i, 1); }
      else if (dst.slice(0, 2) === 's:') placer(S.choisis, t, +dst.slice(2), NB_T);
      rendreThemes();
      annoncer(S.choisis.length + ' thèmes choisis sur ' + NB_T + '.');
    });

    el.themes.addEventListener('click', function (ev) {
      var b = ev.target.closest('button');
      if (!b) return;
      var t = b.getAttribute('data-t');
      if (t) {
        var i = S.choisis.indexOf(t);
        if (i >= 0) S.choisis.splice(i, 1);
        else if (S.choisis.length < NB_T) S.choisis.push(t);
        else { annoncer('Vous avez déjà choisi 5 thèmes. Retirez-en un pour en changer.'); return; }
        rendreThemes();
        var nb = el.themes.querySelector('[data-t="' + t + '"]');
        if (nb) nb.focus();
        return;
      }
      var act = b.getAttribute('data-act');
      if (act === 'accueil') montrer('accueil', 'h1');
      if (act === 'go' && S.choisis.length === NB_T) {
        Object.keys(S.manches).forEach(function (k) { if (S.choisis.indexOf(k) < 0) delete S.manches[k]; });
        S.etape = 0;
        if (!S.suivi) {
          S.suivi = true;
          S.choisis.forEach(function (t, i) { suivre('quiz-theme', {theme: nomTheme[t], rang: i + 1}); });
        }
        rendreJeu();
        montrer('jeu', 'h2');
      }
    });

    /* ---- écran d'un thème ---- */
    function manche(t) {
      if (!S.manches[t]) S.manches[t] = {ecran: tirerEcran(parTheme[t], {max: NB_E}), choix: [], vus: []};
      return S.manches[t];
    }

    function rendreJeu() {
      var t = S.choisis[S.etape], m = manche(t);
      var prog = S.choisis.map(function (x, i) {
        return '<i class="' + (i < S.etape ? 'ok' : i === S.etape ? 'now' : '') + '"></i>';
      }).join('');
      var items = m.ecran.map(function (p) {
        var r = m.choix.indexOf(p.id);
        return '<li><button type="button" class="qz-prop' + (r >= 0 ? ' is-on' : '') + '" data-drag="p:' + esc(p.id) + '" data-p="' + esc(p.id) + '" aria-pressed="' + (r >= 0) + '">' +
          '<span class="qz-rang" aria-hidden="true">' + (r >= 0 ? r + 1 : '') + '</span>' +
          '<span class="qz-ptxt">' + esc(p.x) + '</span>' +
          (r >= 0 ? '<span class="qz-vh"> (choix n° ' + (r + 1) + ')</span>' : '') + '</button></li>';
      }).join('');
      var podium = '';
      for (var k = 0; k < NB_C; k++) {
        var pid = m.choix[k], pp = pid ? m.ecran.filter(function (x) { return x.id === pid; })[0] : null;
        podium += pp ?
          '<li class="qz-pod is-on" data-i="' + k + '" data-drag="r:' + k + '" data-drop="r:' + k + '"><span class="qz-poign" aria-hidden="true">' + ICO_POIGNEE + '</span>' +
            '<span class="qz-rang">' + (k + 1) + '</span><span class="qz-podtxt">' + esc(pp.x) + '</span>' +
            '<span class="qz-podbtns">' +
              '<button type="button" class="qz-mini" data-mv="-1" data-i="' + k + '"' + (k === 0 ? ' disabled' : '') + ' aria-label="Monter au rang ' + k + '">' + ICO_HAUT + '</button>' +
              '<button type="button" class="qz-mini" data-mv="1" data-i="' + k + '"' + (k === m.choix.length - 1 ? ' disabled' : '') + ' aria-label="Descendre au rang ' + (k + 2) + '">' + ICO_BAS + '</button>' +
            '</span></li>' :
          '<li class="qz-pod is-vide" data-drop="r:' + k + '"><span class="qz-rang">' + (k + 1) + '</span><span class="qz-podtxt">' + BAREME[k] + ' point' + (BAREME[k] > 1 ? 's' : '') + '</span></li>';
      }
      var slots = '';
      for (var i = 0; i < NB_C; i++) slots += '<i class="' + (i < m.choix.length ? 'ok' : '') + '">' + (i + 1) + '</i>';
      var dernier = S.etape === S.choisis.length - 1;
      el.jeu.innerHTML =
        '<div class="qz-prog" aria-hidden="true">' + prog + '</div>' +
        '<div class="qz-tete"><span class="qz-etape">Thème ' + (S.etape + 1) + ' sur ' + S.choisis.length + '</span></div>' +
        '<h2 id="qz-jeu-titre" class="qz-titre-theme" tabindex="-1">' + icone(t) + '<span>' + esc(nomTheme[t]) + '</span></h2>' +
        '<p class="qz-sous">Choisissez vos 3 propositions préférées</p>' +
        '<div class="qz-podium"><p class="qz-podtit">Votre podium</p><ol class="qz-pods">' + podium + '</ol></div>' +
        '<p class="qz-autres"><button type="button" class="qz-lien" data-act="autres">' + ICO_MELANGE + 'Autres propositions</button></p>' +
        '<ul class="qz-props" role="list" data-drop="liste">' + items + '</ul>' +
        '<div class="qz-barre">' +
          '<button type="button" class="qz-btn qz-btn-ghost" data-act="retour">Retour</button>' +
          '<span class="qz-slots" aria-hidden="true">' + slots + '</span>' +
          '<span class="qz-vh" aria-live="polite">' + m.choix.length + ' sur 3 choisies</span>' +
          '<button type="button" class="qz-btn" data-act="suivant"' + (m.choix.length === NB_C ? '' : ' disabled') + '>' +
            (dernier ? 'Mon résultat' : 'Suivant') + '</button>' +
        '</div>';
    }

    function deplacer(m, i0, i1) {
      if (i1 < 0 || i1 >= m.choix.length || i0 === i1) return;
      var x = m.choix.splice(i0, 1)[0];
      m.choix.splice(i1, 0, x);
      rendreJeu();
      annoncer('Ordre modifié : ' + m.choix.length + ' propositions classées.');
    }


    activerGlisser(el.jeu, function (src, dst) {
      var m = manche(S.choisis[S.etape]);
      var id = src.slice(0, 2) === 'p:' ? src.slice(2) : m.choix[+src.slice(2)];
      if (!id) return;
      if (dst === 'liste') { var i = m.choix.indexOf(id); if (i >= 0) m.choix.splice(i, 1); }
      else if (dst.slice(0, 2) === 'r:') placer(m.choix, id, +dst.slice(2), NB_C);
      rendreJeu();
      annoncer(m.choix.length + ' sur 3 choisies.');
    });

    el.jeu.addEventListener('click', function (ev) {
      var b = ev.target.closest('button');
      if (!b || b.disabled) return;
      var t = S.choisis[S.etape], m = manche(t);
      var mv = b.getAttribute('data-mv');
      if (mv) {
        var i0 = +b.getAttribute('data-i'), i1 = i0 + (+mv);
        deplacer(m, i0, i1);
        var nb2 = el.jeu.querySelector('[data-mv="' + mv + '"][data-i="' + i1 + '"]') || el.jeu.querySelector('.qz-pod[data-i="' + i1 + '"] .qz-mini:not([disabled])');
        if (nb2) nb2.focus();
        return;
      }
      var id = b.getAttribute('data-p');
      if (id) {
        var i = m.choix.indexOf(id);
        if (i >= 0) m.choix.splice(i, 1);
        else if (m.choix.length < NB_C) m.choix.push(id);
        else { annoncer('Vous avez déjà choisi 3 propositions. Touchez-en une pour la retirer.'); return; }
        rendreJeu();
        var nb = el.jeu.querySelector('[data-p="' + id.replace(/"/g, '') + '"]');
        if (nb) nb.focus();
        if (m.choix.length === NB_C) annoncer('Trois propositions choisies. Vous pouvez passer à la suite.');
        return;
      }
      var act = b.getAttribute('data-act');
      if (act === 'autres') {
        m.vus = m.vus.concat(m.ecran.map(function (p) { return p.id; }));
        var restant = parTheme[t].filter(function (p) { return m.vus.indexOf(p.id) < 0; }).length;
        if (!restant) m.vus = m.ecran.map(function (p) { return p.id; });   // tout vu : on évite seulement l'écran courant
        m.ecran = tirerEcran(parTheme[t], {max: NB_E, eviter: m.vus});
        m.choix = [];
        rendreJeu();
        var liste = el.jeu.querySelector('.qz-props');
        if (liste && !reduit) { liste.classList.add('is-new'); }
        el.jeu.querySelector('[data-act="autres"]').focus();
        annoncer('Nouvelles propositions affichées.');
      } else if (act === 'retour') {
        if (S.etape === 0) { rendreThemes(); montrer('themes', 'h2'); }
        else { S.etape--; rendreJeu(); montrer('jeu', 'h2'); }
      } else if (act === 'suivant' && m.choix.length === NB_C) {
        if (S.etape < S.choisis.length - 1) { S.etape++; rendreJeu(); montrer('jeu', 'h2'); }
        else { rendreResultat(); montrer('resultat', 'h2'); }
      }
    });

    /* ---- résultat ---- */
    function rendreResultat() {
      var manches = S.choisis.map(function (t) {
        var m = S.manches[t];
        return {theme: t, montres: m.ecran.map(function (p) { return p.id; }), classement: m.choix.slice()};
      });
      var scores = calculerScores(manches, parId);
      var cle = function (c) { return D.cands[c] ? D.cands[c].tri : c; };
      var tous = classer(scores, cle);
      var marques = tous.filter(function (r) { return r.points > 0; });
      var max = NB_T * BAREME.reduce(function (a, b) { return a + b; }, 0);
      var top = marques[0], c = D.cands[top.id];
      var exaequo = marques.filter(function (r) { return r !== top && r.points === top.points; });
      suivre('quiz-resultat', {candidat: c.nom, egalite: exaequo.length ? 'oui' : 'non'});
      manches.forEach(function (m) {
        m.classement.forEach(function (id, rang) {
          suivre('quiz-choix', {theme: nomTheme[m.theme], proposition: id, rang: rang + 1,
            candidats: porteursDe(parId[id]).join(' ')});
        });
      });

      var note = '';
      if (exaequo.length) {
        note = '<p class="qz-exaequo">À égalité avec ' + exaequo.map(function (r) { return esc(D.cands[r.id].nom); }).join(', ') + '.</p>';
      }
      var credit = c.credit ? '<p class="qz-credit">Photo&nbsp;: ' + esc(c.credit.auteur) + ', ' + esc(c.credit.licence) +
        (c.credit.url ? ', <a href="' + esc(c.credit.url) + '" target="_blank" rel="noopener">Wikimedia Commons</a>' : '') + '</p>' :
        '<p class="qz-credit">Pas de portrait libre disponible.</p>';

      var barres = marques.map(function (r, i) {
        var cc = D.cands[r.id];
        return '<li class="qz-bar' + (i === 0 ? ' is-top' : '') + '">' + portrait(cc, 'qz-ava') +
          '<span class="qz-bnom">' + esc(cc.nom) + '</span>' +
          '<span class="qz-bpiste"><i style="--w:' + Math.max(4, Math.round(r.points / top.points * 100)) + '%"></i></span>' +
          '<b class="qz-bpts">' + r.points + '<small> pt' + (r.points > 1 ? 's' : '') + '</small></b></li>';
      }).join('');
      var autres = Object.keys(D.cands).length - marques.length;

      var rev = manches.map(function (m) {
        var lis = m.classement.map(function (id, rang) {
          var p = parId[id];
          var qui = p.p.map(function (po) {
            var cc = D.cands[po.c];
            return '<li>' + portrait(cc, 'qz-ava qz-ava-s') + '<span class="qz-qui">' + esc(cc.nom) + '</span>' +
              '<a class="qz-src" href="' + esc(po.u) + '" target="_blank" rel="noopener">Source' + (po.o ? '' : ' (presse)') + ICO_EXT +
              '<span class="qz-vh"> (nouvel onglet)</span></a></li>';
          }).join('');
          return '<li class="qz-rev"><span class="qz-rang" aria-label="Choix n° ' + (rang + 1) + '">' + (rang + 1) + '</span>' +
            '<div><p class="qz-ptexte">' + esc(p.x) + ' <span class="qz-gain">+' + BAREME[rang] + '</span></p>' +
            '<ul class="qz-porteurs">' + qui + '</ul></div></li>';
        }).join('');
        return '<section class="qz-revt"><h4><span class="qz-chip">' + icone(m.theme) + esc(nomTheme[m.theme]) + '</span></h4>' +
          '<ol class="qz-revs">' + lis + '</ol></section>';
      }).join('');

      el.resultat.innerHTML =
        '<div class="qz-match">' +
          '<div class="qz-match-txt">' +
            '<p class="qz-match-sur">Vous êtes le plus proche de</p>' +
            '<h2 id="qz-res-titre" tabindex="-1">' + esc(c.nom) + '</h2>' +
            '<p class="qz-score"><b>' + top.points + '</b><span>points sur ' + max + '</span></p>' +
            note +
          '</div>' +
          blocPartage(top.id, c.nom) +
          credit +
        '</div>' +
        '<section class="qz-carte"><h3>Votre classement</h3><ol class="qz-bars">' + barres + '</ol>' +
          (autres > 0 ? '<p class="qz-discret">Les autres candidats n\'ont obtenu aucun point.</p>' : '') + '</section>' +
        '<section class="qz-carte"><h3>Vos 15 propositions</h3>' +
          '<p class="qz-sous">Et les candidats qui les portent.</p>' + rev + '</section>' +
        '<div class="qz-fin">' +
          '<button type="button" class="qz-btn qz-btn-grand" data-act="rejouer">Rejouer</button>' +
          '<a class="qz-btn qz-btn-ghost qz-btn-grand" href="propositions.html">Voir toutes les propositions</a>' +
        '</div>' +
        '<p class="qz-prive">' + ICO_CADENAS + '<span>Calculé sur votre appareil. Seuls vos thèmes et ce résultat sont comptés, anonymement. ' +
          '<a href="methode.html">Comment ça marche&nbsp;?</a></span></p>';
      annoncer('Résultat : vous êtes le plus proche de ' + c.nom + ', avec ' + top.points + ' points sur ' + max + '.');
    }

    el.resultat.addEventListener('click', function (ev) {
      var p = ev.target.closest('button[data-act="partager"]');
      if (p) { partager(p); return; }
      var r = ev.target.closest('a[data-canal]');
      if (r) {
        var pb = el.resultat.querySelector('[data-act="partager"]');
        suivre('quiz-partage', {candidat: pb ? pb.getAttribute('data-nom') : '', canal: r.getAttribute('data-canal')});
        return;
      }
      var b = ev.target.closest('button[data-act="rejouer"]');
      if (!b) return;
      nouvellePartie();
      rendreThemes();
      montrer('themes', 'h2');
    });

    /* Arrivée par un résultat partagé (quiz/?r=<id>) : on le rappelle au-dessus du titre. */
    var recu = new URLSearchParams(location.search).get('r');
    if (recu && D.cands[recu]) {
      var hero = el.accueil.querySelector('.qz-hero'), ami = doc.createElement('p');
      ami.className = 'qz-ami';
      ami.innerHTML = portrait(D.cands[recu], 'qz-ava') + '<span>On vous a partagé ce résultat\u00a0: <b>' +
        esc(D.cands[recu].nom) + '</b>. Et vous, de qui êtes-vous le plus proche\u00a0?</span>';
      hero.insertBefore(ami, hero.firstChild);
      suivre('quiz-lien-partage', {candidat: D.cands[recu].nom});
    }

    var go = doc.getElementById('qz-commencer');
    go.disabled = false;
    go.addEventListener('click', function () { rendreThemes(); montrer('themes', 'h2'); });
  }

  return {
    BAREME: BAREME, melanger: melanger, porteursDe: porteursDe, ordreThemes: ordreThemes,
    tirerEcran: tirerEcran, calculerScores: calculerScores, classer: classer,
    caricature: caricature, demarrer: demarrer
  };
}));
