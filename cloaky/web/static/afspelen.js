// Afspelen vooruit en achteruit op elke snelheid, stappen en springen naar gebeurtenissen.
import { $ } from "./dom.js";
import { t, tijd } from "./api.js";

// Zelfde schaal als de app: de schuif loopt in tienden van de normale snelheid, 0 is 1x vooruit
const MAX_SNELHEID = 160;

export class Afspeler {
  // `toon(frame)` laat een frame zien en geeft een belofte; `video()` geeft de info van de server
  constructor({ toon, video, bijFout }) {
    this.toon = toon;
    this.video = video;
    this.bijFout = bijFout;
    this.frame = 0;
    this._speelt = false;
    this._stap = 1;
    $("snelheid").max = MAX_SNELHEID;
    $("snelheid").min = -MAX_SNELHEID;
    $("snelheid").addEventListener("input", () => this._toonSnelheid());
    $("vorig").addEventListener("click", () => this.spring(this.frame - 1));
    $("volgend").addEventListener("click", () => this.spring(this.frame + 1));
    $("afspelen").addEventListener("click", () => this.wissel());
    $("schuif").addEventListener("input", () => this.spring(Number($("schuif").value)));
    $("normaal").addEventListener("click", () => this._zetSnelheid(10));
    $("normaal-terug").addEventListener("click", () => this._zetSnelheid(-10));
    this.stop();
    this._toonSnelheid();
  }

  get speelt() {
    return this._speelt;
  }

  // Vooruit (positief) of achteruit, en hoeveel keer de normale snelheid
  get factor() {
    const v = Number($("snelheid").value);
    return v === 0 ? 1 : v / 10;
  }

  // Nieuwe video: naar het begin, of naar de plek waar je was
  zet(frame) {
    const video = this.video();
    $("schuif").max = Math.max(0, video.aantal - 1);
    $("schuif").disabled = false;
    return this.spring(frame);
  }

  async spring(nummer) {
    const video = this.video();
    this.frame = Math.max(0, Math.min(nummer, video.aantal - 1));
    $("schuif").value = this.frame;
    $("tijd").textContent = `${tijd(this.frame / video.fps)} / ${tijd(video.aantal / video.fps)}`;
    return this.toon(this.frame);
  }

  wissel() {
    if (this._speelt) this.stop();
    else if (this.video()) this._speel();
  }

  stop() {
    this._speelt = false;
    $("afspelen").textContent = t("afspelen");
  }

  // Het volgende of vorige moment waarop iemand of iets begint of eindigt
  springGebeurtenis(richting) {
    const frames = this.video().gebeurtenissen;
    const doel = richting > 0 ? frames.find((f) => f > this.frame) : [...frames].reverse().find((f) => f < this.frame);
    return doel === undefined ? undefined : this.spring(doel);
  }

  // [ en ]: een stap langzamer of sneller, in dezelfde richting
  versnel(richting) {
    const nu = Number($("snelheid").value) || 10;
    const nieuw = Math.sign(nu) * Math.min(MAX_SNELHEID, Math.max(1, Math.abs(nu) + richting * 10));
    this._zetSnelheid(nieuw);
  }

  async _speel() {
    const video = this.video();
    this._speelt = true;
    $("afspelen").textContent = t("pauzeer");
    const vooruit = this.factor > 0;
    // Op het einde in de looprichting begin je opnieuw
    if (vooruit ? this.frame >= video.aantal - 1 : this.frame <= 0) await this.spring(vooruit ? 0 : video.aantal - 1);
    this._stap = 1;
    try {
      while (this._speelt && this.factor > 0 === vooruit) {
        const begin = performance.now();
        const tempo = Math.abs(this.factor) * video.fps;
        const doel = this.frame + (vooruit ? this._stap : -this._stap);
        await this.spring(doel);
        if (doel <= 0 || doel >= video.aantal - 1) break;
        const duur = performance.now() - begin;
        this._pasStapAan(duur, tempo);
        // Gaat het sneller dan nodig, dan wachten we; zo niet, dan slaan we frames over
        await new Promise((klaar) => setTimeout(klaar, Math.max(0, (1000 * this._stap) / tempo - duur)));
      }
    } catch (fout) {
      this.bijFout(fout);
    }
    this.stop();
  }

  // De stap blijft gelijk zolang het kan: een wisselende stap dwingt de server steeds opnieuw te zoeken
  _pasStapAan(duur, tempo) {
    const nodig = (duur * tempo) / 1000;
    if (nodig > this._stap + 0.2) this._stap = Math.ceil(nodig);
    else if (nodig < this._stap - 1.5) this._stap = Math.max(1, Math.round(nodig));
  }

  _zetSnelheid(waarde) {
    $("snelheid").value = waarde;
    this._toonSnelheid();
  }

  _toonSnelheid() {
    const factor = this.factor;
    $("snelheid-tekst").textContent = `${factor < 0 ? "◀ " : ""}${Math.abs(factor).toFixed(1).replace(/\.0$/, "")}x`;
    // Groen vooruit, rood achteruit, sterker naarmate het sneller gaat
    const sterkte = Math.min(1, (Math.abs(factor) - 1) / 15);
    $("snelheid-tekst").style.color = `hsl(${factor < 0 ? 0 : 140} ${Math.round(40 + 40 * sterkte)}% ${Math.round(55 - 15 * sterkte)}%)`;
  }
}
