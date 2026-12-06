import {
  Sparkles, ArrowRight, Github, FileText, ShieldCheck, BrainCircuit,
  AlertTriangle, Lock, ListChecks, ChevronRight, Scale, Wand2, User,
} from 'lucide-react';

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
    n: '01', icon: User,
    title: 'Create your account',
    body: 'Sign up free, build your career profile, and upload your resumes to a private library.',
  },
  {
    n: '02', icon: ListChecks,
    title: 'Analyse against a job',
    body: 'Pick a saved resume, paste a target job description, and get a transparent compatibility score with evidence.',
  },
  {
    n: '03', icon: Wand2,
    title: 'Improve and export',
    body: 'Review suggestions, edit your resume in the builder, and download a professionally formatted PDF.',
  },
];

export default function LandingPage({ onGetStarted, onLogin }: {
  onGetStarted: () => void;
  onLogin: () => void;
}) {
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
            Improve your resume with{' '}
            <span className="bg-clip-text text-transparent bg-gradient-to-r from-cyan-300 via-cyan-400 to-violet-400">
              explainable AI
            </span>
          </h1>
          <p className="text-base sm:text-lg text-slate-400 leading-relaxed max-w-2xl mx-auto">
            AI ScreenX analyses your resume against a target job description,
            shows exactly where you match and where you're missing evidence,
            suggests truthful improvements, and exports a professional PDF.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <button
              onClick={onGetStarted}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-500 text-sm font-bold text-white hover:opacity-90 transition-opacity shadow-lg shadow-cyan-500/20"
            >
              Get Started <ArrowRight className="w-4 h-4" />
            </button>
            <button
              onClick={onLogin}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-white/5 border border-white/10 text-sm font-bold text-slate-200 hover:bg-white/10 transition-colors"
            >
              Log In
            </button>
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
            Free account required · Your data stays private · Delete everything anytime
          </p>
        </div>
      </section>

      {/* ============ FEATURES ============ */}
      <section aria-label="Product features" className="space-y-6">
        <SectionHeading
          kicker="What it does"
          title="Everything you need to land the job"
          subtitle="One private workspace for analysing, improving, and exporting your resume."
        />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 stagger">
          <FeatureCard icon={FileText} title="Resume library" body="Store multiple PDF and DOCX resumes, preview them, set a default, and pick the right one for each job." />
          <FeatureCard icon={Scale} title="Explainable scoring" body="Weighted skill overlap, semantic similarity, experience, education, and preferred-skill components — every point is traceable." />
          <FeatureCard icon={BrainCircuit} title="Skill ontology" body="A curated taxonomy maps aliases and related skills so matching isn't just string equality." />
          <FeatureCard icon={ShieldCheck} title="Privacy first" body="Resumes live in private storage under your account, scanned for malware before parsing, deletable at any time." />
        </div>
      </section>

      {/* ============ HOW IT WORKS ============ */}
      <section id="how-it-works" aria-label="How it works" className="space-y-6">
        <SectionHeading
          kicker="How it works"
          title="Three steps to a stronger resume"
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

      {/* ============ TRUST ============ */}
      <section aria-label="Trust and transparency" className="space-y-6">
        <SectionHeading
          kicker="Trust & transparency"
          title="Your data, your control"
        />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="glass-panel p-6 space-y-3">
            <div className="flex items-center gap-2 text-cyan-300">
              <Lock className="w-4 h-4" /><h3 className="text-sm font-bold text-white">Private by design</h3>
            </div>
            <ul className="space-y-2 text-xs text-slate-400 leading-relaxed">
              <li className="flex gap-2">· Every resume, analysis, and generated PDF is owned by your account only.</li>
              <li className="flex gap-2">· Uploads are malware-scanned before parsing and stored in private storage — never public URLs.</li>
              <li className="flex gap-2">· Delete individual items or your entire account and all files are removed.</li>
            </ul>
          </div>
          <div className="glass-panel p-6 space-y-3">
            <div className="flex items-center gap-2 text-violet-300">
              <ShieldCheck className="w-4 h-4" /><h3 className="text-sm font-bold text-white">Truthful suggestions only</h3>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              The improvement engine reorganises and rewords only what it verified
              in your resume — it never invents degrees, employers, projects,
              achievements, or numbers. Every suggestion is reviewable and editable.
            </p>
          </div>
          <div className="glass-panel p-6 space-y-3">
            <div className="flex items-center gap-2 text-amber-300">
              <AlertTriangle className="w-4 h-4" /><h3 className="text-sm font-bold text-white">Score limitations</h3>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              Match scores are screening estimates, not hiring decisions or
              predictions of job performance. They reflect what could be extracted
              from the documents — formatting or unusual layouts can lower
              extraction confidence. Always review the evidence.
            </p>
          </div>
        </div>
      </section>

      {/* ============ ABOUT ============ */}
      <section id="about" aria-label="About AI ScreenX" className="space-y-6">
        <SectionHeading
          kicker="About"
          title="An open-source platform you can actually audit"
        />
        <div className="glass-panel p-6 sm:p-8 space-y-4 max-w-3xl">
          <p className="text-sm text-slate-300 leading-relaxed">
            AI ScreenX is an open-source resume analysis and improvement platform
            built around one principle: <strong className="text-white">screening should be explainable</strong>.
            Every match score decomposes into inspectable components — skill overlap,
            semantic similarity, experience fit, education fit, and preferred skills —
            and every claim links back to evidence extracted from your actual resume.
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
