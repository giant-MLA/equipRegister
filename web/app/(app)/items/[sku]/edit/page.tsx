"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";

import { ItemForm } from "@/components/item-form";
import { Notice } from "@/components/ui";
import { useCanEdit } from "@/components/use-current-user";
import { ApiError, fetchItem, updateItem, type ItemUpdateInput } from "@/lib/api/client";

export default function EditItemPage() {
  const params = useParams<{ sku: string | string[] }>();
  const sku = Array.isArray(params.sku) ? params.sku[0] : params.sku;
  const router = useRouter();
  const queryClient = useQueryClient();
  const canEdit = useCanEdit();

  const item = useQuery({ queryKey: ["item", sku], queryFn: () => fetchItem(sku) });

  const save = useMutation({
    mutationFn: (values: ItemUpdateInput) => updateItem(sku, values),
    onSuccess: async (updated) => {
      await queryClient.invalidateQueries({ queryKey: ["items"] });
      await queryClient.invalidateQueries({ queryKey: ["item", updated.sku] });
      await queryClient.invalidateQueries({ queryKey: ["item-history", updated.sku] });
      await queryClient.invalidateQueries({ queryKey: ["categories"] });
      router.push(`/items/${encodeURIComponent(updated.sku)}`);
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
          {missing ? `There is no item with SKU ${sku}.` : "Could not load this item."}
        </Notice>
      </div>
    );
  }

  if (!canEdit) {
    return (
      <div className="space-y-4">
        <Link href={`/items/${encodeURIComponent(sku)}`} className="text-xs text-neutral-500 hover:underline">
          ← {sku}
        </Link>
        <Notice tone="warning">Your account can view the register but not change it.</Notice>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <Link href={`/items/${encodeURIComponent(sku)}`} className="text-xs text-neutral-500 hover:underline">
          ← {sku}
        </Link>
        <h1 className="mt-1 text-xl font-semibold tracking-tight">Edit {item.data.name}</h1>
        <p className="mt-0.5 text-sm text-neutral-500">
          Only the fields you change are recorded in the item&apos;s history.
        </p>
      </div>

      <div className="rounded-xl border border-neutral-200 bg-white px-5 py-5">
        <ItemForm
          mode="edit"
          item={item.data}
          submitting={save.isPending}
          error={save.error instanceof Error ? save.error.message : null}
          onSubmit={(values) => save.mutate(values as ItemUpdateInput)}
          onCancel={() => router.push(`/items/${encodeURIComponent(sku)}`)}
        />
      </div>
    </div>
  );
}
