"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { readAuth } from "@/lib/api/client";


export function RequireAuth({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [ready, setReady] = useState(false);

  useEffect(() => {
    // Auth lives in localStorage, which does not exist during the server render.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (readAuth()) setReady(true);
    else router.replace("/login");
  }, [router]);

  if (!ready) {
    return <p className="p-8 text-sm text-neutral-500">Loading…</p>;
  }

  return <>{children}</>;
}
