// Het beeld met kaders en maskers: kiezen, tekenen en verslepen van maskers, in- en uitzoomen.
import { $ } from "./dom.js";
import { haal, persoonNaam } from "./api.js";
import { binnenVorm, handvatten, nieuwePunten, omtrek, raakt, verplaats } from "./vormen.js";

const KLEUREN = { PERSOON: "#2fbf71", KENTEKEN: "#e0a53b", voertuig: "#4aa3df", masker: "#c14ae0", gekozen: "#ffe14d" };
// Een muisbeweging kleiner dan dit (in schermpixels) is een klik, geen sleepbeweging
const KLIK = 4;
// Zo dicht (in schermpixels) bij een hoekpunt pak je het vast
const GREEP = 10;
const MAX_BREEDTE = 1920;
// Hoogste deel van de schermhoogte dat het beeld inneemt
const MAX_HOOGTE = 0.72;
const MAX_ZOOM = 16;

export class Beeld {
  // Terugroepen: opKlik(id, toevoegen), opKader(ids, toevoegen), opMasker(index), opGetekend(vorm,
  // punten), opMaskerPunten(index, punten) en opZoom() als het zoomen verandert
  constructor(terug) {
    this.doek = $("doek");
    this.vlak = $("vlak");
    this.terug = terug;
    this.video = null;
    this.selectie = new Set();
    this.masker = null;
    this.tekenvorm = null;
    this._namen = {};
    this._soorten = {};
    this._laatste = 0;
    this._volgorde = 0;
    this._actie = null;
    this._veelhoek = [];
    this._zoom = 1;
    this._schuif = [0, 0];
    window.addEventListener("resize", () => this.pas());
    this.doek.addEventListener("pointerdown", (e) => this._begin(e));
    this.doek.addEventListener("pointermove", (e) => this._beweeg(e));
    this.doek.addEventListener("pointerup", (e) => this._einde(e));
    this.doek.addEventListener("dblclick", () => this.sluitVeelhoek());
    this.doek.addEventListener("contextmenu", (e) => e.preventDefault());
    this.doek.addEventListener("wheel", (e) => this._wiel(e), { passive: false });
  }

  // De info van de server over de geopende video: afmetingen, en per persoon naam en soort
  zetVideo(video) {
    this.video = video;
    this.pas();
    this._namen = Object.fromEntries(video.personen.map((p) => [p.id, persoonNaam(p)]));
    this._soorten = Object.fromEntries(video.personen.map((p) => [p.id, p.soort]));
    if (this.masker !== null && this.masker >= video.maskers.length) this.masker = null;
  }

  // Het beeld zo groot als er ruimte is, met behoud van de verhouding en niet hoger dan het scherm
  pas() {
    if (!this.video) return;
    const verhouding = this.video.breedte / this.video.hoogte;
    const ruimte = this.vlak.parentElement.clientWidth;
    this.vlak.style.width = `${Math.min(ruimte, window.innerHeight * MAX_HOOGTE * verhouding)}px`;
    this._zetZoom(this._zoom, this._schuif);
  }

  zetTekenvorm(vorm) {
    this._veelhoek = [];
    this.tekenvorm = vorm;
    this.doek.classList.toggle("tekenen", Boolean(vorm));
    if (this._plaatje) this.herteken();
  }

  // --- zoomen ---

  zoom(factor) {
    const vak = this.vlak.getBoundingClientRect();
    this._zoomOm(factor, [vak.left + vak.width / 2, vak.top + vak.height / 2]);
  }

  herstelZoom() {
    this._zetZoom(1, [0, 0]);
  }

  // Zoomt zo dat het punt onder de muis (scherm) op zijn plek blijft
  _zoomOm(factor, [sx, sy]) {
    const nieuw = clamp(this._zoom * factor, 1, MAX_ZOOM);
    const vak = this.vlak.getBoundingClientRect();
    const [px, py] = [sx - vak.left, sy - vak.top];
    const verhouding = nieuw / this._zoom;
    this._zetZoom(nieuw, [px - (px - this._schuif[0]) * verhouding, py - (py - this._schuif[1]) * verhouding]);
  }

  // Het beeld blijft altijd het hele vlak bedekken
  _zetZoom(zoom, [x, y]) {
    const [breedte, hoogte] = [this.vlak.clientWidth, this.vlak.clientHeight];
    this._zoom = zoom;
    this._schuif = [clamp(x, breedte * (1 - zoom), 0), clamp(y, hoogte * (1 - zoom), 0)];
    this.doek.style.transform = `translate(${this._schuif[0]}px, ${this._schuif[1]}px) scale(${zoom})`;
    this.terug.opZoom?.(zoom);
  }

  _wiel(e) {
    e.preventDefault();
    this._zoomOm(Math.exp(-e.deltaY * 0.0015), [e.clientX, e.clientY]);
  }

  // --- tonen ---

  // Toont frame `nummer`; een oudere aanvraag die later binnenkomt wordt genegeerd
  async toon(nummer, geblurd) {
    const volgorde = ++this._volgorde;
    const breedte = Math.min(Math.round(this.vlak.clientWidth * devicePixelRatio * Math.sqrt(this._zoom)) || MAX_BREEDTE, MAX_BREEDTE);
    const plaatje = new Image();
    const geladen = new Promise((klaar, mis) => Object.assign(plaatje, { onload: klaar, onerror: mis }));
    plaatje.src = `/api/video/frame/${nummer}.jpg?breedte=${breedte}&blur=${geblurd ? 1 : 0}`;
    const [kaders] = await Promise.all([haal(`/api/video/frame/${nummer}/kaders`), geladen]);
    if (volgorde !== this._volgorde) return false;
    this._laatste = nummer;
    this._plaatje = plaatje;
    this._kaders = kaders;
    this.herteken();
    return true;
  }

  opnieuw(geblurd) {
    return this.toon(this._laatste, geblurd);
  }

  // De huidige hoekpunten van een masker in het getoonde frame, of null als het hier niet actief is
  maskerPunten(index) {
    return this._kaders?.maskers.find((m) => m.index === index)?.punten ?? null;
  }

  herteken() {
    const { doek, _plaatje: plaatje } = this;
    doek.width = plaatje.naturalWidth;
    doek.height = plaatje.naturalHeight;
    const context = doek.getContext("2d");
    context.drawImage(plaatje, 0, 0);
    // Kaderpunten staan in pixels van de video; het plaatje kan kleiner zijn
    this._schaal = plaatje.naturalWidth / this.video.breedte;
    this._lijn = Math.max(2, doek.width / 400) / Math.sqrt(this._zoom);
    context.lineWidth = this._lijn;
    context.font = `${Math.max(12, doek.width / 70) / Math.sqrt(this._zoom)}px system-ui, sans-serif`;
    for (const p of this._kaders.personen) this._kader(context, p);
    this._kaders.maskers.forEach((m) => this._masker(context, m));
    this._tekening(context);
  }

  _kader(context, persoon) {
    const [x1, y1, x2, y2] = persoon.box.map((v) => v * this._schaal);
    const gekozen = this.selectie.has(persoon.id);
    const kleur = KLEUREN[this._soorten[persoon.id]] ?? KLEUREN.voertuig;
    context.strokeStyle = gekozen ? KLEUREN.gekozen : kleur;
    context.lineWidth = this._lijn * (gekozen ? 3 : 1);
    context.strokeRect(x1, y1, x2 - x1, y2 - y1);
    this._label(context, this._namen[persoon.id] ?? "", x1, y1, gekozen ? KLEUREN.gekozen : kleur);
  }

  _masker(context, masker) {
    const gekozen = masker.index === this.masker;
    const punten = this._naarPlaatje(this._actiePunten(masker));
    context.strokeStyle = KLEUREN.masker;
    context.lineWidth = this._lijn * (gekozen ? 2 : 1);
    context.setLineDash(gekozen ? [] : [8, 5]);
    context.beginPath();
    omtrek(context, masker.vorm, punten);
    context.stroke();
    context.setLineDash([]);
    if (gekozen) for (const [x, y] of this._naarPlaatje(handvatten(masker.vorm, this._actiePunten(masker)))) {
      context.fillStyle = "#fff";
      context.fillRect(x - 4 * this._lijn, y - 4 * this._lijn, 8 * this._lijn, 8 * this._lijn);
      context.strokeRect(x - 4 * this._lijn, y - 4 * this._lijn, 8 * this._lijn, 8 * this._lijn);
    }
  }

  // Een masker dat net versleept wordt, tonen we op zijn nieuwe plek
  _actiePunten(masker) {
    return this._actie?.soort === "masker" && this._actie.index === masker.index ? this._actie.punten : masker.punten;
  }

  _naarPlaatje(punten) {
    return punten.map(([x, y]) => [x * this._schaal, y * this._schaal]);
  }

  // Wat er nu getekend wordt: een nieuwe vorm, een veelhoek onderweg of het kader van de selectie
  _tekening(context) {
    const actie = this._actie;
    context.strokeStyle = this.tekenvorm ? KLEUREN.masker : KLEUREN.gekozen;
    context.setLineDash([6, 4]);
    context.beginPath();
    if (actie?.soort === "kader") omtrek(context, this.tekenvorm ?? "rechthoek", this._naarPlaatje(hoeken(actie)));
    else if (this.tekenvorm === "veelhoek" && this._veelhoek.length) {
      const punten = [...this._veelhoek, ...(this._muis ? [this._muis] : [])];
      omtrek(context, "veelhoek", this._naarPlaatje(punten));
    }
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

  // --- muis ---

  // Muispositie in pixels van de video
  _punt(gebeurtenis) {
    const vak = this.doek.getBoundingClientRect();
    return [
      ((gebeurtenis.clientX - vak.left) / vak.width) * this.video.breedte,
      ((gebeurtenis.clientY - vak.top) / vak.height) * this.video.hoogte,
    ];
  }

  // Een afstand in schermpixels als afstand in videopixels
  _inVideo(pixels) {
    return (pixels / this.doek.getBoundingClientRect().width) * this.video.breedte;
  }

  _begin(e) {
    if (!this.video || !this._kaders) return;
    this.doek.focus();
    this.doek.setPointerCapture(e.pointerId);
    const punt = this._punt(e);
    const basis = { scherm: [e.clientX, e.clientY], van: punt, tot: punt, toevoegen: e.ctrlKey || e.shiftKey || e.metaKey };
    if (e.button !== 0) this._actie = { ...basis, soort: "pan", schuif: [...this._schuif] };
    else if (this.tekenvorm === "veelhoek") this._actie = { ...basis, soort: "veelhoek" };
    else if (this.tekenvorm) this._actie = { ...basis, soort: "kader" };
    else this._actie = this._grijp(basis) ?? { ...basis, soort: "kader" };
  }

  // Pakt het gekozen masker vast: aan een hoekpunt (vorm aanpassen) of van binnen (verplaatsen)
  _grijp(basis) {
    const masker = this._kaders.maskers.find((m) => m.index === this.masker);
    if (!masker) return null;
    const greep = this._inVideo(GREEP);
    const hoek = handvatten(masker.vorm, masker.punten).findIndex(([x, y]) => Math.hypot(x - basis.van[0], y - basis.van[1]) <= greep);
    if (hoek >= 0) return { ...basis, soort: "masker", index: masker.index, vorm: masker.vorm, hoek, oud: masker.punten, punten: masker.punten };
    if (binnenVorm(masker.vorm, masker.punten, basis.van)) return { ...basis, soort: "masker", index: masker.index, vorm: masker.vorm, hoek: null, oud: masker.punten, punten: masker.punten };
    return null;
  }

  _beweeg(e) {
    const actie = this._actie;
    this._muis = this._punt(e);
    if (!actie) return this.tekenvorm === "veelhoek" && this._veelhoek.length ? this.herteken() : undefined;
    actie.tot = this._muis;
    if (actie.soort === "pan") {
      this._zetZoom(this._zoom, [actie.schuif[0] + e.clientX - actie.scherm[0], actie.schuif[1] + e.clientY - actie.scherm[1]]);
    } else if (actie.soort === "masker") {
      actie.punten = actie.hoek === null
        ? verplaats(actie.oud, actie.tot[0] - actie.van[0], actie.tot[1] - actie.van[1])
        : nieuwePunten(actie.vorm, actie.oud, actie.hoek, actie.tot);
      this.herteken();
    } else if (actie.soort === "kader") this.herteken();
  }

  _einde(e) {
    const actie = this._actie;
    if (!actie) return;
    this._actie = null;
    const klik = Math.hypot(e.clientX - actie.scherm[0], e.clientY - actie.scherm[1]) < KLIK;
    if (actie.soort === "masker") {
      if (!klik) this.terug.opMaskerPunten(actie.index, actie.punten);
      else this.herteken();
    } else if (actie.soort === "veelhoek") {
      if (klik) this._veelhoekPunt(actie.van);
    } else if (actie.soort === "kader") {
      if (this.tekenvorm && !klik) this.terug.opGetekend(this.tekenvorm, hoeken(actie));
      else if (!this.tekenvorm) this._kies(actie, klik);
    }
    if (actie.soort !== "veelhoek" && this._plaatje) this.herteken();
  }

  // Een klik kiest het masker of de persoon eronder; een kader kiest alle personen die het raakt
  _kies(actie, klik) {
    if (!klik) {
      const [[x1, y1], [x2, y2]] = hoeken(actie);
      const ids = this._kaders.personen.filter(({ box: [a, b, c, d] }) => a <= x2 && c >= x1 && b <= y2 && d >= y1).map((p) => p.id);
      return this.terug.opKader(ids, actie.toevoegen);
    }
    const masker = this._kaders.maskers.find((m) => raakt(m.vorm, m.punten, actie.van, this._inVideo(GREEP)));
    if (masker && this._persoonOp(actie.van) === null) return this.terug.opMasker(masker.index);
    this.terug.opMasker(null);
    this.terug.opKlik(this._persoonOp(actie.van), actie.toevoegen);
  }

  // --- veelhoek ---

  // Een klik bij het eerste punt sluit de vorm, anders komt er een hoekpunt bij
  _veelhoekPunt(punt) {
    const eerste = this._veelhoek[0];
    if (eerste && this._veelhoek.length >= 3 && Math.hypot(punt[0] - eerste[0], punt[1] - eerste[1]) <= this._inVideo(GREEP)) return this.sluitVeelhoek();
    this._veelhoek.push(punt);
    this.herteken();
  }

  // Een dubbelklik telt eerst als twee klikken: dubbele punten achter elkaar halen we eruit
  sluitVeelhoek() {
    const marge = this._inVideo(KLIK);
    const punten = this._veelhoek.filter((p, i, alle) => !i || Math.hypot(p[0] - alle[i - 1][0], p[1] - alle[i - 1][1]) > marge);
    if (this.tekenvorm !== "veelhoek" || punten.length < 3) return;
    this._veelhoek = [];
    this.terug.opGetekend("veelhoek", punten);
  }

  stopTekenen() {
    this._veelhoek = [];
    this.zetTekenvorm(null);
  }

  // Het kleinste kader waarin dit punt valt (een persoon voor een auto), of null
  _persoonOp([x, y]) {
    const treffers = this._kaders.personen.filter(({ box: [x1, y1, x2, y2] }) => x >= x1 && x <= x2 && y >= y1 && y <= y2);
    const oppervlak = ({ box: [x1, y1, x2, y2] }) => (x2 - x1) * (y2 - y1);
    return treffers.sort((a, b) => oppervlak(a) - oppervlak(b))[0]?.id ?? null;
  }
}

const clamp = (waarde, min, max) => Math.min(max, Math.max(min, waarde));

// De twee hoekpunten van een sleepbeweging, links-boven en rechts-onder
const hoeken = ({ van, tot }) => [
  [Math.min(van[0], tot[0]), Math.min(van[1], tot[1])],
  [Math.max(van[0], tot[0]), Math.max(van[1], tot[1])],
];
