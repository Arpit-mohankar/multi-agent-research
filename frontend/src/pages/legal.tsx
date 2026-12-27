import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { useSession } from '@/lib/session'

const UPDATED = '27 December 2026'

function Legal({ title, children }: { title: string; children: ReactNode }) {
  return (
    <article className="page pt-10">
      <title>{title}</title>
      <h1 className="text-[2rem] leading-tight font-bold tracking-tight">{title}</h1>
      <p className="mt-2 text-soft">Last changed on {UPDATED}</p>
      <div className="mt-6 max-w-[42rem] text-[1.0625rem] leading-relaxed [&_a]:underline [&_a]:underline-offset-4 [&_h2]:mt-9 [&_h2]:mb-2 [&_h2]:text-xl [&_h2]:font-bold [&_h2]:tracking-tight [&_li]:mt-2.5 [&_p]:mt-3 [&_ul]:list-disc [&_ul]:pl-5">
        {children}
      </div>
    </article>
  )
}

function Contact() {
  const { site } = useSession()
  if (!site?.contact_email) return <>the owner of this site</>
  return <a href={`mailto:${site.contact_email}`}>{site.contact_email}</a>
}

export function PrivacyPage() {
  const { site } = useSession()
  return (
    <Legal title="Privacy">
      <p>
        You ask a question, and AI agents search the web and weigh what they find. This page says
        what we keep and who else sees it.
      </p>
      <h2>What we keep</h2>
      <ul>
        <li>
          <strong>Your account:</strong> the id, email address and name Google gives us when you
          sign in, and the date. We never see your Google password.
        </li>
        <li>
          <strong>Your questions:</strong> the text, the plan, the report, your follow-ups, and
          every step the agents took, with searches, quotes, time and cost.
        </li>
        <li>
          <strong>Server logs:</strong> the web server records requests with IP address and time, to
          keep the site working and safe.
        </li>
      </ul>
      <h2>Who can read your questions</h2>
      <p>
        Only you, unless you share a report. Then anyone with the link can read that report and how
        we got it, without your name and without your follow-ups, until you turn sharing off. The
        owner of the site can read the database to fix problems.
      </p>
      <h2>Which services receive data</h2>
      <ul>
        <li>
          <strong>Google</strong> signs you in. Its script loads only on the sign-in page.
        </li>
        <li>
          <strong>OpenAI</strong> and <strong>Anthropic</strong> receive your question and the texts
          the agents found, to plan, judge, write and check.
        </li>
        <li>
          <strong>Tavily</strong> receives the web searches, which can contain your question.
        </li>
        {site?.tracing && (
          <li>
            <strong>LangSmith</strong> receives a technical record of each run, with your question
            and the texts, so we can find mistakes. It gets neither your name nor your email
            address.
          </li>
        )}
        <li>
          <strong>Amazon Web Services</strong> hosts the site and its database.
        </li>
      </ul>
      <p>We don't sell data and don't show advertising. Don't put secrets in a question.</p>
      <h2>Cookies</h2>
      <p>
        One cookie keeps you signed in for up to 14 days. Signing out removes it. There is no
        tracking.
      </p>
      <h2>Deleting your data</h2>
      <p>
        We keep your account and questions until you ask us to delete them. Write to <Contact />{' '}
        from the address you sign in with, for a copy, a correction or to delete everything. We do
        it within 30 days.
      </p>
      <h2>Age</h2>
      <p>The site is for people aged 18 or over.</p>
    </Legal>
  )
}

export function TermsPage() {
  return (
    <Legal title="Terms">
      <p>By signing in you agree to these terms. If you don't, please don't use the site.</p>
      <h2>What you get</h2>
      <p>
        Answers written by AI from public web pages. Code and a second AI check them, which removes
        many mistakes but not all, and a source can be wrong too.{' '}
        <strong>
          Nothing here is medical, legal, financial or other professional advice. Open the sources
          before you rely on an answer.
        </strong>
      </p>
      <h2>What isn't allowed</h2>
      <p>
        Don't use the site for anything illegal, to harm or harass people, or to break it or get
        around its limits. We can refuse a question or close an account that does.
      </p>
      <h2>Limits</h2>
      <p>
        The site is free, so the number of questions is limited, and it can be full for an hour or a
        day. The limits can change.
      </p>
      <h2>Your questions and reports</h2>
      <p>
        They are yours. We store and process them only to run the site, as the{' '}
        <Link to="/privacy">privacy page</Link> says. The quotes belong to the pages they come from.
      </p>
      <h2>No guarantee</h2>
      <p>
        The site is a personal project, offered as it is. It can be wrong, slow or unavailable, and
        as far as the law allows we aren't liable for losses from using it.
      </p>
      <h2>Contact</h2>
      <p>
        <Contact />
      </p>
    </Legal>
  )
}
