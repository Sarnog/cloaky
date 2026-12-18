// Praat met de server en geeft teksten en tijden vorm.
import { $ } from "./dom.js";

let teksten = {};

export async function laadTeksten() {
  teksten = await haal("/api/teksten");
  for (const e of document.querySelectorAll("[data-t]")) e.textContent = t(e.dataset.t);
  for (const e of document.querySelectorAll("[data-tip]")) e.title = t(e.dataset.tip);
  return teksten;
}

// Een tekst op sleutel; {naam} in de tekst wordt vervangen door waarden.naam
export function t(sleutel, waarden = {}) {
  const tekst = teksten[sleutel] ?? sleutel;
  return typeof tekst === "string"
    ? tekst.replace(/\{(\w+)(?::[^}]*)?\}/g, (_, naam) => waarden[naam] ?? "")
    : tekst;
}

export const lijstVan = (groep) => teksten[groep];
export const gedeeld = (groep, sleutel) => teksten[groep]?.[sleutel] ?? sleutel;

// JSON ophalen of versturen; een fout van de server komt als Error met zijn eigen tekst terug
export async function haal(url, { methode = "GET", body } = {}) {
  let antwoord;
  try {
    antwoord = await fetch(url, {
      method: methode,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error(t("fout_netwerk"));
  }
  const inhoud = antwoord.status === 204 ? null : await antwoord.json().catch(() => null);
  if (!antwoord.ok) throw new Error(inhoud?.fout ?? `${antwoord.status}`);
  return inhoud;
}

// Seconden als u:mm:ss of m:ss
export function tijd(seconden) {
  const s = Math.floor(seconden);
  const mm = String(Math.floor(s / 60) % 60).padStart(s >= 3600 ? 2 : 1, "0");
  const ss = String(s % 60).padStart(2, "0");
  return s >= 3600 ? `${Math.floor(s / 3600)}:${mm}:${ss}` : `${mm}:${ss}`;
}

// Een melding boven de pagina; fouten blijven staan tot er iets nieuws komt
export function meld(tekst, fout = false) {
  const melding = $("melding");
  melding.textContent = tekst;
  melding.classList.toggle("fout", fout);
  melding.hidden = !tekst;
}
