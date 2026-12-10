import { CalibrationView } from "@/components/CalibrationView";

export default function CalibrationPage() {
  return (
    <>
      <h1>Taratura delle regole di acquisto</h1>
      <p className="muted">
        La piattaforma rigioca le schede alla fine di ogni mese del passato, con i soli dati noti allora, e guarda cosa
        sarebbe uscito (compra a scaglioni, verifica, non comprare) e com'e' andato il titolo nei 12 mesi dopo rispetto al
        suo indice. Serve a capire se le regole dicono quasi sempre "non comprare" e quali soglie avrebbero funzionato.
      </p>
      <CalibrationView />
    </>
  );
}
