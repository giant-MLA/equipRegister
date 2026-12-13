"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import type { ReactNode } from "react";

import { EmptyState, Notice } from "@/components/ui";
import { useCanEdit } from "@/components/use-current-user";
import { ApiError, deleteItem, fetchItem, fetchItemHistory } from "@/lib/api/client";
import { count, dateTime, money, OWNERSHIP_LABELS } from "@/lib/format";

const ACTION_LABELS: Record<string, string> = {
  created: "Created",
  updated: "Updated",
  deleted: "Deleted",
};

type Changes = Record<string, [unknown, unknown]>;

function changeLines(changes: unknown): string[] {
  if (!changes || typeof changes !== "object") return [];
  const show = (value: unknown) =>
    value === "" || value === null || value === undefined ? "—" : String(value);

  return Object.entries(changes as Changes).map(([field, pair]) => {
    const [before, after] = Array.isArray(pair) ? pair : [undefined, undefined];
    return `${field.replace(/_/g, " ")}: ${show(before)} → ${show(after)}`;
  });
}

function Field({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-medium text-neutral-500">{label}</dt>
      <dd className="mt-0.5 text-sm text-neutral-900">{value || "—"}</dd>
    </div>
  );
}

export default function ItemDetailPage() {
  const params = useParams<{ sku: string | string[] }>();
  const sku = Array.isArray(params.sku) ? params.sku[0] : params.sku;
  const router = useRouter();
  const queryClient = useQueryClient();
  const canEdit = useCanEdit();

  const item = useQuery({ queryKey: ["item", sku], queryFn: () => fetchItem(sku) });
  const history = useQuery({
    queryKey: ["item-history", sku],
    queryFn: () => fetchItemHistory(sku),
  });

  const remove = useMutation({
    mutationFn: () => deleteItem(sku),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["items"] });
      router.push("/items");
    },
  });

  if (item.isLoading) {
    return <p className="text-sm text-neutral-500">Loading…</p>;
  }

  if (item.isError || !item.data) {
    const missing = item.error instanceof ApiError && item.error.status === 404;
    return (
      <div className="space-y-4">
        <Link href="/items" className="text-xs text-neutral-500 hover:underline">
          ← Equipment
        </Link>
        <Notice tone={missing ? "warning" : "error"}>
          {missing
            ? `There is no item with SKU ${sku}.`
            : item.error instanceof Error
              ? item.error.message
              : "Could not load this item."}
        </Notice>
      </div>
    );
  }

  const record = item.data;
  const entries = history.data?.results ?? [];

  function handleDelete() {
    const confirmed = window.confirm(
      `Delete ${record.sku} (${record.name})? Its history is kept, the item is not.`,
    );
    if (confirmed) remove.mutate();
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link href="/items" className="text-xs text-neutral-500 hover:underline">
            ← Equipment
          </Link>
          <h1 className="mt-1 text-xl font-semibold tracking-tight">{record.name}</h1>
          <p className="mt-0.5 text-xs text-neutral-500">
            <span className="font-mono">{record.sku}</span> · {record.category} ·{" "}
            {OWNERSHIP_LABELS[record.ownership] ?? record.ownership}
          </p>
        </div>

        {canEdit ? (
          <div className="flex items-center gap-2">
            <Link
              href={`/items/${encodeURIComponent(record.sku)}/edit`}
              className="rounded-md border border-neutral-300 bg-white px-3 py-1.5 text-sm text-neutral-700 hover:bg-neutral-50"
            >
              Edit
            </Link>
            <button
              type="button"
              onClick={handleDelete}
              disabled={remove.isPending}
              className="rounded-md border border-red-200 bg-white px-3 py-1.5 text-sm text-red-700 hover:bg-red-50 disabled:opacity-60"
            >
              {remove.isPending ? "Deleting…" : "Delete"}
            </button>
          </div>
        ) : null}
      </div>

      {remove.isError ? (
        <Notice tone="error">
          {remove.error instanceof Error ? remove.error.message : "Could not delete this item."}
        </Notice>
      ) : null}

      <section className="rounded-xl border border-neutral-200 bg-white px-5 py-5">
        <dl className="grid gap-5 sm:grid-cols-3">
          <Field label="Manufacturer" value={record.manufacturer} />
          <Field label="Quantity" value={count(record.quantity)} />
          <Field label="Unit price" value={money(record.unit_price)} />
          <Field label="Total value" value={money(record.total_value)} />
          <Field label="Assigned to" value={record.assigned_to} />
          <Field label="Department" value={record.department} />
          <Field label="Custodian" value={record.custodian} />
          <Field label="Added" value={dateTime(record.created_at)} />
          <Field label="Last changed" value={dateTime(record.updated_at)} />
        </dl>
      </section>

      <section className="rounded-xl border border-neutral-200 bg-white">
        <header className="flex items-start justify-between gap-4 border-b border-neutral-200 px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-neutral-900">Change history</h2>
            <p className="mt-0.5 text-xs text-neutral-500">
              Every edit and every import that touched this item, newest first.
            </p>
          </div>
          <span className="whitespace-nowrap text-xs text-neutral-500">
            {history.data ? `${count(history.data.count)} ${history.data.count === 1 ? "entry" : "entries"}` : ""}
          </span>
        </header>

        <div className="px-5 py-4">
          {history.isLoading ? <p className="text-sm text-neutral-500">Loading…</p> : null}

          {history.isError ? <Notice tone="error">Could not load the history.</Notice> : null}

          {history.data && entries.length === 0 ? (
            <EmptyState>
              Nothing recorded for this item yet — history starts from the next change to it.
            </EmptyState>
          ) : null}

          {entries.length > 0 ? (
            <ol className="space-y-4">
              {entries.map((entry) => {
                const lines = changeLines(entry.changes);
                return (
                  <li key={entry.id} className="border-l-2 border-neutral-200 pl-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="text-sm font-medium text-neutral-900">
                        {ACTION_LABELS[entry.action] ?? entry.action}
                      </span>
                      <span className="text-xs text-neutral-500">
                        {dateTime(entry.created_at)}
                      </span>
                    </div>
                    <p className="text-xs text-neutral-600">
                      {entry.actor || "system"}
                      {" · "}
                      {entry.source === "import" && entry.import_job ? (
                        <Link
                          href={`/imports/${entry.import_job}`}
                          className="underline underline-offset-2"
                        >
                          import #{entry.import_job}
                        </Link>
                      ) : (
                        "entered in the app"
                      )}
                    </p>
                    {lines.length > 0 ? (
                      <ul className="mt-1 space-y-0.5">
                        {lines.map((line) => (
                          <li key={line} className="font-mono text-xs text-neutral-700">
                            {line}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </li>
                );
              })}
            </ol>
          ) : null}
        </div>
      </section>
    </div>
  );
}
