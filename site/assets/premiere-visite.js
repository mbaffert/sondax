/* Première visite : un événement Umami « premiere_visite », une seule fois par navigateur.
   Une marque (sondax_vu = "1") est posée dans localStorage une fois l'envoi passé ;
   rien d'autre n'est stocké. Si localStorage est inaccessible ou Umami bloqué,
   on n'envoie rien (ou on ne pose pas la marque). Aucun effet visible. */
(function () {
  try {
    var CLE = "sondax_vu";
    var ls = window.localStorage;

    // Vue : la marque est déjà là. localStorage doit aussi accepter l'écriture
    // (navigation privée de certains navigateurs : setItem échoue), sinon chaque
    // page vue serait comptée comme une première visite. Le test ne laisse rien.
    if (ls.getItem(CLE) !== null) return;
    ls.setItem(CLE, "1");
    ls.removeItem(CLE);

    var envoye = false; // jamais deux envois dans la même page, même si la pose de la marque échoue

    function essai() {
      try {
        if (envoye || ls.getItem(CLE) !== null) return true;
        if (window.umami && typeof window.umami.track === "function") {
          envoye = true;
          window.umami.track("premiere_visite");
          ls.setItem(CLE, "1");
          return true;
        }
      } catch (e) { /* mesure facultative */ }
      return false;
    }

    function derniereChance() { setTimeout(essai, 3000); }

    if (essai()) return;
    if (document.readyState === "complete") { derniereChance(); return; }
    window.addEventListener("load", function () { if (!essai()) derniereChance(); }, { once: true });
  } catch (e) { /* mesure facultative */ }
})();
