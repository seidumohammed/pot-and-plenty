// Copies the ingredients on show, one on each line. If the browser
// refuses, it shows the same text, selected and ready to copy by hand.
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const said = document.getElementById("copied");
  const box = document.getElementById("copy-text");
  try {
    await navigator.clipboard.writeText(button.dataset.copy);
    box.hidden = true;
    said.textContent = "Copied.";
  } catch {
    box.hidden = false;
    box.value = button.dataset.copy;
    box.select();
    said.textContent = "Your browser did not allow copying. Copy the text below.";
  }
});
