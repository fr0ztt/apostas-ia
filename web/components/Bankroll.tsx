"use client";
// Banca do utilizador (guardada só no browser) e stake sugerida (¼ Kelly, máx. 3%).
import { useEffect, useState } from "react";

const KEY = "banca";
const EVT = "banca-change";

function readBank(): number {
  if (typeof window === "undefined") return 0;
  const v = Number(window.localStorage.getItem(KEY));
  return Number.isFinite(v) && v > 0 ? v : 0;
}

function useBank(): number {
  const [bank, setBank] = useState(0);
  useEffect(() => {
    setBank(readBank());
    const h = () => setBank(readBank());
    window.addEventListener(EVT, h);
    window.addEventListener("storage", h);
    return () => {
      window.removeEventListener(EVT, h);
      window.removeEventListener("storage", h);
    };
  }, []);
  return bank;
}

export function BankrollInput() {
  const bank = useBank();
  return (
    <label className="bank" title="A tua banca total para apostas. Fica guardada só neste browser.">
      Banca €
      <input
        type="number"
        min={0}
        step={10}
        placeholder="ex.: 500"
        value={bank || ""}
        onChange={(e) => {
          window.localStorage.setItem(KEY, e.target.value);
          window.dispatchEvent(new Event(EVT));
        }}
      />
    </label>
  );
}

/** Mostra a stake: percentagem da banca e, se a banca estiver definida, o valor em euros. */
export function Stake({ fraction }: { fraction: number | null | undefined }) {
  const bank = useBank();
  if (!fraction || fraction <= 0) return <span className="muted">—</span>;
  const pct = `${(fraction * 100).toFixed(1).replace(".", ",")}%`;
  if (!bank) return <span>{pct}</span>;
  const eur = Math.max(0.5, Math.round(bank * fraction * 2) / 2);
  return (
    <span>
      {eur.toFixed(eur % 1 ? 2 : 0).replace(".", ",")} € <span className="muted small">({pct})</span>
    </span>
  );
}
