"use client";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { submitShock } from "./actions";
import type { Filing } from "./api";

export function ShockForm({
  reportId,
  company,
  version,
  filings,
  defaultDate,
}: {
  reportId: string;
  company: string;
  version: number;
  filings: Filing[];
  defaultDate: string;
}) {
  const [kind, setKind] = useState("filing");
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);
  const submission = useRef<{ key: string; parent: number } | null>(null);
  const router = useRouter();
  return (
    <form
      className="shock-form"
      onChange={() => {
        submission.current = null;
        setMessage("");
      }}
      onSubmit={async (event) => {
        event.preventDefault();
        if (pending) return;
        const data = new FormData(event.currentTarget);
        submission.current ??= { key: crypto.randomUUID(), parent: version };
        const payload = {
          parent_version: submission.current.parent,
          as_of: data.get("date"),
          idempotency_key: submission.current.key,
        };
        if (kind === "filing")
          Object.assign(payload, { document_version_id: data.get("filing") });
        if (kind === "note")
          Object.assign(payload, { unverified_note: data.get("note") });
        if (kind === "scenario")
          Object.assign(payload, {
            scenario: {
              total_capital_inr: data.get("exposure"),
              holdings: [
                {
                  company_id: company,
                  label: company,
                  sector: "Unspecified",
                  notional_inr: data.get("exposure"),
                },
              ],
              scenario: {
                scenario_id: submission.current.key,
                name: "Hypothetical market shock",
                definition_note: data.get("assumption"),
                market_shock_pct: data.get("shock"),
              },
            },
          });
        setPending(true);
        try {
          const result = await submitShock(reportId, payload);
          setMessage(result.message);
          if (result.ok) router.refresh();
        } catch {
          setMessage(
            "Connection interrupted. Retry this submission to recover its recorded outcome.",
          );
        } finally {
          setPending(false);
        }
      }}
    >
      <fieldset disabled={pending}>
        <legend>Submit against v{version}</legend>
        <label>
          Event type
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="filing">Imported document</option>
            <option value="note">Unverified note</option>
            <option value="scenario">Hypothetical scenario</option>
          </select>
        </label>
        <label>
          Research cutoff (IST)
          <input
            name="date"
            type="date"
            required
            defaultValue={defaultDate}
          />
        </label>
        {kind === "filing" && (
          filings.length > 0 ? (
            <label>
              Atlas document
              <select name="filing" required>
                {filings.map((f) => (
                  <option
                    key={f.document_version_id}
                    value={f.document_version_id}
                  >
                    {f.title} · {f.version_label}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p className="muted" role="status">
              No eligible Atlas filings are loaded for this issuer yet.
            </p>
          )
        )}
        {kind === "note" && (
          <label>
            Unverified information
            <textarea name="note" required maxLength={8000} />
          </label>
        )}
        {kind === "scenario" && (
          <>
            <label>
              Scenario assumption
              <textarea name="assumption" required maxLength={1000} />
            </label>
            <label>
              Paper exposure (₹)
              <input
                type="number"
                name="exposure"
                min="0.01"
                step=".01"
                required
              />
            </label>
            <label>
              Assumed change (%)
              <input
                type="number"
                name="shock"
                min="-100"
                step=".01"
                required
              />
            </label>
          </>
        )}
        <button className="apply">
          {pending ? "Processing…" : "Process event"}
        </button>
      </fieldset>
      <p role="status">{message}</p>
    </form>
  );
}
