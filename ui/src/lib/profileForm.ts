import type { Profile } from '../api.ts'

export type Details = Omit<Profile, 'cv_file'>

// PUT /api/profile rejects unknown fields, so cv_file must never be sent back.
export function detailsFrom(p: Profile): Details {
  return { name: p.name, email: p.email, phone: p.phone, linkedin: p.linkedin, skills: p.skills }
}
