// Signing out deletes what this phone kept, so warn about ticks that
// have not reached the site yet.
document.addEventListener("submit", (event) => {
  if (!event.target.matches("[data-sign-out]")) return;
  const waiting = Object.keys(localStorage)
    .filter((key) => key.startsWith("ticks:"))
    .flatMap((key) => JSON.parse(localStorage[key]))
    .filter((action) => !action.sent).length;
  if (waiting && !confirm("Some ticks on your shopping list have not been sent yet. Open the list first to send them, or they will be lost. Sign out anyway?")) {
    event.preventDefault();
  }
});
