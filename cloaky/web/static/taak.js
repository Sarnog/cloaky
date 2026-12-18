// Voortgang van de lopende analyse of export, en annuleren.
import { $ } from "./dom.js";
import { haal, meld, t } from "./api.js";

const PEILING_MS = 500;

// Volgt de taak tot hij klaar is en roept dan `klaar(taak)` aan (ook bij annuleren of mislukken)
export function volgTaak(klaar) {
  const balk = $("balk");
  const tekst = $("taaktekst");
  let timer = null;

  async function peil() {
    const taak = await haal("/api/taak").catch(() => null);
    if (taak?.status === "bezig") {
      $("taak").hidden = false;
      // Zolang er nog geen frame klaar is, laadt het model
      balk.max = taak.totaal || 1;
      balk.value = taak.gedaan;
      tekst.textContent = taak.gedaan ? t(`${taak.soort}_voortgang`, taak) : t("model_laden");
      timer = setTimeout(peil, PEILING_MS);
      return;
    }
    $("taak").hidden = true;
    timer = null;
    if (taak) klaar(taak);
  }

  $("annuleer").addEventListener("click", () => haal("/api/taak", { methode: "DELETE" }).catch((f) => meld(f.message, true)));
  return () => timer ?? peil();
}
