import { useCallback, useEffect, useRef, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";

import {
  getApiV1Imports,
  getApiV1ImportsBatchId,
  patchApiV1ImportsBatchIdRowsRowId,
  postApiV1Imports,
  postApiV1ImportsBatchIdFill,
} from "@/api/generated";
import { unwrap } from "@/api/unwrap";
import type { BatchOut, BatchSummary, RowOut } from "@/api/generated";

const STATUS_LABELS: Record<string, string> = {
  pending: "à saisir",
  running: "en cours…",
  done: "saisi",
  failed: "échec",
  extracted: "extrait",
  filling: "saisie en cours…",
  filled: "saisi",
};

const statusLabel = (status: string) => STATUS_LABELS[status] ?? status;

const statusClasses = (status: string) => {
  switch (status) {
    case "done":
    case "filled":
      return "bg-green-100 text-green-800";
    case "failed":
      return "bg-red-100 text-red-800";
    case "running":
    case "filling":
      return "bg-blue-100 text-blue-800";
    default:
      return "bg-gray-100 text-gray-700";
  }
};

const StatusChip = ({ status }: { status: string }) => (
  <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium ${statusClasses(status)}`}>
    {statusLabel(status)}
  </span>
);

type EditableField = "reference" | "conditionnement" | "quantite" | "marchandise" | "marques" | "poids";

const COLUMN_DEFS: Array<{ field: EditableField; label: string; type: string }> = [
  { field: "reference", label: "Référence marchandise", type: "text" },
  { field: "conditionnement", label: "Cond.", type: "text" },
  { field: "quantite", label: "Colis", type: "number" },
  { field: "poids", label: "Poids (kg)", type: "number" },
  { field: "marques", label: "Marques", type: "text" },
  { field: "marchandise", label: "Description", type: "text" },
];

const RowEditor = ({
  batchId,
  row,
  disabled,
  onSaved,
}: {
  batchId: number;
  row: RowOut;
  disabled: boolean;
  onSaved: (row: RowOut) => void;
}) => {
  const [draft, setDraft] = useState<Partial<Record<EditableField, string>>>({});
  const [error, setError] = useState<string | null>(null);

  const valueOf = (field: EditableField): string => {
    const override = draft[field];
    if (override !== undefined) return override;
    const current = row[field];
    return current === null || current === undefined ? "" : String(current);
  };

  const commit = async (field: EditableField) => {
    if (draft[field] === undefined) return;
    const raw = draft[field] ?? "";
    const body: Record<string, number | string> =
      field === "quantite" || field === "poids" ? { [field]: raw === "" ? null : Number(raw) } : { [field]: raw };
    try {
      const updated = await unwrap(
        patchApiV1ImportsBatchIdRowsRowId({
          path: { batch_id: batchId, row_id: row.id },
          body,
          throwOnError: true,
        }),
      );
      onSaved(updated);
      setDraft((previous) => {
        const next = { ...previous };
        delete next[field];
        return next;
      });
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "échec de l'enregistrement");
    }
  };

  return (
    <>
      <tr className="border-t border-gray-200 align-top">
        <td className="px-2 py-2 text-xs text-gray-500">{row.position}</td>
        <td className="px-2 py-2 font-mono text-sm">{row.dossier}</td>
        <td className="px-2 py-2 text-xs text-gray-600">{row.expediteur}</td>
        {COLUMN_DEFS.map(({ field, label, type }) => (
          <td key={field} className="px-1 py-1" title={label}>
            <input
              aria-label={`${label} — ligne ${row.position}`}
              type={type}
              disabled={disabled}
              value={valueOf(field)}
              onChange={(event) => setDraft((previous) => ({ ...previous, [field]: event.target.value }))}
              onBlur={() => commit(field)}
              className="w-28 rounded border border-gray-300 px-1 py-1 text-sm disabled:bg-gray-100"
            />
          </td>
        ))}
        <td className="px-2 py-2">
          <StatusChip status={row.status} />
          {row.message ? <p className="mt-1 max-w-56 text-xs text-red-700">{row.message}</p> : null}
          {row.screenshot_b64 ? (
            <details className="mt-1">
              <summary className="cursor-pointer text-xs text-blue-700">capture d'écran</summary>
              <img
                src={`data:image/png;base64,${row.screenshot_b64}`}
                alt={`Capture d'écran de l'échec de la ligne ${row.position}`}
                className="mt-1 max-w-md rounded border border-gray-300"
              />
            </details>
          ) : null}
        </td>
      </tr>
      {error ? (
        <tr>
          <td colSpan={10} className="px-2 pb-2 text-xs text-red-700">
            {error}
          </td>
        </tr>
      ) : null}
    </>
  );
};

const ImportView = ({ batchId }: { batchId: number }) => {
  const [batch, setBatch] = useState<BatchOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const data = await unwrap(getApiV1ImportsBatchId({ path: { batch_id: batchId }, throwOnError: true }));
        if (!cancelled) {
          setBatch(data);
          setError(null);
        }
      } catch (cause) {
        if (!cancelled) setError(cause instanceof Error ? cause.message : "échec du chargement");
      }
    };
    void load();
    const polling = setInterval(() => {
      void load();
    }, 3000);
    return () => {
      cancelled = true;
      clearInterval(polling);
    };
  }, [batchId]);

  const busy = batch?.status === "filling" || (batch?.rows.some((row) => row.status === "running") ?? false);

  const startFill = async () => {
    setStarting(true);
    try {
      const data = await unwrap(postApiV1ImportsBatchIdFill({ path: { batch_id: batchId }, throwOnError: true }));
      setBatch(data);
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "échec du lancement");
    } finally {
      setStarting(false);
    }
  };

  if (!batch) {
    return <p className="text-sm text-gray-600">{error ?? "Chargement…"}</p>;
  }

  const onRowSaved = (updated: RowOut) => {
    setBatch((current) =>
      current ? { ...current, rows: current.rows.map((row) => (row.id === updated.id ? updated : row)) } : current,
    );
  };

  return (
    <section className="flex flex-col gap-3">
      <header className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">
          Import #{batch.id} — {batch.filename} <StatusChip status={batch.status} />
        </h2>
        <button
          type="button"
          onClick={() => void startFill()}
          disabled={busy || starting || batch.rows.length === 0}
          className="rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:bg-gray-300"
        >
          {busy ? "Saisie en cours…" : "Remplir le site"}
        </button>
      </header>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      <div className="overflow-x-auto rounded border border-gray-200">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr className="bg-gray-50">
              <th className="px-2 py-2 text-xs font-medium">#</th>
              <th className="px-2 py-2 text-xs font-medium">N° dossier</th>
              <th className="px-2 py-2 text-xs font-medium">Expéditeur</th>
              {COLUMN_DEFS.map(({ field, label }) => (
                <th key={field} className="px-2 py-2 text-xs font-medium">
                  {label}
                </th>
              ))}
              <th className="px-2 py-2 text-xs font-medium">Statut</th>
            </tr>
          </thead>
          <tbody>
            {batch.rows.map((row) => (
              <RowEditor key={row.id} batchId={batch.id} row={row} disabled={busy} onSaved={onRowSaved} />
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-gray-500">
        Vérifiez chaque ligne, corrigez si besoin (les modifications s'enregistrent en quittant le champ), puis
        cliquez « Remplir le site ». Chaque ligne crée un document d'annonce avec sa marchandise dans le dossier de
        dépotage.
      </p>
    </section>
  );
};

const Home = () => {
  const [batches, setBatches] = useState<BatchSummary[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const loadBatches = useCallback(async () => {
    try {
      setBatches(await unwrap(getApiV1Imports({ throwOnError: true })));
    } catch {
      setBatches([]);
    }
  }, []);

  useEffect(() => {
    void loadBatches();
  }, [loadBatches]);

  const upload = async (file: File) => {
    setUploading(true);
    setError(null);
    try {
      const created = await unwrap(postApiV1Imports({ body: { file }, throwOnError: true }));
      setSelected(created.id);
      await loadBatches();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "échec de l'import du PDF");
    } finally {
      setUploading(false);
    }
  };

  return (
    <main className="mx-auto flex min-h-full max-w-6xl flex-col gap-6 p-8">
      <h1 className="text-2xl font-semibold">Dégroupage — saisie Soget One depuis un bon à délivrer</h1>

      <section className="flex flex-col gap-2 rounded border border-gray-200 p-4">
        <label className="text-sm font-medium">1. Déposez le PDF (bon à délivrer)</label>
        <input
          ref={fileInput}
          type="file"
          accept="application/pdf"
          disabled={uploading}
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void upload(file);
            event.target.value = "";
          }}
          className="text-sm"
        />
        {uploading ? <p className="text-sm text-blue-700">Extraction en cours…</p> : null}
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
      </section>

      {selected !== null ? <ImportView batchId={selected} /> : null}

      <section className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">Imports précédents</h2>
        {batches.length === 0 ? (
          <p className="text-sm text-gray-500">Aucun import pour l'instant.</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {batches.map((batch) => (
              <li key={batch.id}>
                <button
                  type="button"
                  onClick={() => setSelected(batch.id)}
                  className={`rounded px-2 py-1 text-left text-sm hover:bg-gray-100 ${
                    selected === batch.id ? "bg-gray-100 font-medium" : ""
                  }`}
                >
                  #{batch.id} — {batch.filename} <StatusChip status={batch.status} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
};

export const Route = createFileRoute("/")({
  component: Home,
});
