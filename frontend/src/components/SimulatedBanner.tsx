import { FlaskConical } from "lucide-react";

export function SimulatedBanner() {
  return (
    <div role="note" className="flex items-center justify-center gap-2 border-b border-accent-200 bg-accent-50 px-4 py-2 text-center text-[13px] font-medium text-accent-800">
      <FlaskConical aria-hidden="true" className="size-4 shrink-0" />
      <span>
        Prototype demo. Complaints here are <strong>simulated</strong> and are not sent to any government department.
      </span>
    </div>
  );
}
