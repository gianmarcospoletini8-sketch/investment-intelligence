import { TrialView } from "@/components/DecisionAi";

export default function TrialPage() {
  return (
    <>
      <h1>Prova dei modelli AI</h1>
      <p className="muted">
        Gli stessi dati di dieci titoli vanno a Haiku, Sonnet e Opus. Leggi i tre commenti senza sapere chi li ha scritti
        e dai un voto: poi la piattaforma mostra voti, frasi tolte dal validatore dei numeri, token e costi per modello.
        Serve a scegliere il modello dei commenti settimanali.
      </p>
      <TrialView />
    </>
  );
}
