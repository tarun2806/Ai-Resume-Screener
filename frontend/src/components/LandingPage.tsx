import { useState } from 'react';
import {
  Sparkles, ArrowRight, Github, FileText, ShieldCheck, BrainCircuit,
  Eye, AlertTriangle, Lock, Clock, Trash2, HeartHandshake, ListChecks,
  ChevronRight, Scale,
} from 'lucide-react';
import PublicScreening from './PublicScreening';
import RecruiterDemo from './RecruiterDemo';
import ResumeBuilder, { type BuilderSeed } from './ResumeBuilder';

const GITHUB_URL = 'https://github.com/tarun2806/Ai-Resume-Screener';

function SectionHeading({ kicker, title, subtitle }: { kicker: string; title: string; subtitle?: string }) {
  return (
    <div className="max-w-2xl">
      <p className="text-xs font-bold uppercase tracking-[0.2em] text-cyan-400 mb-2">{kicker}</p>
      <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white">{title}</h2>
      {subtitle && <p className="text-sm text-slate-400 mt-2 leading-relaxed">{subtitle}</p>}
    </div>
  );
}

function FeatureCard({ icon: Icon, title, body }: { icon: React.ElementType; title: string; body: string }) {
  return (
    <div className="glass-panel p-5 space-y-2.5">
      <div className="w-9 h-9 rounded-lg bg-cyan-500/10 border border-cyan-500/20 flex items-center justify-center">
        <Icon className="w-5 h-5 text-cyan-400" />
      </div>
      <h3 className="text-sm font-bold text-white">{title}</h3>
      <p className="text-xs text-slate-400 leading-relaxed">{body}</p>
    </div>
  );
}

const STEPS = [
  {
    n: '01', icon: FileText,
    title: 'Upload a resume',
    body: 'PDF or DOCX, up to 5 MB. The document is parsed locally on our servers — your file is never sent to third-party AI services.',
  },
  {
    n: '02', icon: ListChecks,
    title: 'Paste the job description',
    body: 'The engine extracts required and preferred skills, experience expectations, and education requirements from the posting.',
  },
  {
    n: '03', icon: Scale,
    title: 'Get an explainable score',
    body: 'A transparent weighted score across skill overlap, semantic similarity, experience, education, and preferred skills — with evidence and suggestions.',
  },
];

export default function LandingPage() {
  const [builderSeed, setBuilderSeed] = useState<BuilderSeed | null>(null);
  return (
    <div className="space-y-20">
      {/* ============ HERO ============ */}
      <section id="home" aria-labelledby="hero-heading" className="relative pt-6 pb-4">
        <div className="max-w-3xl mx-auto text-center space-y-6">
          <img
            src="/ai-screenx-icon.png"
            alt="AI ScreenX logo"
            className="w-28 h-28 sm:w-32 sm:h-32 mx-auto rounded-full object-cover shadow-2xl shadow-cyan-500/20 ring-1 ring-white/10"
          />
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/20 text-[11px] font-bold text-cyan-300 tracking-wide">
            <Sparkles className="w-3 h-3" /> OPEN SOURCE · EXPLAINABLE AI SCREENING
          </div>
          <h1 id="hero-heading" className="text-4xl sm:text-5xl lg:text-6xl font-black tracking-tight leading-[1.05]">
            Screen resumes with{' '}
            <span className="bg-clip-text text-transparent bg-gradient-to-r from-cyan-300 via-cyan-400 to-violet-400">
              explainable AI
            </span>
          </h1>
          <p className="text-base sm:text-lg text-slate-400 leading-relaxed max-w-2xl mx-auto">
            AI ScreenX is a free, open-source AI resume screening platform.
            Upload a resume, provide a job description, and get a transparent
            compatibility analysis — with the skills, evidence, and reasoning shown, not hidden.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <a
              href="#screening"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-sm font-bold text-white hover:opacity-90 transition-opacity shadow-lg shadow-cyan-500/20"
            >
              Start Screening <ArrowRight className="w-4 h-4" />
            </a>
            <a
              href="#recruiter-screening"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-white/5 border border-white/10 text-sm font-bold text-slate-200 hover:bg-white/10 transition-colors"
            >
              <Eye className="w-4 h-4 text-violet-400" /> Explore Recruiter Screening
            </a>
            <a
              href={GITHUB_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl text-sm font-bold text-slate-300 hover:text-white transition-colors"
            >
              <Github className="w-4 h-4" /> View on GitHub
            </a>
          </div>
          <p className="text-[11px] text-muted">
            No account required · Anonymous session · Delete your data anytime
          </p>
        </div>
      </section>

      {/* ============ FEATURES ============ */}
      <section aria-label="Product features" className="space-y-6">
        <SectionHeading
          kicker="What it does"
          title="Everything a modern screening workflow needs"
          subtitle="Built on a real, self-hostable screening engine — the public tools below run the same explainable scoring used for recruiter workflows."
        />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 stagger">
          <FeatureCard icon={FileText} title="Resume parsing" body="Extracts contact info, skills, experience, and education from PDF and DOCX resumes using a deterministic parser with a canonical skill vocabulary." />
          <FeatureCard icon={Scale} title="Explainable scoring" body="Weighted skill overlap, semantic similarity, experience, education, and preferred-skill components — every point is traceable." />
          <FeatureCard icon={BrainCircuit} title="Skill ontology" body="A curated taxonomy maps aliases and related skills (e.g. pandas → Python ecosystem) so matching isn't just string equality." />
          <FeatureCard icon={ShieldCheck} title="Privacy first" body="Public screening runs in isolated anonymous sessions with automatic 30-day expiry and one-click deletion of everything." />
        </div>
      </section>

      {/* ============ HOW IT WORKS ============ */}
      <section id="how-it-works" aria-label="How it works" className="space-y-6">
        <SectionHeading
          kicker="How it works"
          title="Three steps to a transparent match score"
        />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {STEPS.map((s) => (
            <div key={s.n} className="glass-panel p-6 space-y-3 relative overflow-hidden">
              <span className="absolute -top-4 -right-2 text-7xl font-black text-white/[0.04] select-none">{s.n}</span>
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-500/20 to-violet-500/20 border border-white/10 flex items-center justify-center">
                <s.icon className="w-5 h-5 text-cyan-300" />
              </div>
              <h3 className="text-base font-bold text-white">{s.title}</h3>
              <p className="text-xs text-slate-400 leading-relaxed">{s.body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* ============ PRIVACY / LEARNING / LIMITATIONS ============ */}
      <section aria-label="Trust and transparency" className="space-y-6">
        <SectionHeading
          kicker="Trust & transparency"
          title="What happens to your data"
        />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="glass-panel p-6 space-y-3">
            <div className="flex items-center gap-2 text-cyan-300">
              <Lock className="w-4 h-4" /><h3 className="text-sm font-bold text-white">Privacy & retention</h3>
            </div>
            <ul className="space-y-2 text-xs text-slate-400 leading-relaxed">
              <li className="flex gap-2"><Clock className="w-3.5 h-3.5 mt-0.5 shrink-0 text-muted" /> Anonymous sessions expire automatically after 30 days.</li>
              <li className="flex gap-2"><Trash2 className="w-3.5 h-3.5 mt-0.5 shrink-0 text-muted" /> Delete a single screening or wipe your entire session instantly.</li>
              <li className="flex gap-2"><ShieldCheck className="w-3.5 h-3.5 mt-0.5 shrink-0 text-muted" /> Uploads are stored privately and never shared with recruiters or other visitors.</li>
            </ul>
          </div>
          <div className="glass-panel p-6 space-y-3">
            <div className="flex items-center gap-2 text-violet-300">
              <HeartHandshake className="w-4 h-4" /><h3 className="text-sm font-bold text-white">Optional learning contribution</h3>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              Screening works fully without contributing anything. If you choose,
              you can separately consent to share <em>de-identified</em> match
              features (detected skills, experience length, score signals) to help
              improve the engine — never your name, email, resume text, or filename.
              You can withdraw at any time.
            </p>
          </div>
          <div className="glass-panel p-6 space-y-3">
            <div className="flex items-center gap-2 text-amber-300">
              <AlertTriangle className="w-4 h-4" /><h3 className="text-sm font-bold text-white">Score limitations</h3>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              Match scores are screening estimates, not hiring decisions or
              predictions of job performance. They reflect what could be extracted
              from the documents — formatting, missing sections, or unusual layouts
              can lower extraction confidence. Always review the underlying
              evidence before acting on a score.
            </p>
          </div>
        </div>
      </section>

      {/* ============ SCREENING TOOL ============ */}
      <section id="screening" aria-label="Resume screening" className="space-y-6">
        <SectionHeading
          kicker="Try it now"
          title="Resume–Job Match Analysis"
          subtitle="Runs the real engine. Supported formats: PDF and DOCX up to 5 MB."
        />
        <PublicScreening
          onImprove={(file, analysis, screeningId) =>
            setBuilderSeed({ file, analysis, screeningId, nonce: Date.now() })}
        />
      </section>

      {/* ============ RESUME IMPROVEMENT ============ */}
      <section aria-label="Resume improvement and PDF export" className="space-y-6">
        <SectionHeading
          kicker="Improve your resume"
          title="Edit, review suggestions, export a polished PDF"
          subtitle="Every change is reviewable. The engine reorganizes and rewords only what it verified in your resume — it never invents experience, dates, or credentials."
        />
        <ResumeBuilder
          seed={builderSeed}
          onSeedConsumed={() => setBuilderSeed(null)}
        />
      </section>

      {/* ============ RECRUITER SCREENING ============ */}
      <section id="recruiter-screening" aria-label="Recruiter screening" className="space-y-6">
        <SectionHeading
          kicker="For recruiters"
          title="Recruiter Screening"
          subtitle="Explore how AI ScreenX evaluates candidate resumes against job requirements, compares match scores and supports informed shortlisting decisions."
        />
        <RecruiterDemo />
      </section>

      {/* ============ ABOUT ============ */}
      <section id="about" aria-label="About AI ScreenX" className="space-y-6">
        <SectionHeading
          kicker="About"
          title="An open-source screening platform you can actually audit"
        />
        <div className="glass-panel p-6 sm:p-8 space-y-4 max-w-3xl">
          <p className="text-sm text-slate-300 leading-relaxed">
            AI ScreenX is an open-source resume screening platform built around one
            principle: <strong className="text-white">screening should be explainable</strong>.
            Every match score decomposes into inspectable components — skill overlap,
            semantic similarity, experience fit, education fit, and preferred skills —
            and every claim links back to evidence extracted from the actual documents.
          </p>
          <p className="text-sm text-slate-400 leading-relaxed">
            The matching engine is deterministic (TF-IDF semantic similarity over a
            curated skill ontology — no black-box embeddings in the production path),
            versioned via <code className="text-cyan-300 text-xs">scoring-v2</code>,
            and evaluated against a reproducible synthetic benchmark in the repository.
          </p>
          <div className="flex flex-wrap items-center gap-3 pt-2">
            <a
              href={GITHUB_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-xs font-bold text-slate-200 hover:bg-white/10 transition-colors"
            >
              <Github className="w-3.5 h-3.5" /> Star on GitHub <ChevronRight className="w-3 h-3" />
            </a>
            <span className="text-[11px] text-muted">
              Backend: FastAPI · Frontend: React + TypeScript + Tailwind · Self-hostable
            </span>
          </div>
        </div>
      </section>
    </div>
  );
}
