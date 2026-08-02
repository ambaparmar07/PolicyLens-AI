import { Suspense } from "react";

import { AuthShell } from "@/components/auth-shell";
import { InvitationAcceptance } from "@/components/invitation-acceptance";

export default function InvitationAcceptPage() {
  return (
    <AuthShell>
      <Suspense fallback={<main className="p-8">Loading invitation…</main>}>
        <InvitationAcceptance />
      </Suspense>
    </AuthShell>
  );
}
