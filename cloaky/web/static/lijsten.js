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

// Eén rij per persoon: naam, blurmodus, en een spoor met het stuk video waarin die in beeld is
export function toonPersonen(video, gekozen, { kies, spring, wijzig }) {
  const modi = ["", "persoon", "gezicht", "geen"];
  const naamVan = (m) => (m ? t(`modus_${m}`) : t("modus_standaard"));
  vul(
    $("personen"),
    video.personen.map((p) => {
      const keuze = el("select", { onchange: () => wijzig({ afwijkend: { [p.id]: keuze.value } }) }, ...modi.map((m) => el("option", { value: m, textContent: naamVan(m), selected: m === p.modus })));
      const naam = el("input", { type: "text", value: persoonNaam(p), onchange: () => wijzig({ namen: { [p.id]: naam.value } }) });
      const spoor = el("div", { className: "spoor breed", title: `${tijd(p.van / video.fps)} – ${tijd(p.tot / video.fps)}`, onclick: () => spring(p.van) },
        el("span", { style: `left:${(p.van / video.aantal) * 100}%;width:${Math.max(0.5, ((p.tot - p.van) / video.aantal) * 100)}%` }));
      return el("li", { className: p.id === gekozen ? "gekozen" : "", onclick: (e) => e.target.closest("input, select") || kies(p.id) },
        el("span", { className: `chip ${p.soort}` }), naam, keuze, spoor);
    }),
    t("geen_personen"),
  );
}

// Eén rij per masker: naam, blurren of scherp houden, einde op het huidige frame, verwijderen
export function toonMaskers(video, { wijzig, eindeHier, verwijder }) {
  vul(
    $("maskers"),
    video.maskers.map((m, n) => {
      const naam = el("input", { type: "text", value: m.naam || t("masker_naam", { nr: n + 1 }), onchange: () => wijzig(n, { naam: naam.value }) });
      const blurren = el("input", { type: "checkbox", checked: m.blurren, onchange: () => wijzig(n, { blurren: blurren.checked }) });
      return el("li", {},
        el("span", { className: "chip masker" }), naam, knop("✕", () => verwijder(n), { title: t("verwijderen") }),
        el("label", { className: "vink breed" }, blurren, el("span", { textContent: t("masker_blurren") })),
        el("span", { className: "hulp breed", textContent: `${m.vorm} · ${tijd(m.van / video.fps)} – ${tijd(m.tot / video.fps)}` }),
        knop(t("masker_eindigt"), () => eindeHier(n), { className: "breed" }));
    }),
    "",
  );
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
