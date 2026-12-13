"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { ItemForm } from "@/components/item-form";
import { createItem, type ItemWriteInput } from "@/lib/api/client";

export default function NewItemPage() {
  const router = useRouter();
  const queryClient = useQueryClient();

  const create = useMutation({
    mutationFn: (values: ItemWriteInput) => createItem(values),
    onSuccess: async (item) => {
      await queryClient.invalidateQueries({ queryKey: ["items"] });
      await queryClient.invalidateQueries({ queryKey: ["categories"] });
      router.push(`/items/${encodeURIComponent(item.sku)}`);
    },
  });

  return (
    <div className="space-y-5">
      <div>
        <Link href="/items" className="text-xs text-neutral-500 hover:underline">
          ← Equipment
        </Link>
        <h1 className="mt-1 text-xl font-semibold tracking-tight">Add an item</h1>
        <p className="mt-0.5 text-sm text-neutral-500">
          For a one-off. Everything else should arrive by CSV import.
        </p>
      </div>

      <div className="rounded-xl border border-neutral-200 bg-white px-5 py-5">
        <ItemForm
          mode="create"
          submitting={create.isPending}
          error={create.error instanceof Error ? create.error.message : null}
          onSubmit={(values) => create.mutate(values as ItemWriteInput)}
          onCancel={() => router.push("/items")}
        />
      </div>
    </div>
  );
}
