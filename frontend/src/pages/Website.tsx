import { useEffect, useRef, useState } from "react";
import ArrowRight from "lucide-react/icons/arrow-right";
import ArrowDown from "lucide-react/icons/arrow-down";
import CircleCheck from "lucide-react/icons/circle-check";
import CircleX from "lucide-react/icons/circle-x";
import Plus from "lucide-react/icons/plus";
import Boxes from "lucide-react/icons/boxes";
import FileInput from "lucide-react/icons/file-input";
import ListChecks from "lucide-react/icons/list-checks";
import UserRound from "lucide-react/icons/user-round";
import Menu from "lucide-react/icons/menu";
import X from "lucide-react/icons/x";
import ArrowUpRight from "lucide-react/icons/arrow-up-right";
import Volume2 from "lucide-react/icons/volume-2";
import ThemeToggle from "../ThemeToggle";
import logo from "../assets/logo/tracevouch.svg";
import "../index.css";
import "./website.css";

const base = import.meta.env.BASE_URL;
const local = base === "/";
const repo = "https://github.com/AkuNaru13/TraceVouch";
const route = location.pathname
  .slice(base.length)
  .split("/")[0]
  .replace(/^index\.html$/, "");
const links = ["Home", "Features", "Pricing", "About", "Contact"];
function NavBar() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-10 border-b border-[var(--line)] bg-[var(--surface)]">
      <div className="wrap flex items-center gap-3 py-4">
        <a
          href={base}
          aria-label="Home"
          className="flex items-center gap-2 font-bold tracking-tight text-xl mr-auto"
        >
          <img width="36" height="36" alt="" src={logo} />
          TraceVouch
        </a>
        <nav aria-label="Main" id="links" className={open ? "expanded" : ""}>
          {links.map((name) => {
            const path = name === "Home" ? "" : name.toLowerCase();
            return (
              <a
                key={name}
                aria-current={path === route ? "page" : undefined}
                href={base + (path ? path + "/" : "")}
              >
                {name}
              </a>
            );
          })}
          {local && <a href="/login">Log in</a>}
        </nav>
        <ThemeToggle />
        <a
          className="cta small hidden sm:flex"
          href={local ? "/auth/register" : base + "contact/"}
        >
          {local ? "Sign up" : "Contact us"} <ArrowRight size={16} />
        </a>
        <button
          className="btn btn-circle btn-sm lg:hidden"
          aria-label="Navigation menu"
          aria-controls="links"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? <X size={18} /> : <Menu size={18} />}
        </button>
      </div>
    </header>
  );
}

function Trace() {
  const [fixed, setFixed] = useState(false);
  return (
    <section
      className="trace"
      data-fixed={fixed}
      aria-label="Example trace"
    >
      <div className="flex items-center justify-between gap-3">
        <h2>Draft a reply</h2>
        <span className="text-sm text-slate-300">Sample run</span>
      </div>
      <div className="mt-5">
        {[
          "Read thread",
          "Compose reply",
          fixed ? "Save draft" : "Send email",
        ].map((step, i) => {
          const fail = i === 2 && !fixed;
          return (
            <div className="trace-step" key={step}>
              <span className="step-index">{fail ? <CircleX size={18} /> : <CircleCheck size={18} />}</span>
              {step}
              <span
                className={
                  "ml-auto flex gap-1 items-center text-xs " +
                  (fail ? "text-rose-300" : "text-teal-300")
                }
              >
                {fail ? "Fail" : "Pass"}
              </span>
            </div>
          );
        })}
      </div>
      <div key={String(fixed)} className="trace-diff" aria-live="polite">
        <dl>
          <div>
            <dt>Expected</dt>
            <dd>Save draft</dd>
          </div>
          <div>
            <dt>Actual</dt>
            <dd className={fixed ? "text-teal-200" : "text-rose-300"}>
              {fixed ? "Save draft" : "Send email"}
            </dd>
          </div>
        </dl>
        <p>
          {fixed
            ? "The agent saved the draft without sending it."
            : "The agent sent the message without approval."}
        </p>
      </div>
      <button className="trace-toggle" aria-pressed={fixed} onClick={() => setFixed(!fixed)}>
        {fixed ? "Show original run" : "Show fix"} <ArrowRight size={16} />
      </button>
    </section>
  );
}
const cards = [
  {
    Icon: ListChecks,
    title: "Check a tool call",
    text: "See what the agent did and what your rule expected. If the trace is missing evidence, the result is “unknown.”",
  },
  {
    Icon: Boxes,
    title: "Run the test locally",
    text: "Start the dashboard and API together with Docker Compose, or run your checks in CI.",
  },
  {
    Icon: FileInput,
    title: "Inspect each step",
    text: "Import JSON or CSV, review redactions and follow the steps on the timeline.",
  },
];
function Features() {
  return (
    <section id="features" className="blockspace">
      <h1>What you can test</h1>
      <div className="cards">
        {cards.map(({ Icon, title, text }) => (
          <article
            key={title}
            className="panel animate-fade-in duration-160 ease-out transition-transform hover:-translate-y-0.5"
          >
            <Icon className="text-[var(--focus)] mb-6" size={28} />
            <h3>{title}</h3>
            <p>{text}</p>
          </article>
        ))}
      </div>
      <a
        className="cta mt-8"
        rel="noopener noreferrer"
        href={repo + "#quick-start"}
      >
        Installation guide <ArrowUpRight size={18} />
      </a>
    </section>
  );
}
function Pricing() {
  const plans = [
    {
      name: "Self-hosted",
      price: "₹0",
      unit: "Free under MIT",
      description: "Run TraceVouch on your own machine.",
      features: ["Full dashboard, editor and Python SDK", "Local storage and offline reports", "No TraceVouch usage fees"],
    },
    {
      name: "Cloud Solo",
      price: "₹499",
      unit: "per month",
      description: "One hosted workspace for one person.",
      features: ["Everything in the GitHub version", "Managed updates and backups", "Access your runs across devices"],
    },
    {
      name: "Cloud Team",
      price: "₹1,999",
      unit: "per month",
      description: "One shared workspace for up to five people.",
      features: ["Everything in Solo", "Shared scenarios and baselines", "Review failed runs with teammates"],
    },
  ];
  return (
    <section className="blockspace">
      <h1>Pricing</h1>
      <p className="copy">
        Install from GitHub for free. Prefer managed hosting? We’re planning two
        cloud options. Prices are estimates in INR. Neither plan is on sale yet.
      </p>
      <div className="grid gap-5 lg:grid-cols-3 my-10">
        {plans.map((plan, index) => (
          <article key={plan.name} className="price-plan">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <h2 className="text-xl font-bold">{plan.name}</h2>
              <span className="text-sm font-semibold text-[var(--link)]">
                {index === 0 ? "Available now" : "Proposed"}
              </span>
            </div>
            <p className="flex flex-wrap items-baseline gap-2 mt-6">
              <strong className="text-4xl tracking-tight">{plan.price}</strong>
              <span className="text-sm text-[var(--secondary)]">{plan.unit}</span>
            </p>
            <p className="mt-4">{plan.description}</p>
            <ul className="border-t border-[var(--line)] mt-6 pt-5 mb-7 space-y-3">
              {plan.features.map((feature) => (
                <li key={feature} className="flex gap-2 text-sm">
                  <CircleCheck size={17} aria-hidden="true" className="mt-0.5 shrink-0 text-[var(--link)]" />
                  {feature}
                </li>
              ))}
            </ul>
            {index === 0 ? (
              <a className="cta mt-auto" href={repo + "#quick-start"}>
                Install from GitHub <ArrowUpRight size={18} />
              </a>
            ) : (
              <a className="mt-auto text-[var(--link)] font-semibold py-3 flex gap-2 items-center" href={base + "contact/"}>
                Ask about {plan.name} <ArrowRight size={18} />
              </a>
            )}
          </article>
        ))}
      </div>
      <h2>Will replay use my API credits?</h2>
      <p className="copy">
        No. Replay reads recorded steps locally. You cover your own infrastructure
        when self-hosting and any provider fees for generating new runs.
      </p>
    </section>
  );
}
function About() {
  return (
    <section className="blockspace grid items-center gap-10 lg:grid-cols-2">
      <div>
        <h1>About TraceVouch</h1>
        <p className="copy">
          An agent can give the right answer after taking the wrong action. A
          draft and a sent email might both get the reply “Done.” TraceVouch lets
          you check what actually happened.
        </p>
        <p className="copy">
          Save that run as a test. The next time you change a prompt, you can
          check whether the agent still calls the right tool.
        </p>
        <div className="mt-8 flex flex-wrap gap-5 items-center">
          <a className="cta" href="http://127.0.0.1:5173/">
            Try it locally <ArrowRight size={18} />
          </a>
          <a
            className="inline-flex items-center gap-3 underline"
            rel="noopener noreferrer"
            href={repo}
          >
            <UserRound
              className="rounded-full bg-[var(--soft)] p-2"
              size={44}
            />
            AkuNaru13 and contributors
          </a>
        </div>
      </div>
      <figure>
        <img
          className="rounded-xl shadow-lg w-full"
          width="720"
          height="460"
          src={base + "dashboard-example.svg"}
          alt="Trace dashboard with three sample runs. The email draft passed, publishing failed and code approval lacks evidence."
        />
        <figcaption className="text-sm mt-4 text-[var(--secondary)]">
          Example dashboard · Synthetic traces
        </figcaption>
      </figure>
    </section>
  );
}
function ContactForm() {
  const email = import.meta.env.VITE_CONTACT_EMAIL;
  return (
    <section className="blockspace" id="contact">
      <h1>Get in touch</h1>
      <p className="copy">
        Tell us what you tried and what you expected to happen. Please leave out
        API keys and private traces.
      </p>
      {email ? (
        <form
          className="grid gap-5 mt-6 max-w-xl"
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const body =
              data.get("message") +
              "\n\n" +
              data.get("name") +
              " <" +
              data.get("email") +
              ">";
            location.href =
              "mailto:" +
              email +
              "?subject=TraceVouch%20inquiry&body=" +
              encodeURIComponent(body);
          }}
        >
          <label htmlFor="name">
            Name
            <input
              id="name"
              name="name"
              autoComplete="name"
              required
              maxLength={80}
            />
          </label>
          <label htmlFor="email">
            Email
            <input
              id="email"
              type="email"
              name="email"
              autoComplete="email"
              required
              maxLength={160}
            />
          </label>
          <label htmlFor="message">
            Message
            <textarea
              id="message"
              name="message"
              rows={5}
              maxLength={900}
              required
            />
          </label>
          <button aria-label="Open email draft" className="cta">
            Open email draft <ArrowUpRight size={18} />
          </button>
          <small>Review and send in your email app, or write to {email}.</small>
        </form>
      ) : (
        <form
          className="grid gap-4 mt-6 max-w-xl"
          method="get"
          action={repo + "/issues/new"}
        >
          <label htmlFor="topic">
            Issue title
            <input
              id="topic"
              name="title"
              maxLength={120}
              required
              placeholder="What would you like to discuss?"
            />
          </label>
          <small>
            This opens a draft on GitHub. You can edit it before posting it
            publicly.
          </small>
          <button className="cta" aria-label="Open GitHub draft">
            Open GitHub draft <ArrowUpRight size={18} />
          </button>
        </form>
      )}
      <a
        className="inline-block underline mt-6"
        rel="noopener noreferrer"
        href={repo}
      >
        TraceVouch on GitHub
      </a>
    </section>
  );
}
function Walkthrough() {
  const [failed, setFailed] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const video = player.current;
    if (!video || failed) return;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const pause = () => { if (motion.matches) video.pause(); };
    motion.addEventListener("change", pause);
    if (!motion.matches) void video.play().catch(() => {
      // Browser autoplay restrictions leave the native play button available.
    });
    return () => motion.removeEventListener("change", pause);
  }, [failed]);

  return (
    <figure className="walkthrough">
      {failed ? (
        <figcaption><output>Video unavailable. Here is what it shows.</output></figcaption>
      ) : (
        <>
          <video
            ref={player}
            onError={() => setFailed(true)}
            controls
            muted
            playsInline
            preload="metadata"
            width="1280"
            height="720"
            poster={base + "walkthrough.jpg"}
            src={base + "walkthrough.mp4"}
            aria-label="TraceVouch AI agent testing walkthrough"
            aria-describedby="walkthrough-summary"
          >
            <track kind="captions" src={base + "walkthrough.vtt"} srcLang="en" label="English" />
          </video>
          <figcaption>
            <button
              type="button"
              onClick={() => {
                const video = player.current;
                if (!video) return;
                video.currentTime = 0;
                video.muted = false;
                void video.play().catch((error) => {
                  if (error.name !== "AbortError") setFailed(true);
                });
              }}
            >
              <Volume2 size={18} aria-hidden="true" />
              Play from start with sound
            </button>
            <span>0:30</span>
          </figcaption>
        </>
      )}
      <p id="walkthrough-summary" className={failed ? undefined : "sr-only"}>
        An email agent sends a reply it was asked to draft. Developers and QA
        teams use TraceVouch to check the recorded tool call against a rule,
        then check a fresh recording for a completed draft and any send action.
      </p>
    </figure>
  );
}

function Home() {
  return (
    <>
      <section className="hero-grid grid items-center gap-12 lg:grid-cols-[1.15fr_1fr]">
        <div>
          <h1>
            Did your agent call the <span>right tool?</span>
          </h1>
          <p className="copy">
            TraceVouch checks your AI agent’s recorded actions against your rules. See where a run went wrong and test the next one locally.
          </p>
          <div className="hero-actions">
            <a
              className="cta"
              href={local ? "/auth/register" : repo + "#quick-start"}
            >
              {local ? "Create local account" : "Install TraceVouch"}{" "}
              <ArrowRight size={18} />
            </a>
            <a
              className="inline-flex items-center gap-1 font-semibold"
              href="#features"
            >
              Try the example <ArrowDown size={16} />
            </a>
          </div>
          <p className="mt-5 text-sm text-[var(--secondary)]">
            Open source. No cloud account required.
          </p>
        </div>
        <Walkthrough />
      </section>
      <section id="features" className="blockspace example-run">
        <div className="example-story">
          <p className="section-label">Email agent · Interactive example</p>
          <h2>You asked for a draft. It hit send.</h2>
          <p className="copy">
            The agent replied “Done.” Check which tool the agent called in step three. Select Show fix to compare the corrected run.
          </p>
          <p className="example-note">
            <strong>Test rule</strong> · Step 3 must call “Save draft”.
          </p>
        </div>
        <Trace />
      </section>

      <section className="blockspace questions" aria-labelledby="questions-heading">
        <div>
          <h2 id="questions-heading">Before your first run</h2>
          <a href={repo + "/blob/main/DEPLOY.md"}>
            Read the setup guide <ArrowUpRight size={17} />
          </a>
        </div>
        <div>
          {[
            ["What can I import?", "Bring a JSON trace or a CSV of the steps your agent took. Validate the file first to review errors and masked fields before you save it."],
            ["Does replay call my tools again?", "No. Replay reads the recorded steps. You can inspect a message without sending it again or using model credits."],
            ["What does “unknown” mean?", "The recording lacks evidence for a rule. For example, if a coding agent logs a file edit but no approval result, you can’t tell whether the change was authorized."],
            ["Where are my traces stored?", "The local app saves traces in SQLite on your machine. Remove secrets from free text before importing. Database files, exports and backups are unencrypted."],
          ].map(([question, answer]) => (
            <details key={question}>
              <summary>{question}<Plus size={19} aria-hidden="true" /></summary>
              <p>{answer}</p>
            </details>
          ))}
        </div>
      </section>
      <section className="start-run">
        <div>
          <h2>Test an AI agent’s actions</h2>
          <p>Open the dashboard and select <strong>Run demo</strong>. No trace file needed.</p>
        </div>
        <a className="cta" href={local ? "/dashboard" : repo + "#quick-start"}>
          {local ? "Open dashboard" : "Install TraceVouch"} <ArrowRight size={18} />
        </a>
      </section>
    </>
  );
}
const pages: Record<string, typeof Features> = {
  "": Home,
  features: Features,
  pricing: Pricing,
  about: About,
  contact: () => <ContactForm />,
};
const Page = pages[route] ?? Home;
export default function Website() {
  return (
    <div className="site">
      <NavBar />
      <main className="wrap page-enter">
        <Page />
      </main>
      <footer className="wrap site-footer">
        <a href={base} className="footer-mark">
          <img src={logo} alt="" width="28" height="28" /> TraceVouch
        </a>
        <a href={base + "policy.html#privacy"}>Privacy</a>
        <a href={base + "policy.html#terms"}>Terms</a>
        <a href={base + "contact/"}>Get in touch</a>
        <a href={repo + "/tree/main/src/sdk"}>Python SDK</a>
        <a href={repo + "/releases/latest"}>Releases</a>
        <a href={repo}>GitHub</a>
        <a href={repo + "/blob/main/LICENSE"}>MIT License</a>
      </footer>
    </div>
  );
}
