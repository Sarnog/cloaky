// De lijsten in het zijpaneel: invoer, uitvoer, personen en maskers.
import { $, el, vul } from "./dom.js";
import { gedeeld, lijstVan, persoonNaam, t, tijd } from "./api.js";

const EENHEDEN = ["kB", "MB", "GB"];
function grootte(bytes) {
  let waarde = bytes / 1024;
  let n = 0;
  for (; waarde >= 1024 && n < EENHEDEN.length - 1; n++) waarde /= 1024;
  return `${waarde.toFixed(n ? 1 : 0)} ${EENHEDEN[n]}`;
}

// Een knop of keuzelijst met tekst; `bij` wordt aangeroepen bij klikken of wijzigen
const knop = (tekst, bij, extra = {}) => el("button", { type: "button", textContent: tekst, onclick: bij, ...extra });

export function toonInvoer(bestanden, geopend, { open, verwijder }) {
  vul(
    $("invoer"),
    bestanden.map((b) =>
      el("li", { className: b.naam === geopend ? "gekozen" : "" },
        el("span", { className: "chip" }),
        el("span", { textContent: `${b.map ? "📁 " : ""}${b.naam} · ${grootte(b.grootte)}` }),
        el("span", { className: "rij" }, knop(t("openen"), () => open(b.naam)), knop("✕", () => verwijder(b.naam), { title: t("verwijderen") })),
      )),
    t("geen_video"),
  );
}

export function toonUitvoer(bestanden, { verwijder }) {
  vul(
    $("uitvoer"),
    bestanden.map((b) =>
      el("li", {},
        el("span", { className: "chip" }),
        el("a", { href: `/api/uitvoer/${encodeURIComponent(b.naam)}`, textContent: `${b.map ? "📁 " : ""}${b.naam} · ${grootte(b.grootte)}`, title: t("downloaden") }),
        knop("✕", () => verwijder(b.naam), { title: t("verwijderen") }),
      )),
    t("geen_uitvoer"),
  );
}

// Eén rij per persoon: naam, blurmodus, een knop om de blur vanaf dit frame om te zetten, en een
// spoor met het stuk video waarin die in beeld is. Gekozen personen (ook die in het beeld) zijn gemarkeerd.
export function toonPersonen(video, selectie, { kies, spring, wijzig, wissel }) {
  const modi = ["", "persoon", "gezicht", "geen"];
  const naamVan = (m) => (m ? t(`modus_${m}`) : t("modus_standaard"));
  vul(
    $("personen"),
    video.personen.map((p) => {
      const keuze = el("select", { onchange: () => wijzig({ afwijkend: { [p.id]: keuze.value } }) }, ...modi.map((m) => el("option", { value: m, textContent: naamVan(m), selected: m === p.modus })));
      const naam = el("input", { type: "text", value: persoonNaam(p), onchange: () => wijzig({ namen: { [p.id]: naam.value } }) });
      const spoor = el("div", { className: "spoor breed", title: `${tijd(p.van / video.fps)} – ${tijd(p.tot / video.fps)}`, onclick: () => spring(p.van) },
        ...p.stukken.map(([van, tot]) => el("span", { style: `left:${(van / video.aantal) * 100}%;width:${Math.max(0.5, ((tot - van + 1) / video.aantal) * 100)}%` })));
      const wisselknop = knop("⇄", () => wissel(p.id), { title: t("wissel_tip"), className: "klein", ariaLabel: t("wissel_hier") });
      return el("li", { className: selectie.has(p.id) ? "gekozen" : "", onclick: (e) => e.target.closest("input, select, button") || kies(p.id, e.ctrlKey || e.shiftKey) },
        el("span", { className: `chip ${p.soort}` }), naam, el("span", { className: "rij" }, keuze, wisselknop), spoor);
    }),
    t("geen_personen"),
  );
}

// Eén rij per masker: kiezen, naam, blurren of scherp houden, begin en einde op het huidige frame,
// een sleutelframe op dit frame, automatisch volgen en verwijderen
export function toonMaskers(video, gekozen, { kies, wijzig, bereik, sleutel, volg, verwijder }) {
  vul(
    $("maskers"),
    video.maskers.map((m, n) => {
      const naam = el("input", { type: "text", value: m.naam || t("masker_naam", { nr: n + 1 }), onchange: () => wijzig(n, { naam: naam.value }) });
      const blurren = el("input", { type: "checkbox", checked: m.blurren, onchange: () => wijzig(n, { blurren: blurren.checked }) });
      return el("li", { className: n === gekozen ? "gekozen" : "", onclick: (e) => e.target.closest("input, button") || kies(n) },
        el("span", { className: "chip masker" }), naam, knop("✕", () => verwijder(n), { title: t("verwijderen") }),
        el("label", { className: "vink breed" }, blurren, el("span", { textContent: t("masker_blurren") })),
        el("span", { className: "hulp breed", textContent: `${m.vorm} · ${tijd(m.van / video.fps)} – ${tijd(m.tot / video.fps)} · ${t("masker_sleutels", { n: Object.keys(m.sleutels).length })}` }),
        el("span", { className: "rij breed" },
          knop(t("masker_begint"), () => bereik(n, true)),
          knop(t("masker_eindigt"), () => bereik(n, false))),
        el("span", { className: "rij breed" },
          knop(t("masker_sleutel"), () => sleutel(n)),
          knop(t("masker_volg"), () => volg(n), { className: "hoofd" })));
    }),
    "",
  );
}

// Een keuzelijst vullen uit [tekst, waarde]-paren; `gekozen` is de waarde die erbij hoort
export function vulKeuze(select, paren, gekozen) {
  select.replaceChildren(...paren.map(([tekst, waarde]) => el("option", { value: waarde ?? "", textContent: tekst, selected: (waarde ?? "") === (gekozen ?? "") })));
}

// De vinkjes voor de soorten die ook gezocht worden (kentekens, voertuigen)
export function bouwSoorten(aan, bij) {
  $("soorten").replaceChildren(
    ...Object.keys(lijstVan("soort_keuze")).map((soort) => {
      const vink = el("input", { type: "checkbox", value: soort, checked: aan.includes(soort), onchange: bij });
      return el("label", { className: "vink" }, vink, el("span", { textContent: gedeeld("soort_keuze", soort) }));
    }),
  );
}

// De keuzelijst met camera's van een Sense-export (✓ = er is werk aan); verborgen bij één video
export function toonCameras(video, kies) {
  $("camerakeuze").hidden = !video.cameras.length;
  $("camera").replaceChildren(
    ...video.cameras.map((c, n) => el("option", { value: n, selected: n === video.camera, textContent: `${c.geanalyseerd ? "✓ " : ""}${c.naam}` })),
  );
  $("camera").onchange = () => kies(Number($("camera").value));
}
