// Demande une confirmation avant d'envoyer un formulaire, si le formulaire
// ou le bouton utilisé porte data-confirmer="…"
document.querySelectorAll("form").forEach(function (f) {
  f.addEventListener("submit", function (e) {
    var question = (e.submitter && e.submitter.dataset.confirmer) || f.dataset.confirmer;
    if (question && !window.confirm(question)) e.preventDefault();
  });
});
