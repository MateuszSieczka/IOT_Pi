import { useState } from "react";

interface Props {
  /** What else disappears, e.g. "5 mappings"; without it there is nothing to warn about. */
  alsoDeletes?: string;
  disabled?: boolean;
  onDelete: () => Promise<boolean>;
}

/** Deletes at once, or after a second click when other things would be lost as well. */
export function DeleteButton({ alsoDeletes, disabled = false, onDelete }: Props) {
  const [confirming, setConfirming] = useState(false);

  const handleConfirm = async () => {
    await onDelete();
    setConfirming(false);
  };

  if (confirming && alsoDeletes) {
    return (
      <span className="confirm-inline">
        <span>Deletes {alsoDeletes}.</span>
        <button
          type="button"
          className="btn btn--danger btn--sm"
          onClick={() => void handleConfirm()}
        >
          Confirm
        </button>
        <button type="button" className="btn btn--ghost btn--sm" onClick={() => setConfirming(false)}>
          Cancel
        </button>
      </span>
    );
  }
  return (
    <button
      type="button"
      className="btn btn--ghost btn--sm"
      disabled={disabled}
      onClick={() => (alsoDeletes ? setConfirming(true) : void onDelete())}
    >
      Delete
    </button>
  );
}

/** Return e.g. "1 mapping", "2 mappings and 1 automation", or undefined when there is nothing. */
export function describeCounts(counts: Record<string, number>): string | undefined {
  const parts = Object.entries(counts)
    .filter(([, count]) => count > 0)
    .map(([noun, count]) => `${count} ${noun}${count === 1 ? "" : "s"}`);
  return parts.length > 0 ? parts.join(" and ") : undefined;
}
