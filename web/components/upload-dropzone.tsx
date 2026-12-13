"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, uploadCsv } from "@/lib/api/client";
import { bytes } from "@/lib/format";

// Mirrors IMPORT_MAX_FILE_BYTES in api/config/settings.py. The API enforces the real limit;
// this only saves a doomed upload.
const MAX_FILE_BYTES = 50 * 1024 * 1024;

type Job = Awaited<ReturnType<typeof uploadCsv>>;

type Entry = {
  /** name:size:lastModified — also used to spot the same file being added twice. */
  id: string;
  file: File;
  /** "conflict": the API has seen these exact bytes before and is waiting for a decision. */
  status: "queued" | "uploading" | "done" | "error" | "conflict";
  /** Set by "Import anyway" so the retry carries allow_reimport. */
  force?: boolean;
  job?: Job;
  error?: string;
};

function entryId(file: File): string {
  return `${file.name}:${file.size}:${file.lastModified}`;
}

/** Files the API would refuse anyway, caught before they cost an upload. */
function rejectionReason(file: File): string | null {
  if (!file.name.toLowerCase().endsWith(".csv")) return "Not a .csv file.";
  if (file.size === 0) return "File is empty.";
  if (file.size > MAX_FILE_BYTES) return `Larger than the ${bytes(MAX_FILE_BYTES)} limit.`;
  return null;
}

export function UploadDropzone() {
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const inFlight = useRef(new Set<string>());
  const dragDepth = useRef(0);

  const [queue, setQueue] = useState<Entry[]>([]);
  const [dragging, setDragging] = useState(false);

  const add = useCallback((files: File[]) => {
    setQueue((current) => {
      const known = new Set(current.map((entry) => entry.id));
      const added: Entry[] = [];
      for (const file of files) {
        const id = entryId(file);
        if (known.has(id)) continue; // dropped twice, or already in the list
        known.add(id);
        const reason = rejectionReason(file);
        added.push(
          reason ? { id, file, status: "error", error: reason } : { id, file, status: "queued" },
        );
      }
      return [...current, ...added];
    });
  }, []);

  // One upload at a time: the API does the heavy lifting in the worker, and a queue that
  // moves on its own is easier to follow than six parallel spinners.
  useEffect(() => {
    if (queue.some((entry) => entry.status === "uploading")) return;
    const next = queue.find((entry) => entry.status === "queued");
    if (!next || inFlight.current.has(next.id)) return;

    inFlight.current.add(next.id);
    setQueue((current) =>
      current.map((entry) => (entry.id === next.id ? { ...entry, status: "uploading" } : entry)),
    );

    uploadCsv(next.file, next.force)
      .then((job) => {
        setQueue((current) =>
          current.map((entry) => (entry.id === next.id ? { ...entry, status: "done", job } : entry)),
        );
        queryClient.invalidateQueries({ queryKey: ["imports"] });
      })
      .catch((error: unknown) => {
        // 409: these exact bytes are already in the system. Keep the file so the reader can
        // decide, rather than dropping it silently.
        const conflict =
          error instanceof ApiError && error.status === 409
            ? "conflict"
            : ("error" as const);
        setQueue((current) =>
          current.map((entry) =>
            entry.id === next.id
              ? {
                  ...entry,
                  status: conflict,
                  error: error instanceof Error ? error.message : "Upload failed.",
                }
              : entry,
          ),
        );
      })
      .finally(() => {
        inFlight.current.delete(next.id);
      });
  }, [queue, queryClient]);

  // A file dropped outside the zone would otherwise navigate the browser to it.
  useEffect(() => {
    function block(event: DragEvent) {
      event.preventDefault();
    }
    window.addEventListener("dragover", block);
    window.addEventListener("drop", block);
    return () => {
      window.removeEventListener("dragover", block);
      window.removeEventListener("drop", block);
    };
  }, []);

  const pending = queue.filter((entry) => entry.status === "queued" || entry.status === "uploading");
  const done = queue.filter((entry) => entry.status === "done").length;
  const conflicts = queue.filter((entry) => entry.status === "conflict").length;
  const failed = queue.filter((entry) => entry.status === "error").length;

  return (
    <div className="space-y-3">
      <div
        onDragEnter={(event) => {
          event.preventDefault();
          dragDepth.current += 1;
          setDragging(true);
        }}
        onDragOver={(event) => {
          event.preventDefault();
          event.dataTransfer.dropEffect = "copy";
        }}
        onDragLeave={(event) => {
          event.preventDefault();
          dragDepth.current = Math.max(0, dragDepth.current - 1);
          if (dragDepth.current === 0) setDragging(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          dragDepth.current = 0;
          setDragging(false);
          add(Array.from(event.dataTransfer.files ?? []));
        }}
        data-testid="csv-dropzone"
        className={`flex flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed px-6 py-8 text-center transition-colors ${
          dragging
            ? "border-neutral-900 bg-neutral-100"
            : "border-neutral-300 bg-white hover:border-neutral-400"
        }`}
      >
        <p className="text-sm font-medium text-neutral-800">
          {dragging ? "Drop to add the files" : "Drag CSV files here"}
        </p>
        <p className="text-xs text-neutral-500">
          One file or a dozen — each becomes its own import. 50 MB and 200,000 rows per file.
        </p>
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="mt-1 rounded-md border border-neutral-300 px-3 py-1.5 text-xs font-medium text-neutral-700 hover:bg-neutral-50"
        >
          Choose files
        </button>
        <input
          ref={inputRef}
          type="file"
          accept=".csv,text/csv"
          multiple
          hidden
          data-testid="csv-input"
          onChange={(event) => {
            add(Array.from(event.target.files ?? []));
            event.target.value = ""; // so choosing the same file again re-adds it
          }}
        />
      </div>

      {queue.length > 0 ? (
        <div className="space-y-2">
          <div className="flex items-center justify-between text-xs text-neutral-500">
            <span>
              {queue.length} file{queue.length === 1 ? "" : "s"}
              {pending.length > 0 ? ` · ${pending.length} to go` : ""}
              {conflicts > 0 ? ` · ${conflicts} need a decision` : ""}
              {failed > 0 ? ` · ${failed} failed` : ""}
            </span>
            <button
              type="button"
              onClick={() => setQueue((current) => current.filter((e) => e.status !== "done"))}
              disabled={done === 0}
              className="rounded-md px-2 py-1 font-medium text-neutral-600 hover:bg-neutral-100 disabled:opacity-40"
            >
              Clear finished
            </button>
          </div>

          <ul className="divide-y divide-neutral-100 rounded-md border border-neutral-200">
            {queue.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
                <span className="min-w-0 flex-1 truncate text-sm text-neutral-800">
                  {entry.file.name}
                  <span className="ml-2 text-xs text-neutral-400">{bytes(entry.file.size)}</span>
                </span>

                {entry.status === "queued" ? (
                  <span className="text-xs text-neutral-500">Queued</span>
                ) : null}

                {entry.status === "uploading" ? (
                  <span className="flex items-center gap-1.5 text-xs text-blue-700">
                    <span className="size-1.5 animate-pulse rounded-full bg-current" aria-hidden />
                    Uploading
                  </span>
                ) : null}

                {entry.status === "done" && entry.job ? (
                  <span className="flex items-center gap-2 text-xs">
                    <span className="text-emerald-700">Uploaded</span>
                    <Link
                      href={`/imports/${entry.job.id}`}
                      className="font-medium text-neutral-700 underline underline-offset-2 hover:text-neutral-900"
                    >
                      Follow it
                    </Link>
                  </span>
                ) : null}

                {entry.status === "conflict" ? (
                  <div className="w-full rounded-md bg-amber-50 px-2.5 py-2 text-xs text-amber-900 ring-1 ring-inset ring-amber-200">
                    <p>{entry.error}</p>
                    <button
                      type="button"
                      onClick={() =>
                        setQueue((current) =>
                          current.map((item) =>
                            item.id === entry.id
                              ? { ...item, status: "queued", force: true, error: undefined }
                              : item,
                          ),
                        )
                      }
                      className="mt-1.5 rounded-md border border-amber-300 bg-white px-2 py-0.5 font-medium text-amber-900 hover:bg-amber-100"
                    >
                      Import anyway
                    </button>
                  </div>
                ) : null}

                {entry.status === "error" ? (
                  <span className="text-xs text-red-700">{entry.error}</span>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
