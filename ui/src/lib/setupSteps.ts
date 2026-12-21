import type { StepId } from '../api.ts'

// Help copy for the Setup rows, verbatim from 07-UI-SPEC. {address} is swapped for the Gmail address by SetupStep.
// A link part holds the words only; the renderer adds the arrow and the hidden new-tab suffix.
export type Part = string | { text: string; href: string }
type Help = { goLabel: string; lead?: string; warnLead?: string; items: Part[][]; hint?: string }

const link = (text: string, href: string) => ({ text, href })

export const HELP: Record<StepId, Help> = {
  cv: {
    goLabel: 'Go to Profile',
    items: [
      ['Click Go to Profile.'],
      ['Under Your CV, choose your CV file (PDF or Word) and click Upload.'],
      ['Under Your details, check your name and email address (phone number is optional). Fill in anything that is empty, then click Save details.'],
    ],
    hint: 'Job Helper uses these to fill in application forms for you.',
  },
  look: {
    goLabel: 'Go to Settings',
    items: [
      ['Click Go to Settings.'],
      ['Under What to look for, type a job title or area you want, like Data Analyst, and press Enter. Add as many as you like.'],
      ['Under Job sites, type your Location, like London.'],
      ['Click Save settings.'],
    ],
    hint: 'The minimum salary is optional. Leave it at 0 to see every job.',
  },
  reed: {
    goLabel: 'Go to Settings',
    warnLead: 'Reed did not accept the saved key. Check you copied all of it, or make a new key below.',
    items: [
      ["Open Reed's key page: ", link('Reed key sign-up', 'https://www.reed.co.uk/developers/jobseeker')],
      ['Click Register and fill in the form. Reed shows you a key, or emails it to you.'],
      ['Copy the key.'],
      ['Click Go to Settings. Under Job sites, paste it into Reed API key, then click Save settings.'],
    ],
    hint: 'The key is free. Without it Job Helper skips Reed.',
  },
  adzuna: {
    goLabel: 'Go to Settings', // not shown: the connect panel sits in the row
    lead: 'Adzuna searches many job sites at once. It is free for your own job search and takes about five minutes to set up.',
    warnLead: 'Adzuna did not accept the saved ID and key. Disconnect below, then connect again with the ID and key from your Adzuna dashboard.',
    items: [
      ['Open ', link("Adzuna's sign-up page", 'https://developer.adzuna.com/signup')],
      ['Fill in the form. It is written for businesses, so choose these answers:'],
    ],
  },
  gmail: {
    goLabel: 'Go to Settings',
    warnLead: 'Job Helper could not log in to Gmail. This usually means the code was removed or your Google password changed. Make a new code and connect again.',
    items: [
      ['Turn on Google 2-Step Verification if it is not on already: ', link('2-Step Verification page', 'https://myaccount.google.com/signinoptions/twosv')],
      ['Open App passwords: ', link('App passwords page', 'https://myaccount.google.com/apppasswords'), '. Type Job Helper as the name and click Create.'],
      ['Google shows a code of 16 letters. Copy it.'],
      ['Click Go to Settings. Under Gmail job alerts, type your Gmail address, paste the code into Google App Password, and click Connect Gmail.'],
    ],
    hint: "Can't see App passwords? Google hides it for work or school accounts and when 2-Step Verification uses only a security key. Use a personal Gmail account instead. Your normal Gmail password will not work here. If you change your Google password later, make a new code.",
  },
  alerts: {
    goLabel: 'Go to Settings',
    lead: 'A job alert is an email a job website sends you with new jobs. Set one up on each website below and send it to {address}. Job Helper reads those emails and adds the jobs to your list.',
    items: [], // the per-board steps are in BOARDS
    hint: 'Websites change. If a button has a different name, look for "job alert" or "email alert". The first email can take a day. If nothing arrives, check your Spam folder.',
  },
  signin: {
    goLabel: 'Go to Settings',
    lead: 'Some applications ask you to sign in with Google. Do it once here and Job Helper remembers it. It uses Job Helper\'s own window, so your normal browser can stay open.',
    items: [
      ['Click Go to Settings.'],
      ['Under Google sign-in, click Sign in to Google. Job Helper\'s window closes and opens again on Google\'s page.'],
      ['Sign in to your Google account there.'],
      ['Click the Job Helper tab next to it, then click I\'ve finished signing in. The window opens once more on Setup.'],
    ],
  },
  cover: {
    goLabel: 'Go to Profile',
    lead: 'Job Helper pastes a cover letter into applications that ask for one. It starts with a standard letter. Read it and make it yours.',
    items: [
      ['Click Go to Profile.'],
      ['Under Cover letter, change anything you like. Words in curly brackets, like {job_title}, are filled in for each job.'],
      ['Click Save cover letter.'],
    ],
  },
  answers: {
    goLabel: 'Go to Profile',
    lead: 'Application forms ask things like "Do you need visa sponsorship?". Job Helper asks you once, then remembers your answer.',
    items: [
      ['Click Go to Profile.'],
      ['Under Saved answers, type an answer for each question you want filled in for you, and click Save next to it.'],
      ['Missing a question? Add it under Add a question. Forms also ask new ones in your Apply queue.'],
    ],
  },
}

// The answers for Adzuna's sign-up form (shown as a table after step 2) and the steps that follow it.
export const ADZUNA_ANSWERS: [string, string][] = [
  ['Organisation Name', 'Your own name'],
  ['Organisation website', 'Your LinkedIn page, or any website of your own'],
  ['Your application of the Adzuna API', 'Personal job search'],
  ['Primary Market', 'UK'],
  ['Primary industry', 'The closest to your main field. You can still search for any job'],
  ['Company size', 'Personal use so does not apply'],
  ['Company revenue', 'Personal use so does not apply'],
]
export const ADZUNA_REST: Part[][] = [
  ['Activate your account, then log in to Adzuna. Open Dashboard, then API Access Details. Copy the Application ID, and the Application Key listed under Application Keys.'],
  ['Paste them here. You can copy both together and paste once.'],
]

// Same order as BOARD_NAMES in setup.ts; the names live there for the status line.
export const BOARDS: { id: string; name: string; href: string; items: Part[][] }[] = [
  {
    id: 'linkedin',
    name: 'LinkedIn',
    href: 'https://www.linkedin.com/jobs/',
    items: [
      ['Sign in, then search for a job title and a place.'],
      ['On the results page, turn on the Job alert switch.'],
      ['Choose Email and how often you want it, then click Done.'],
      ['LinkedIn sends alerts to the email on your LinkedIn account. If that is not {address}, change it in your LinkedIn settings.'],
    ],
  },
  {
    id: 'indeed',
    name: 'Indeed',
    href: 'https://uk.indeed.com/',
    items: [['Search for a job title and a place.'], ['Scroll to the bottom of the results, type {address} in the email box and click Activate.']],
  },
  {
    id: 'cv-library',
    name: 'CV-Library',
    href: 'https://www.cv-library.co.uk/job-alerts',
    items: [['Sign in or make a free account.'], ['Search for a job, then choose to create a job alert from that search.'], ['Use {address} as the email.']],
  },
  {
    id: 'totaljobs',
    name: 'Totaljobs',
    href: 'https://www.totaljobs.com/',
    items: [['Sign in or make a free account.'], ['Search for a job, then choose to save it as a job alert.'], ['Use {address} as the email.']],
  },
]
