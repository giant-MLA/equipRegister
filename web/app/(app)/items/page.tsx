"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { EmptyState, Notice } from "@/components/ui";
import { useCanEdit } from "@/components/use-current-user";
import { fetchCategories, fetchItems } from "@/lib/api/client";
import { count, money, OWNERSHIP_LABELS } from "@/lib/format";

const PAGE_SIZE = 25;

const SORTABLE: { key: string; label: string; align?: "right" }[] = [
  { key: "sku", label: "SKU" },
  { key: "name", label: "Item" },
  { key: "quantity", label: "Qty", align: "right" },
  { key: "unit_price", label: "Unit price", align: "right" },
];

export default function ItemsPage() {
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [ownership, setOwnership] = useState("");
  const [ordering, setOrdering] = useState("sku");
  const [page, setPage] = useState(1);
  const canEdit = useCanEdit();

  // Debounce typing so a request is not fired per keystroke.
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const items = useQuery({
    queryKey: ["items", { search, category, ownership, ordering, page }],
    queryFn: () =>
      fetchItems({
        search: search || undefined,
        category: category || undefined,
        ownership: ownership || undefined,
        ordering,
        page,
        page_size: PAGE_SIZE,
      }),
    placeholderData: keepPreviousData,
  });

  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: fetchCategories,
    staleTime: 60_000,
  });

  const rows = items.data?.results ?? [];
  const total = items.data?.count ?? 0;
  const shownFrom = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const shownTo = Math.min(page * PAGE_SIZE, total);

  function sortBy(field: string) {
    setOrdering((current) => (current === field ? `-${field}` : field));
    setPage(1);
  }

  function sortIndicator(field: string) {
    if (ordering === field) return " ↑";
    if (ordering === `-${field}`) return " ↓";
    return "";
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Equipment</h1>
          <p className="mt-0.5 text-sm text-neutral-500">
            {items.isLoading ? "Loading…" : `${count(total)} items in the register`}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <p className="text-xs text-neutral-500">Most items arrive by CSV import.</p>
          {canEdit ? (
            <Link
              href="/items/new"
              className="rounded-md bg-neutral-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-neutral-700"
            >
              Add item
            </Link>
          ) : null}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <input
          type="search"
          value={searchInput}
          onChange={(event) => setSearchInput(event.target.value)}
          placeholder="Search SKU, name, category or manufacturer"
          className="w-full max-w-sm rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm outline-none focus:border-neutral-900"
        />
        <select
          value={category}
          onChange={(event) => {
            setCategory(event.target.value);
            setPage(1);
          }}
          className="rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">All categories</option>
          {(categories.data ?? []).map((row) => (
            <option key={row.category} value={row.category}>
              {row.category} ({row.count})
            </option>
          ))}
        </select>
        <select
          value={ownership}
          onChange={(event) => {
            setOwnership(event.target.value);
            setPage(1);
          }}
          className="rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm"
        >
          <option value="">Any ownership</option>
          {Object.entries(OWNERSHIP_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        {(search || category || ownership) && (
          <button
            type="button"
            onClick={() => {
              setSearchInput("");
              setSearch("");
              setCategory("");
              setOwnership("");
              setPage(1);
            }}
            className="rounded-md px-2 py-2 text-xs text-neutral-600 underline-offset-2 hover:underline"
          >
            Clear filters
          </button>
        )}
      </div>

      {items.isError ? (
        <Notice tone="error">
          {items.error instanceof Error ? items.error.message : "Could not load the register."}
        </Notice>
      ) : null}

      {!items.isError && rows.length === 0 && !items.isLoading ? (
        <EmptyState>
          {search || category || ownership
            ? "Nothing matches those filters."
            : "The register is empty. Import a CSV to add equipment."}
        </EmptyState>
      ) : null}

      {rows.length > 0 ? (
        <div className="overflow-hidden rounded-xl border border-neutral-200 bg-white">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-neutral-200 bg-neutral-50 text-left text-xs uppercase tracking-wide text-neutral-500">
                {SORTABLE.map((column) => (
                  <th
                    key={column.key}
                    className={`px-4 py-2.5 font-medium ${column.align === "right" ? "text-right" : ""}`}
                  >
                    <button
                      type="button"
                      onClick={() => sortBy(column.key)}
                      className={`w-full uppercase tracking-wide hover:text-neutral-900 ${
                        column.align === "right" ? "text-right" : "text-left"
                      }`}
                    >
                      {column.label}
                      {sortIndicator(column.key)}
                    </button>
                  </th>
                ))}
                <th className="px-4 py-2.5 font-medium">Category</th>
                <th className="px-4 py-2.5 font-medium">Ownership</th>
                <th className="px-4 py-2.5 text-right font-medium">Total value</th>
                <th className="px-4 py-2.5 font-medium">Assigned to</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((item) => (
                <tr key={item.id} className="border-b border-neutral-100 last:border-0">
                  <td className="whitespace-nowrap px-4 py-2.5 font-mono text-xs">
                    <Link
                      href={`/items/${encodeURIComponent(item.sku)}`}
                      className="text-neutral-700 hover:text-neutral-900 hover:underline"
                    >
                      {item.sku}
                    </Link>
                  </td>
                  <td className="px-4 py-2.5">
                    <Link
                      href={`/items/${encodeURIComponent(item.sku)}`}
                      className="font-medium text-neutral-900 hover:underline"
                    >
                      {item.name}
                    </Link>
                    <div className="text-xs text-neutral-500">{item.manufacturer}</div>
                  </td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{count(item.quantity)}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{money(item.unit_price)}</td>
                  <td className="px-4 py-2.5">
                    <span className="rounded bg-neutral-100 px-1.5 py-0.5 text-xs text-neutral-700">
                      {item.category}
                    </span>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-neutral-600">
                    {OWNERSHIP_LABELS[item.ownership] ?? item.ownership}
                  </td>
                  <td className="px-4 py-2.5 text-right tabular-nums text-neutral-700">
                    {money(item.total_value)}
                  </td>
                  <td className="px-4 py-2.5 text-xs text-neutral-600">
                    <div>{item.assigned_to || item.custodian || "—"}</div>
                    <div className="text-neutral-400">{item.department || "—"}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {total > 0 ? (
        <div className="flex items-center justify-between text-xs text-neutral-600">
          <span>
            Showing {count(shownFrom)}–{count(shownTo)} of {count(total)}
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPage((current) => Math.max(1, current - 1))}
              disabled={page <= 1 || items.isFetching}
              className="rounded-md border border-neutral-300 bg-white px-3 py-1.5 font-medium disabled:opacity-50"
            >
              Previous
            </button>
            <span>
              Page {page} of {Math.max(1, items.data?.num_pages ?? 1)}
            </span>
            <button
              type="button"
              onClick={() => setPage((current) => current + 1)}
              disabled={page >= (items.data?.num_pages ?? 1) || items.isFetching}
              className="rounded-md border border-neutral-300 bg-white px-3 py-1.5 font-medium disabled:opacity-50"
            >
              Next
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
