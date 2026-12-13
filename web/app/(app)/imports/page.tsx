"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Card, EmptyState, Notice, ProgressBar, StatusPill } from "@/components/ui";
import { downloadTemplate, fetchImports, readAuth, uploadCsv } from "@/lib/api/client";
import { count, dateTime, duration, isRunning, ratio } from "@/lib/format";

export default function ImportsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);

  const [canImport, setCanImport] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [templating, setTemplating] = useState(false);
  const [templateError, setTemplateError] = useState<string | null>(null);

  useEffect(() => {
    setCanImport(readAuth()?.user.can_import ?? false);
  }, []);

  const jobs = useQuery({
    queryKey: ["imports"],
    queryFn: fetchImports,
    refetchInterval: (query) =>
      query.state.data?.results.some((job) => isRunning(job.status)) ? 2000 : false,
  });

  const upload = useMutation({
    mutationFn: (selected: File) => uploadCsv(selected),
    onSuccess: (job) => {
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
      queryClient.invalidateQueries({ queryKey: ["imports"] });
      router.push(`/imports/${job.id}`);
    },
  });

  async function onDownloadTemplate() {
    setTemplateError(null);
    setTemplating(true);
    try {
      await downloadTemplate();
    } catch (error) {
      setTemplateError(error instanceof Error ? error.message : "Download failed.");
    } finally {
      setTemplating(false);
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Imports</h1>
        <p className="mt-0.5 text-sm text-neutral-500">
          Bulk-load the register from a CSV. Imports run in the background.
        </p>
      </div>

      {canImport ? (
        <Card
          title="Upload a CSV"
          description="Up to 50 MB, 200,000 rows. Rows with missing or invalid values are rejected; if more than 5% of rows fail, the whole file is rejected and nothing is imported."
          actions={
            <button
              type="button"
              onClick={onDownloadTemplate}
              disabled={templating}
              className="rounded-md border border-neutral-300 px-2.5 py-1.5 text-xs font-medium text-neutral-700 hover:bg-neutral-50 disabled:opacity-60"
            >
              {templating ? "Preparing…" : "Download template"}
            </button>
          }
        >
          <form
            className="flex flex-wrap items-center gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              if (file) upload.mutate(file);
            }}
          >
            <input
              ref={inputRef}
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              className="text-sm text-neutral-700 file:mr-3 file:rounded-md file:border file:border-neutral-300 file:bg-white file:px-3 file:py-1.5 file:text-xs file:font-medium hover:file:bg-neutral-50"
            />
            <button
              type="submit"
              disabled={!file || upload.isPending}
              className="rounded-md bg-neutral-900 px-3 py-2 text-xs font-medium text-white disabled:opacity-50"
            >
              {upload.isPending ? "Uploading…" : "Upload and import"}
            </button>
            {upload.isError ? (
              <p className="w-full text-xs text-red-700">
                {upload.error instanceof Error ? upload.error.message : "Upload failed."}
              </p>
            ) : null}
            {templateError ? (
              <p className="w-full text-xs text-red-700">{templateError}</p>
            ) : null}
          </form>
        </Card>
      ) : (
        <Notice tone="info">
          Your account can view the register but not import. Ask an editor if you need a
          bulk upload.
        </Notice>
      )}

      <Card title="Recent imports" description="Newest first. Open one to follow its progress.">
        {jobs.isError ? (
          <Notice tone="error">
            {jobs.error instanceof Error ? jobs.error.message : "Could not load imports."}
          </Notice>
        ) : null}

        {jobs.isSuccess && jobs.data.results.length === 0 ? (
          <EmptyState>No imports yet.</EmptyState>
        ) : null}

        {jobs.data && jobs.data.results.length > 0 ? (
          <div className="-mx-5 -my-4 overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-neutral-200 bg-neutral-50 text-left text-xs uppercase tracking-wide text-neutral-500">
                  <th className="px-5 py-2.5 font-medium">File</th>
                  <th className="px-3 py-2.5 font-medium">Status</th>
                  <th className="px-3 py-2.5 font-medium">Progress</th>
                  <th className="px-3 py-2.5 text-right font-medium">Rows</th>
                  <th className="px-3 py-2.5 text-right font-medium">Created</th>
                  <th className="px-3 py-2.5 text-right font-medium">Updated</th>
                  <th className="px-3 py-2.5 text-right font-medium">Rejected</th>
                  <th className="px-3 py-2.5 font-medium">By</th>
                  <th className="px-5 py-2.5 font-medium">When</th>
                </tr>
              </thead>
              <tbody>
                {jobs.data.results.map((job) => (
                  <tr key={job.id} className="border-b border-neutral-100 last:border-0">
                    <td className="px-5 py-3">
                      <Link
                        href={`/imports/${job.id}`}
                        className="font-medium text-neutral-900 underline-offset-2 hover:underline"
                      >
                        {job.original_filename}
                      </Link>
                      <div className="text-xs text-neutral-500">
                        {[
                          job.duration_seconds !== null ? duration(job.duration_seconds) : null,
                          job.invalid_ratio !== null ? `${ratio(job.invalid_ratio)} rejected` : null,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <StatusPill status={job.status} />
                    </td>
                    <td className="min-w-32 px-3 py-3">
                      <ProgressBar
                        value={job.progress_percent}
                        label={`${count(job.processed_rows)} / ${count(job.total_rows)} rows`}
                      />
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">{count(job.total_rows)}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{count(job.created_rows)}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{count(job.updated_rows)}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{count(job.invalid_rows)}</td>
                    <td className="px-3 py-3 text-xs text-neutral-600">{job.created_by_email}</td>
                    <td className="whitespace-nowrap px-5 py-3 text-xs text-neutral-600">
                      {dateTime(job.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </Card>
    </div>
  );
}
