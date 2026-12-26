// Demande une confirmation avant d'envoyer un formulaire portant data-confirmer="…"
document.querySelectorAll("form[data-confirmer]").forEach(function (f) {
  f.addEventListener("submit", function (e) {
    if (!window.confirm(f.dataset.confirmer)) e.preventDefault();
  });
});
