// Het beeld met kaders en maskers, en het tekenen van een nieuw masker.
import { $ } from "./dom.js";
import { haal, persoonNaam } from "./api.js";

const KLEUREN = { PERSOON: "#2fbf71", KENTEKEN: "#e0a53b", voertuig: "#4aa3df", masker: "#c14ae0" };
// Een muisbeweging kleiner dan dit (in schermpixels) is een klik, geen sleepbeweging
const KLIK = 4;
const MAX_BREEDTE = 1920;
// Hoogste deel van de schermhoogte dat het beeld inneemt
const MAX_HOOGTE = 0.72;

export class Beeld {
  // video: de info van de server; bij een kleine klik wordt `opKlik(id)` aangeroepen, na het
  // tekenen van een vorm `opGetekend(vorm, punten)` (punten in beeldpixels)
  constructor({ opKlik, opGetekend }) {
    this.doek = $("doek");
    this.opKlik = opKlik;
    this.opGetekend = opGetekend;
    this.video = null;
    this.gekozen = null;
    this.tekenvorm = null;
    this._namen = {};
    this._soorten = {};
    this._laatste = 0;
    this._volgorde = 0;
    this._sleep = null;
    window.addEventListener("resize", () => this.pas());
    this.doek.addEventListener("pointerdown", (e) => this._begin(e));
    this.doek.addEventListener("pointermove", (e) => this._beweeg(e));
    this.doek.addEventListener("pointerup", (e) => this._einde(e));
  }

  // De info van de server over de geopende video: afmetingen, en per persoon naam en soort
  zetVideo(video) {
    this.video = video;
    this.pas();
    this._namen = Object.fromEntries(video.personen.map((p) => [p.id, persoonNaam(p)]));
    this._soorten = Object.fromEntries(video.personen.map((p) => [p.id, p.soort]));
  }

  // Het beeld zo groot als er ruimte is, met behoud van de verhouding en niet hoger dan het scherm
  pas() {
    if (!this.video) return;
    const verhouding = this.video.breedte / this.video.hoogte;
    const ruimte = this.doek.parentElement.clientWidth;
    this.doek.style.width = `${Math.min(ruimte, window.innerHeight * MAX_HOOGTE * verhouding)}px`;
  }

  zetTekenvorm(vorm) {
    this.tekenvorm = vorm;
    this.doek.classList.toggle("tekenen", Boolean(vorm));
  }

  // Toont frame `nummer`; een oudere aanvraag die later binnenkomt wordt genegeerd
  async toon(nummer, geblurd) {
    const volgorde = ++this._volgorde;
    const breedte = Math.min(Math.round(this.doek.clientWidth * devicePixelRatio) || MAX_BREEDTE, MAX_BREEDTE);
    const plaatje = new Image();
    const geladen = new Promise((klaar, mis) => Object.assign(plaatje, { onload: klaar, onerror: mis }));
    plaatje.src = `/api/video/frame/${nummer}.jpg?breedte=${breedte}&blur=${geblurd ? 1 : 0}`;
    const [kaders] = await Promise.all([haal(`/api/video/frame/${nummer}/kaders`), geladen]);
    if (volgorde !== this._volgorde) return false;
    this._laatste = nummer;
    this._plaatje = plaatje;
    this._kaders = kaders;
    this._teken();
    return true;
  }

  opnieuw(geblurd) {
    return this.toon(this._laatste, geblurd);
  }

  _teken() {
    const { doek, _plaatje: plaatje } = this;
    doek.width = plaatje.naturalWidth;
    doek.height = plaatje.naturalHeight;
    const context = doek.getContext("2d");
    context.drawImage(plaatje, 0, 0);
    // Kaderpunten staan in pixels van de video; het plaatje kan kleiner zijn
    const schaal = plaatje.naturalWidth / this.video.breedte;
    this._lijn = Math.max(2, doek.width / 400);
    context.lineWidth = this._lijn;
    context.font = `${Math.max(12, doek.width / 70)}px system-ui, sans-serif`;
    for (const p of this._kaders.personen) this._kader(context, p, schaal);
    this._kaders.maskers.forEach((m) => this._masker(context, m, schaal));
  }

  _kader(context, persoon, schaal) {
    const [x1, y1, x2, y2] = persoon.box.map((v) => v * schaal);
    const gekozen = persoon.id === this.gekozen;
    context.strokeStyle = KLEUREN[this._soorten[persoon.id]] ?? KLEUREN.voertuig;
    context.lineWidth = this._lijn * (gekozen ? 2 : 1);
    context.strokeRect(x1, y1, x2 - x1, y2 - y1);
    this._label(context, this._namen[persoon.id] ?? "", x1, y1, context.strokeStyle);
  }

  _masker(context, masker, schaal) {
    const punten = masker.punten.map(([x, y]) => [x * schaal, y * schaal]);
    context.strokeStyle = KLEUREN.masker;
    context.setLineDash([8, 5]);
    context.beginPath();
    pad(context, masker.vorm, punten);
    context.stroke();
    context.setLineDash([]);
  }

  _label(context, tekst, x, y, kleur) {
    if (!tekst) return;
    const breedte = context.measureText(tekst).width + 8;
    const hoogte = parseInt(context.font, 10) + 6;
    context.fillStyle = kleur;
    context.fillRect(x, Math.max(0, y - hoogte), breedte, hoogte);
    context.fillStyle = "#000";
    context.fillText(tekst, x + 4, Math.max(0, y - hoogte) + hoogte - 6);
  }

  // Muispositie in pixels van de video
  _punt(gebeurtenis) {
    const vak = this.doek.getBoundingClientRect();
    return [
      ((gebeurtenis.clientX - vak.left) / vak.width) * this.video.breedte,
      ((gebeurtenis.clientY - vak.top) / vak.height) * this.video.hoogte,
    ];
  }

  _begin(e) {
    this.doek.setPointerCapture(e.pointerId);
    this._sleep = { van: this._punt(e), tot: this._punt(e), scherm: [e.clientX, e.clientY] };
  }

  _beweeg(e) {
    if (!this._sleep) return;
    this._sleep.tot = this._punt(e);
    if (this.tekenvorm) {
      this._teken();
      const schaal = this._plaatje.naturalWidth / this.video.breedte;
      const context = this.doek.getContext("2d");
      context.strokeStyle = KLEUREN.masker;
      context.beginPath();
      pad(context, this.tekenvorm, hoeken(this._sleep).map(([x, y]) => [x * schaal, y * schaal]));
      context.stroke();
    }
  }

  _einde(e) {
    if (!this._sleep) return;
    const { van, tot, scherm } = this._sleep;
    this._sleep = null;
    const verplaatst = Math.hypot(e.clientX - scherm[0], e.clientY - scherm[1]);
    if (this.tekenvorm && verplaatst >= KLIK) {
      this.opGetekend(this.tekenvorm, hoeken({ van, tot }));
    } else if (!this.tekenvorm && verplaatst < KLIK) {
      this.opKlik(this._persoonOp(van));
    }
  }

  // Het kleinste kader waarin dit punt valt (een persoon voor een auto), of null
  _persoonOp([x, y]) {
    const treffers = this._kaders.personen.filter(({ box: [x1, y1, x2, y2] }) => x >= x1 && x <= x2 && y >= y1 && y <= y2);
    const oppervlak = ({ box: [x1, y1, x2, y2] }) => (x2 - x1) * (y2 - y1);
    return treffers.sort((a, b) => oppervlak(a) - oppervlak(b))[0]?.id ?? null;
  }
}

// De twee hoekpunten van een sleepbeweging, links-boven en rechts-onder
const hoeken = ({ van, tot }) => [
  [Math.min(van[0], tot[0]), Math.min(van[1], tot[1])],
  [Math.max(van[0], tot[0]), Math.max(van[1], tot[1])],
];

// Zet de omtrek van een vorm op het huidige pad
function pad(context, vorm, punten) {
  const [[x1, y1], [x2, y2]] = punten;
  if (vorm === "ellips") context.ellipse((x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2, (y2 - y1) / 2, 0, 0, 2 * Math.PI);
  else if (vorm === "rechthoek") context.rect(x1, y1, x2 - x1, y2 - y1);
  else punten.forEach(([x, y], i) => (i ? context.lineTo(x, y) : context.moveTo(x, y)));
}
