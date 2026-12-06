import ResumeBuilder, { type BuilderSeed } from '../components/ResumeBuilder';

/** Resume editor workspace — wraps the builder with whatever seed the
 * caller supplied (library resume, analysis improvement, saved version). */
export default function Editor({ seed, onSeedConsumed }: {
  seed?: BuilderSeed | null;
  onSeedConsumed?: () => void;
}) {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">Resume Builder</h1>
        <p className="text-sm text-slate-400 mt-1">
          Edit your resume, review AI suggestions, choose a template, and export a professional PDF.
          Every suggestion is a draft — the engine never invents experience, dates, or credentials.
        </p>
      </div>
      <ResumeBuilder seed={seed} onSeedConsumed={onSeedConsumed} />
    </div>
  );
}
