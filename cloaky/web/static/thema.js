// Licht of donker: automatisch volgens de browser, of een eigen keuze die de browser onthoudt.
import { $ } from "./dom.js";
import { t } from "./api.js";

const THEMA = ["auto", "licht", "donker"];

export function startThema() {
  const keuze = THEMA.includes(localStorage.getItem("thema")) ? localStorage.getItem("thema") : "auto";
  $("thema").replaceChildren(...THEMA.map((n) => Object.assign(document.createElement("option"), { value: n, selected: n === keuze, textContent: t(`thema_${n}`) })));
  zet(keuze);
  $("thema").addEventListener("change", () => {
    localStorage.setItem("thema", $("thema").value);
    zet($("thema").value);
  });
}

// Automatisch laat de stijl aan de browser; een eigen keuze staat als kenmerk op de pagina
function zet(keuze) {
  if (keuze === "auto") delete document.documentElement.dataset.thema;
  else document.documentElement.dataset.thema = keuze;
}
