"use client";

import { useEffect, useState } from "react";

import { readAuth, type User } from "@/lib/api/client";

/** The signed-in user, read after mount so the server render stays deterministic. */
export function useCurrentUser(): User | null {
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    setUser(readAuth()?.user ?? null);
  }, []);

  return user;
}

export function useCanEdit(): boolean {
  return useCurrentUser()?.role === "editor";
}
