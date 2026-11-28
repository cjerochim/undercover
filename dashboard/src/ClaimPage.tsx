import { usePolling, type Claim } from "./api";
import { STATUSES } from "./format";

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const { data: claim } = usePolling<Claim>(`/claims/${claimId}`);

  return (
    <>
      <a href="#/">Back to the queue</a>
      <h1 className="mono">{claimId}</h1>
      {claim && (
        <span className={`badge status-${claim.status}`}>
          {STATUSES[claim.status]}
        </span>
      )}
    </>
  );
}
