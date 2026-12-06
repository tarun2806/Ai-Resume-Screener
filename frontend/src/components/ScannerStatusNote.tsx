import { ShieldCheck, ShieldAlert } from 'lucide-react';
import type { PublicConfig } from '../lib/api';

/**
 * Accurate file-security status for upload surfaces.
 * - required/optional: scanning is operational -> positive note.
 * - unavailable_required: scanning is mandatory but unconfigured -> every
 *   upload will be rejected, so say so plainly.
 * - disabled: uploads proceed unscanned -> keep the honest warning.
 */
export function ScannerStatusNote({ malware_scanning }: { malware_scanning?: PublicConfig['malware_scanning'] }) {
  if (malware_scanning === 'required' || malware_scanning === 'optional') {
    return (
      <p className="text-sm text-emerald-300/90 bg-emerald-500/10 border border-emerald-500/20 rounded-xl px-4 py-3 flex items-center gap-2">
        <ShieldCheck className="w-4 h-4 shrink-0" />
        Files are scanned for malware before processing.
      </p>
    );
  }
  if (malware_scanning === 'unavailable_required') {
    return (
      <p className="text-sm text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-xl px-4 py-3 flex items-center gap-2">
        <ShieldAlert className="w-4 h-4 shrink-0" />
        Resume uploads are temporarily unavailable due to file security checks.
      </p>
    );
  }
  if (malware_scanning === 'disabled') {
    return (
      <p className="text-sm text-amber-300/90 bg-amber-500/10 border border-amber-500/20 rounded-xl px-4 py-3 flex items-center gap-2">
        <ShieldAlert className="w-4 h-4 shrink-0" />
        File scanning is not enabled in this environment — upload only documents you trust.
      </p>
    );
  }
  return null;
}
