"use client";

import { SensitivityTable } from "@/components/SensitivityView";
import { ErrorNote, useLoad } from "@/components/bits";
import { api } from "@/lib/api";

export default function Sensibilita() {
  const d = useLoad(() => api.sensitivities(), []);
  return (
    <>
      <h1>Sensibilità a tassi, petrolio e dollaro</h1>
      <p className="muted">
        Quanto si è mosso ogni titolo negli ultimi 3 anni quando cambiavano il mercato, il tasso a 10 anni della sua
        valuta, il prezzo del Brent e il cambio del dollaro. Utile per capire cosa succede al portafoglio se cambia uno
        di questi.
      </p>
      <div className="card">
        <ErrorNote error={d.error} />
        {d.loading ? <p className="muted">Calcolo in corso…</p> : null}
        {d.data ? <SensitivityTable d={d.data} /> : null}
      </div>
    </>
  );
}
