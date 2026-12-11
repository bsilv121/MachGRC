"use client";

import { useAuth } from "@/providers/auth-provider";

/**
 * The current organization id, resolved from the backend (`/auth/me`) after sign-in.
 * Returns "" until the profile has loaded; every query hook is disabled while it is empty.
 */
export function useOrgId(): string {
  const { userInfo } = useAuth();
  return userInfo?.org_id ?? "";
}
