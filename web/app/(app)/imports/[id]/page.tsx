"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { Card, EmptyState, Notice, ProgressBar, StatusPill } from "@/components/ui";
import { fetchImport, fetchImportRows } from "@/lib/api/client";
import { count, dateTime, duration, isRunning, ratio } from "@/lib/format";

export default function ImportDetailPage() {
  const params = useParams<{ id: string }>();
  const jobId = params.id;

  const [filter, setFilter] = useState<"invalid" | "all">("invalid");
  const [page, setPage] = useState(1);

  const job = useQuery({
    queryKey: ["import", jobId],
    queryFn: () => fetchImport(jobId),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return 1500;
      return isRunning(data.status) ? 1000 : false;
    },
  });

  const rows = useQuery({
    queryKey: ["import-rows", jobId, filter, page],
    queryFn: () => fetchImportRows(jobId, filter === "all" ? "" : "invalid", page),
    placeholderData: keepPreviousData,
    refetchInterval: job.data && isRunning(job.data.status) ? 2500 : false,
  });

  if (job.isError) {
    return (
      <div className="space-y-4">
        <Link href="/imports" className="text-xs text-neutral-600 hover:underline">
          ← All imports
        </Link>
        <Notice tone="error">
          {job.error instanceof Error ? job.error.message : "Could not load this import."}
        </Notice>
      </div>
    );
  }

  if (!job.data) {
    return <p className="text-sm text-neutral-500">Loading import…</p>;
  }

  const data = job.data;
  const running = isRunning(data.status);
  const rowList = rows.data?.results ?? [];

  const stats = [
    { label: "Rows in file", value: count(data.total_rows) },
    { label: "Passed the check", value: count(data.valid_rows) },
    { label: "Rejected rows", value: count(data.invalid_rows) },
    { label: "Created", value: count(data.created_rows) },
    { label: "Updated", value: count(data.updated_rows) },
    { label: "Unchanged", value: count(data.unchanged_rows) },
    { label: "Rejection rate", value: ratio(data.invalid_ratio) },
  ];

  return (
    <div className="space-y-5">
      <div>
        <Link href="/imports" className="text-xs text-neutral-600 hover:underline">
          ← All imports
        </Link>
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold tracking-tight">{data.original_filename}</h1>
          <StatusPill status={data.status} />
        </div>
        <p className="mt-1 text-sm text-neutral-500">
          Uploaded by {data.created_by_email} on {dateTime(data.created_at)} · took{" "}
          {duration(data.duration_seconds)}
        </p>
      </div>

      {data.status === "rejected" ? (
        <Notice tone="warning">{data.rejection_reason}</Notice>
      ) : null}

      {data.status === "failed" ? (
        <Notice tone="error">
          <span className="font-medium">The import failed.</span> {data.error_message}
        </Notice>
      ) : null}

      {running ? (
        <Notice tone="info">
          The import is running in the background. This page refreshes on its own.
        </Notice>
      ) : null}

      <Card title="Progress">
        <div className="space-y-4">
          <ProgressBar
            value={data.progress_percent}
            label={`${count(data.processed_rows)} of ${count(data.total_rows)} rows checked`}
          />
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-7">
            {stats.map((stat) => (
              <div key={stat.label}>
                <dt className="text-xs uppercase tracking-wide text-neutral-500">{stat.label}</dt>
                <dd className="mt-0.5 text-lg font-semibold tabular-nums">{stat.value}</dd>
              </div>
            ))}
          </dl>
        </div>
      </Card>

      <Card
        title={filter === "invalid" ? "Rejected rows" : "All rows"}
        description="One line per CSV row, with the reason it was refused."
        actions={
          <div className="flex rounded-md border border-neutral-300 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => {
                setFilter("invalid");
                setPage(1);
              }}
              className={`rounded px-2.5 py-1 font-medium ${
                filter === "invalid" ? "bg-neutral-900 text-white" : "text-neutral-600"
              }`}
            >
              Rejected ({count(data.invalid_rows)})
            </button>
            <button
              type="button"
              onClick={() => {
                setFilter("all");
                setPage(1);
              }}
              className={`rounded px-2.5 py-1 font-medium ${
                filter === "all" ? "bg-neutral-900 text-white" : "text-neutral-600"
              }`}
            >
              All ({count(data.total_rows)})
            </button>
          </div>
        }
      >
        {rows.isError ? (
          <Notice tone="error">
            {rows.error instanceof Error ? rows.error.message : "Could not load rows."}
          </Notice>
        ) : null}

        {rowList.length === 0 && !rows.isLoading ? (
          <EmptyState>
            {filter === "invalid"
              ? "No rejected rows — every line passed the check."
              : "No rows recorded yet."}
          </EmptyState>
        ) : null}

        {rowList.length > 0 ? (
          <div className="-mx-5 -my-4 overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-neutral-200 bg-neutral-50 text-left text-xs uppercase tracking-wide text-neutral-500">
                  <th className="px-5 py-2.5 font-medium">Row</th>
                  <th className="px-3 py-2.5 font-medium">SKU</th>
                  <th className="px-3 py-2.5 font-medium">Result</th>
                  <th className="px-5 py-2.5 font-medium">Problem</th>
                </tr>
              </thead>
              <tbody>
                {rowList.map((row) => (
                  <tr key={row.row_number} className="border-b border-neutral-100 last:border-0">
                    <td className="px-5 py-2.5 font-mono text-xs text-neutral-600">
                      {row.row_number}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-xs text-neutral-700">
                      {row.sku || "—"}
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs font-medium ${
                          row.status === "valid"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-red-50 text-red-700"
                        }`}
                      >
                        {row.status}
                      </span>
                    </td>
                    <td className="px-5 py-2.5 text-xs text-neutral-700">
                      {row.error_message || "—"}
                      {row.raw && Object.keys(row.raw).length > 0 ? (
                        <details className="mt-1">
                          <summary className="cursor-pointer text-neutral-500">
                            as read from the file
                          </summary>
                          <pre className="mt-1 overflow-x-auto rounded bg-neutral-50 p-2 font-mono text-[11px] text-neutral-600">
                            {Object.entries(row.raw)
                              .map(([key, value]) => `${key}=${value || "∅"}`)
                              .join("  ")}
                          </pre>
                        </details>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}

        {(rows.data?.num_pages ?? 1) > 1 ? (
          <div className="mt-4 flex items-center justify-between text-xs text-neutral-600">
            <span>
              Page {page} of {rows.data?.num_pages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setPage((current) => Math.max(1, current - 1))}
                disabled={page <= 1}
                className="rounded-md border border-neutral-300 bg-white px-3 py-1.5 font-medium disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                onClick={() => setPage((current) => current + 1)}
                disabled={page >= (rows.data?.num_pages ?? 1)}
                className="rounded-md border border-neutral-300 bg-white px-3 py-1.5 font-medium disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
