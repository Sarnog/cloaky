// Per persoon, kenteken of voertuig een balk met de stukken video waarin het in beeld is.
import { $ } from "./dom.js";

const RIJ = 10;
const MAX_HOOGTE = 140;
const KLEUR = { PERSOON: "--persoon", KENTEKEN: "--kenteken" };

export class Tijdlijn {
  constructor(spring) {
    this.doek = $("tijdlijn");
    this._video = null;
    this._basis = null;
    this._frame = 0;
    this._selectie = new Set();
    const ga = (e) => {
      const vak = this.doek.getBoundingClientRect();
      spring(Math.round(((e.clientX - vak.left) / vak.width) * (this._video.aantal - 1)));
    };
    this.doek.addEventListener("pointerdown", (e) => {
      this.doek.setPointerCapture(e.pointerId);
      ga(e);
    });
    this.doek.addEventListener("pointermove", (e) => this.doek.hasPointerCapture(e.pointerId) && ga(e));
  }

  // De video is nieuw of veranderd: de balken moeten opnieuw getekend
  zetVideo(video, selectie) {
    this._video = video;
    this._selectie = selectie;
    this.doek.hidden = !video.personen.length;
    const breedte = Math.max(300, this.doek.clientWidth);
    const hoogte = Math.min(MAX_HOOGTE, Math.max(1, video.personen.length) * RIJ);
    this.doek.width = breedte;
    this.doek.height = hoogte;
    // De balken zelf tekenen we één keer; daarna beweegt alleen de streep
    const basis = document.createElement("canvas");
    basis.width = breedte;
    basis.height = hoogte;
    const context = basis.getContext("2d");
    const rij = hoogte / Math.max(1, video.personen.length);
    const stijl = getComputedStyle(document.documentElement);
    video.personen.forEach((p, n) => {
      context.fillStyle = stijl.getPropertyValue(KLEUR[p.soort] ?? "--voertuig");
      context.globalAlpha = selectie.has(p.id) ? 1 : 0.65;
      for (const [van, tot] of p.stukken) {
        context.fillRect((van / video.aantal) * breedte, n * rij + 1, Math.max(2, ((tot - van + 1) / video.aantal) * breedte), Math.max(1, rij - 2));
      }
    });
    this._basis = basis;
    this.zetFrame(this._frame);
  }

  zetFrame(frame) {
    this._frame = frame;
    if (!this._basis) return;
    const context = this.doek.getContext("2d");
    context.clearRect(0, 0, this.doek.width, this.doek.height);
    context.drawImage(this._basis, 0, 0);
    context.fillStyle = getComputedStyle(document.documentElement).getPropertyValue("--tekst");
    context.fillRect((frame / this._video.aantal) * this.doek.width, 0, 2, this.doek.height);
  }
}
