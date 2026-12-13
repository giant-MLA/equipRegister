"use client";

import { useEffect, useState } from "react";

import { readAuth, type User } from "@/lib/api/client";

/** The signed-in user,read after mount  so the server render stays deterministic. */
export function useCurrentUser(): User | null {
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    // Auth lives in localStorage, which does not exist during the server render, so the
    // value can only be read after mount. Set-once, not a render cascade.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setUser(readAuth()?.user ?? null);
  }, []);

  return user;
}

export function useCanEdit(): boolean {
  return useCurrentUser()?.role === "editor";
}
