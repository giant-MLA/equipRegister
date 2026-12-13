"use client";

import { useState } from "react";

import { Notice } from "@/components/ui";
import type { Item, ItemUpdateInput, ItemWriteInput, Ownership } from "@/lib/api/client";
import { OWNERSHIP_LABELS } from "@/lib/format";

type Values = {
  sku: string;
  name: string;
  category: string;
  manufacturer: string;
  quantity: string;
  unit_price: string;
  ownership: string;
  assigned_to: string;
  department: string;
  custodian: string;
};

const EMPTY: Values = {
  sku: "",
  name: "",
  category: "",
  manufacturer: "",
  quantity: "0",
  unit_price: "0.00",
  ownership: "owned",
  assigned_to: "",
  department: "",
  custodian: "",
};

function toValues(item?: Item): Values {
  if (!item) return EMPTY;
  return {
    sku: item.sku,
    name: item.name,
    category: item.category,
    manufacturer: item.manufacturer,
    quantity: String(item.quantity ?? 0),
    unit_price: item.unit_price ?? "0.00",
    ownership: item.ownership ?? "owned",
    assigned_to: item.assigned_to ?? "",
    department: item.department ?? "",
    custodian: item.custodian ?? "",
  };
}

const FIELD = "w-full rounded-md border border-neutral-300 bg-white px-3 py-2 text-sm outline-none focus:border-neutral-900";
const LABEL = "mb-1 block text-xs font-medium text-neutral-600";

export function ItemForm({
  mode,
  item,
  submitting,
  error,
  onSubmit,
  onCancel,
}: {
  mode: "create" | "edit";
  item?: Item;
  submitting: boolean;
  error?: string | null;
  onSubmit: (values: ItemWriteInput | ItemUpdateInput) => void;
  onCancel: () => void;
}) {
  const [values, setValues] = useState<Values>(() => toValues(item));
  const [localError, setLocalError] = useState<string | null>(null);

  function set<K extends keyof Values>(key: K, value: Values[K]) {
    setValues((current) => ({ ...current, [key]: value }));
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const assignment = [values.assigned_to, values.department, values.custodian].some((value) =>
      value.trim(),
    );
    if (!assignment) {
      setLocalError("Fill in at least one of assigned to, department or custodian.");
      return;
    }
    setLocalError(null);

    const payload = {
      name: values.name.trim(),
      category: values.category.trim(),
      manufacturer: values.manufacturer.trim(),
      quantity: Number(values.quantity || 0),
      unit_price: values.unit_price.trim() || "0.00",
      ownership: values.ownership as Ownership,
      assigned_to: values.assigned_to.trim(),
      department: values.department.trim(),
      custodian: values.custodian.trim(),
    };

    onSubmit(mode === "create" ? { ...payload, sku: values.sku.trim().toUpperCase() } : payload);
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {localError || error ? <Notice tone="error">{localError ?? error}</Notice> : null}

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className={LABEL} htmlFor="sku">
            SKU
          </label>
          <input
            id="sku"
            value={values.sku}
            onChange={(event) => set("sku", event.target.value)}
            disabled={mode === "edit"}
            required={mode === "create"}
            placeholder="LT-0001"
            className={`${FIELD} font-mono disabled:bg-neutral-100 disabled:text-neutral-500`}
          />
          {mode === "edit" ? (
            <p className="mt-1 text-xs text-neutral-500">
              The SKU is the item&apos;s identity and cannot be changed.
            </p>
          ) : null}
        </div>

        <div>
          <label className={LABEL} htmlFor="name">
            Name
          </label>
          <input
            id="name"
            value={values.name}
            onChange={(event) => set("name", event.target.value)}
            required
            className={FIELD}
          />
        </div>

        <div>
          <label className={LABEL} htmlFor="category">
            Category
          </label>
          <input
            id="category"
            value={values.category}
            onChange={(event) => set("category", event.target.value)}
            required
            placeholder="LAPTOP"
            className={FIELD}
          />
        </div>

        <div>
          <label className={LABEL} htmlFor="manufacturer">
            Manufacturer
          </label>
          <input
            id="manufacturer"
            value={values.manufacturer}
            onChange={(event) => set("manufacturer", event.target.value)}
            required
            className={FIELD}
          />
        </div>

        <div>
          <label className={LABEL} htmlFor="quantity">
            Quantity
          </label>
          <input
            id="quantity"
            type="number"
            min={0}
            step={1}
            value={values.quantity}
            onChange={(event) => set("quantity", event.target.value)}
            required
            className={FIELD}
          />
        </div>

        <div>
          <label className={LABEL} htmlFor="unit_price">
            Unit price (USD)
          </label>
          <input
            id="unit_price"
            inputMode="decimal"
            value={values.unit_price}
            onChange={(event) => set("unit_price", event.target.value)}
            required
            className={FIELD}
          />
        </div>

        <div>
          <label className={LABEL} htmlFor="ownership">
            Ownership
          </label>
          <select
            id="ownership"
            value={values.ownership}
            onChange={(event) => set("ownership", event.target.value)}
            className={FIELD}
          >
            {Object.entries(OWNERSHIP_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="space-y-4 rounded-lg border border-neutral-200 bg-neutral-50 p-4">
        <p className="text-xs font-medium text-neutral-600">
          Assignment details — at least one of these is required.
        </p>
        <div className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className={LABEL} htmlFor="assigned_to">
              Assigned to
            </label>
            <input
              id="assigned_to"
              value={values.assigned_to}
              onChange={(event) => set("assigned_to", event.target.value)}
              className={FIELD}
            />
          </div>
          <div>
            <label className={LABEL} htmlFor="department">
              Department
            </label>
            <input
              id="department"
              value={values.department}
              onChange={(event) => set("department", event.target.value)}
              className={FIELD}
            />
          </div>
          <div>
            <label className={LABEL} htmlFor="custodian">
              Custodian
            </label>
            <input
              id="custodian"
              value={values.custodian}
              onChange={(event) => set("custodian", event.target.value)}
              className={FIELD}
            />
          </div>
        </div>
      </div>

      <div className="flex items-center gap-2">
        <button
          type="submit"
          disabled={submitting}
          className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white hover:bg-neutral-700 disabled:bg-neutral-400"
        >
          {submitting ? "Saving…" : mode === "create" ? "Add item" : "Save changes"}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-md border border-neutral-300 bg-white px-4 py-2 text-sm text-neutral-700 hover:bg-neutral-50"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
