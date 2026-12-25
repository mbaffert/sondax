/* Formulaires d'alertes (pied de page et accueil) : envoi sans quitter la page (Brevo, sans leur
   script), et liens « #alertes » (défilement puis focus). */
(function () {
  function brancher(zone) {
    var form = zone.querySelector('form');
    var champ = form.elements.EMAIL;
    var case_ = form.elements.OPT_IN;
    var bouton = form.querySelector('button');
    var msg = form.querySelector('.al-msg');
    form.noValidate = true;   // sans JS, la validation native du navigateur reste active

    function erreur(texte, cible) {
      msg.textContent = texte;
      msg.hidden = false;
      if (cible) cible.focus();
    }

    function fini() {
      var p = document.createElement('p');
      p.className = 'al-ok';
      p.setAttribute('role', 'status');
      p.textContent = 'C’est noté, vous recevrez un mail à chaque nouveau sondage.';
      var intro = zone.querySelector('.al-intro');
      if (intro) intro.hidden = true;
      form.replaceWith(p);
    }

    // Même appel que le script de Brevo : POST en AJAX avec ?isAjax=1, réponse JSON.
    // Si la réponse n'est pas lisible (CORS), on renvoie en no-cors : le contact est créé, seule
    // la réponse reste opaque.
    function envoyer() {
      var url = form.action + (form.action.indexOf('?') < 0 ? '?' : '&') + 'isAjax=1';
      return fetch(url, { method: 'POST', body: new FormData(form) }).then(function (r) {
        return r.json().then(function (j) { return { ok: j && j.success !== false && r.ok, json: j }; },
                             function () { return { ok: r.ok, json: null }; });
      }, function () {
        return fetch(url, { method: 'POST', body: new FormData(form), mode: 'no-cors' })
          .then(function () { return { ok: true, json: null }; });
      });
    }

    form.addEventListener('submit', function (e) {
      e.preventDefault();
      msg.hidden = true;
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(champ.value.trim())) {
        return erreur('Adresse e-mail invalide.', champ);
      }
      if (!case_.checked) return erreur('Merci de cocher la case pour vous abonner.', case_);
      champ.value = champ.value.trim();
      bouton.disabled = true;
      envoyer().then(function (res) {
        if (res.ok) return fini();
        bouton.disabled = false;
        var e = res.json && res.json.errors && res.json.errors.EMAIL;
        // Sans motif sur l'adresse (blocage, quota, panne chez Brevo), ne pas accuser l'adresse
        if (typeof e === 'string' && e) return erreur(e, champ);
        erreur('Inscription impossible pour le moment, réessayez plus tard ou écrivez à contact@sondax.fr.');
      }, function () {
        bouton.disabled = false;
        erreur('Envoi impossible pour le moment, réessayez plus tard.');
      });
    });
  }

  document.querySelectorAll('[data-alertes]').forEach(brancher);

  // Liens « #alertes » : défilement fluide vers le pied de page, puis focus sans second saut.
  var pied = document.getElementById('alertes');
  var champPied = pied && pied.querySelector('input[type="email"]');
  document.addEventListener('click', function (e) {
    var a = e.target.closest && e.target.closest('a[href="#alertes"]');
    if (!a || !champPied || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    e.preventDefault();
    var reduit = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    var focus = function () { if (champPied.isConnected) champPied.focus({ preventScroll: true }); };
    pied.scrollIntoView({ behavior: reduit ? 'auto' : 'smooth', block: 'end' });
    if (history.replaceState) history.replaceState(null, '', '#alertes');
    if (reduit) return focus();
    if ('onscrollend' in window) {
      window.addEventListener('scrollend', focus, { once: true });
      setTimeout(focus, 1500);   // filet : pas de défilement à faire, donc pas de scrollend
    } else {
      var derniere = -1, t = setInterval(function () {
        if (window.scrollY === derniere) { clearInterval(t); focus(); }
        derniere = window.scrollY;
      }, 120);
    }
  });
})();
