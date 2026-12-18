// De vensters: controle voor het exporteren, Over en sneltoetsen.
import { $, el } from "./dom.js";
import { gedeeld, haal, persoonNaam, t, tijd } from "./api.js";

// Zoveel twijfelgevallen tonen we; de rest staat in het rapport
const MAX_REGELS = 8;

const escape = (tekst) => String(tekst).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

// Wat er twijfelachtig is (kort, onzeker, ongeblurd) en welke camera's ongewijzigd worden
// meegekopieerd. `nakijken(twijfel)` en `doorgaan()` volgen op de keuze van de gebruiker.
export function toonControle(video, twijfels, { nakijken, doorgaan }) {
  const zonder = video.cameras.filter((c) => !c.geanalyseerd).map((c) => c.naam);
  const meer = video.cameras.length > 1;
  $("twijfels").replaceChildren(
    ...twijfels.slice(0, MAX_REGELS).map((x) =>
      el("li", { textContent: `${meer ? `${video.cameras[x.camera].naam}: ` : ""}${persoonNaam(x)} (${tijd(x.frame / video.fps)}, ${gedeeld("controle_reden", x.reden)})` })),
  );
  $("ongeanalyseerd").hidden = !zonder.length;
  $("ongeanalyseerd").textContent = zonder.length ? t("ongeanalyseerd", { namen: zonder.join("\n") }) : "";
  $("nakijken").hidden = !twijfels.length;
  $("nakijken").onclick = () => { $("controle").close(); nakijken(twijfels[0]); };
  $("toch").onclick = () => { $("controle").close(); doorgaan(); };
  $("controle").showModal();
}

// Versies en rekenapparaten van de server; de teksten komen uit de taalbestanden
export async function toonOver() {
  const info = await haal("/api/systeem");
  const waarden = { app: "Cloaky", versie: info.versie, broncode: info.broncode };
  $("over-tekst").innerHTML =
    t("over_tekst", waarden) +
    `<p>${escape(t("over_onderdelen", info))}</p>` +
    t("over_apparaten", { apparaten: info.apparaten.map(escape).join("<br>") });
  $("over").showModal();
}

export function toonHelp() {
  $("help-lijst").replaceChildren(...t("help_regels").flatMap(([toets, uitleg]) => [el("dt", { textContent: toets }), el("dd", { textContent: uitleg })]));
  $("help").showModal();
}
